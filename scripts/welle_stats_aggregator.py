"""Welle-Token-Stats-Aggregator (W-PC-Tok-2 Phase 2 + W-PC-Tok-3 Phase 3).

Phase 2 (Live-Welle): liest JSONL-Logs aus ~/.claude/projects/G--01-Agent-<set-id>/,
filtert pro Welle-Span (started_at <= ts <= ended_at + TOLERANCE_SEC), summiert die
message.usage-Felder pro type=assistant-Zeile und schreibt ein Stats-File nach
<Sammelort>/<welle-id>.json (zentraler Sammelort `standard_ausgabe_ordner`, Konzept Sektion 5).

Phase 3 (Historik-Modus, --historisch): parst Erledigt_Archiv.md, ermittelt fuer
jede Welle (148 Set-Wellen + 89 Pre-Split-Wellen) das passende JSONL-Verzeichnis
(Hauptordner vor 2026-05-25, Set-Ordner danach, Beide in Transitions-Tagen) und
schreibt pro Welle ein Stats-File nach _historisch/<set_or_main>/<datum>__<slug>.json.
Plus _historisch/index.json mit Welle-Uebersicht.

Sub-Token-Erfassung (SYS-METRICS-01, 2026-06-12): aggregate_subs liest die
Subagent-Logs <projekt>/<session-uuid>/subagents/agent-*.jsonl mit und fuellt
subs[] + subs_total. Ehrliche Attribution: exakt NUR bei echter Welle-Spanne
(span_source="live_stats_file"); bei Tages-Rueckfall (day_fallback) bleibt subs
leer mit subs_match_status="span_ambiguous_day_fallback" (mehrere Wellen/Tag =
keine saubere Zuordnung). Main-Chain-Felder (totals/main_chain) unveraendert.

Reissleinen (Konzept Sektion 5 + W-PC-Tok-3 Pflicht-Disziplin):
- jsonl_dir fehlt    -> match_status: "jsonl_dir_missing"
- keine Treffer      -> match_status: "no_jsonl_in_span" (leere Zaehler)
- Welle vor Coverage -> match_status: "jsonl_missing" (Historik, Pre-Split-Welle)
- Subprocess-Timeout -> wird im Caller (ks-welle-abschluss) behandelt,
                        Marker "aggregation_timeout" dort geschrieben

Aufruf Phase 2 (Live-Welle):
    python3 scripts/welle_stats_aggregator.py \
        --welle-id <id> --set-id <set-x> \
        --started-at <ISO> --ended-at <ISO> \
        [--klasse <int>] [--output <pfad>]

Aufruf Phase 3 (Historik, alle Sets + Hauptordner):
    python3 scripts/welle_stats_aggregator.py --historisch \
        [--archive-path <md>] [--force-rebuild]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

# utf-8-Ausgabe erzwingen (SYS-NEUTRAL-01 W-NEU-1b): das neue Δ1-🟡 in print_bilanz darf
# weder auf einer cp1252-Konsole noch beim Pipe-Capture (Abschluss-Subprozess) crashen.
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

# Aggregator liegt unter scripts/ - utils.py liegt eine Ebene darueber
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from utils import atomic_write_json  # noqa: E402

# Profil-neutrale Pfad-Auflösung (SYS-NEUTRAL-01 W-NEU-1b): scripts/-Dir sichern.
_SD = str(Path(__file__).resolve().parent)
if _SD not in sys.path:
    sys.path.insert(0, _SD)
import ks_paths  # noqa: E402


# --- Schwellen-Konstanten (Konzept Sektion 4 Pattern D) -------------------
# Phase-2-Default konservativ. In Phase 3 nach Realdaten justierbar.
THRESHOLD_COMPACT_HINT = 5_000_000   # Stufe A -> B (cache_read)
THRESHOLD_SESSION_END = 10_000_000   # Stufe B -> C (cache_read)
TOLERANCE_SEC = 10                   # ended_at-Toleranz fuer spaete Tool-Result-Zeilen
import wurzeln as _wurzeln  # noqa: E402 (Orte aus der einen Quelle)

# --- Phase-3-Historik-Konstanten (W-PC-Tok-3 2026-05-28) ------------------
# Pre-Split-Cutoff: vorher Hauptordner G--01-Agent/, nachher Set-Ordner G--01-Agent-set-<x>/.
# Transitions-Tage (Cutoff..End): BEIDE Quellen + sessionId-Dedup.
PRESPLIT_CUTOFF_DATE = date(2026, 5, 25)
TRANSITION_END_DATE = date(2026, 5, 28)
PARSER_VERSION = "2026-05-28-w-pc-tok-3"
# Relativ zur Papier-Wurzel.
ARCHIV_REL = Path(_wurzeln.ARCHIV_ORDNER, "plan", "fahrplan", "Kalter_Stern_Erledigt_Archiv.md")
MAIN_PRE_SPLIT_KEY = "main-pre-split"
# War Path.home() (folgt dem User) — jetzt via ks_paths, damit EINE Quelle + der
# KS_CLAUDE_PROJECTS_DIR-Override greift (SYS-NEUTRAL-01 W-NEU-1b). Bleibt Path,
# weil Konsumenten den `/`-Operator nutzen. Der eigentliche Falsch-Grün-Fix (fehlende
# Quelle → laut statt still) sitzt in print_bilanz + im Abschluss-Konsumenten.
JSONL_PROJECTS_ROOT = Path(ks_paths.claude_projects_dir())
MAIN_JSONL_DIR_NAME = "G--01-Agent"           # Pre-Split-Hauptordner


def standard_ausgabe_ordner() -> Path:
    """Zentraler Sammelort: Papier-Wurzel `KS_PAPIER_ROOT`, sonst der Hauptordner aus
    `wurzeln.hauptordner_ort()` (`KS_MAIN_ROOT`/`MAIN_ROOT`, sonst Ort-Einstellung, sonst gefundene Lage).
    Erst beim Gebrauch aufgeloest:
    Importeure ohne Stats-Lauf (cost_render) haengen nicht an diesem Ort."""
    papier = _wurzeln.papier_basis(workspace_root=_wurzeln.hauptordner_ort())
    return Path(papier, _wurzeln.REL_BELEGE, "welle_stats")


def standard_historisch_ordner() -> Path:
    return standard_ausgabe_ordner() / "_historisch"


def standard_archiv_pfad() -> Path:
    return Path(_wurzeln.papier_basis()) / ARCHIV_REL


def _output_liegt_im_produktiven_main(path: Path) -> bool:
    """True nur fuer Ziele innerhalb eines produktiven main-Arbeitsbaums: des gefundenen
    Hauptordners oder dessen, den `KS_MAIN_ROOT`/`MAIN_ROOT` bzw. die Ort-Einstellung nennt."""
    ziel = os.path.normcase(str(path.resolve()))
    for main_root in (_wurzeln.DEFAULT_MAIN_ROOT, _wurzeln.hauptordner_ort()):
        produktiv = os.path.normcase(str(Path(main_root).resolve()))
        try:
            if os.path.commonpath((ziel, produktiv)) == produktiv:
                return True
        except ValueError:      # anderes Laufwerk
            continue
    return False


def _output_guard(path: Path) -> bool:
    """Der Aggregator erzeugt Werkstuecke, publiziert aber nie direkt nach main."""
    if _output_liegt_im_produktiven_main(path):
        print("ERROR: Stats-Output im produktiven main ist gesperrt; erst ausserhalb "
              "erzeugen und danach als P2-Kandidat veroeffentlichen.", file=sys.stderr)
        return False
    return True


def _parse_iso(ts_raw: str) -> datetime:
    """ISO-8601 mit Z -> +00:00 fuer datetime.fromisoformat (Python <3.11)."""
    if ts_raw.endswith("Z"):
        ts_raw = ts_raw[:-1] + "+00:00"
    return datetime.fromisoformat(ts_raw)


def _zero_sub_totals() -> dict:
    """Null-Totals-Block fuer subs_total (gleiche Schluessel wie totals)."""
    return {
        "input": 0, "output": 0, "cache_read": 0, "cache_creation": 0,
        "cache_1h": 0, "cache_5m": 0, "gesamt": 0,
    }


def _empty_stats(welle_id: str, set_id: str, started_at: datetime,
                 ended_at: datetime, klasse: int, match_status: str,
                 jsonl_dir: str = "",
                 subs_match_status: str = "no_subagent_dir") -> dict:
    """Default-Stats-Dict bei jsonl_dir_missing oder no_jsonl_in_span.

    subs_match_status ist vom Main-match_status ENTKOPPELT (Codex-Build-Review):
    Leerpfade haben keine Sub-Quelle -> Default "no_subagent_dir" (dokumentierter
    Sub-Status, vermeidet undokumentierte Werte wie "jsonl_dir_missing"). Der
    no_jsonl_in_span-Pfad ueberschreibt spaeter via _attach_subs mit dem echten Wert.
    """
    duration_h = (ended_at - started_at).total_seconds() / 3600
    stats = {
        "welle_id": welle_id,
        "set_id": set_id,
        "session_uuids": [],
        "started_at": started_at.isoformat(),
        "ended_at": ended_at.isoformat(),
        "duration_h": round(duration_h, 4),
        "klasse": klasse,
        "scope": "main_chain_observed",
        "totals": {
            "input": 0,
            "output": 0,
            "cache_read": 0,
            "cache_creation": 0,
            "cache_1h": 0,
            "cache_5m": 0,
            "gesamt": 0,
        },
        "ratios": {
            "cache_read_per_output": 0.0,
            "cache_total_per_output": 0.0,
        },
        "main_chain": {
            "turn_count": 0,
            "tokens": 0,
            "models": {},
        },
        "subs": [],
        "subs_total": _zero_sub_totals(),
        "subs_match_status": subs_match_status,
        "drift_indikatoren": [],
        "match_status": match_status,
    }
    if jsonl_dir:
        stats["jsonl_dir"] = jsonl_dir
    return stats


def _attach_subs(stats: dict, subs: list, subs_total: dict, subs_status: str) -> None:
    """Additiv: subs[]/subs_total/subs_match_status setzen, Main-Chain unberuehrt."""
    stats["subs"] = subs
    stats["subs_total"] = subs_total
    stats["subs_match_status"] = subs_status


def aggregate_subs(existing_dirs: list[Path], span_start: datetime,
                   span_end: datetime, span_source: str
                   ) -> tuple[list, dict, str]:
    """Summiert Subagent-Token pro Welle (SYS-METRICS-01 Schicht 1).

    Liest <projekt>/<session-uuid>/subagents/agent-*.jsonl, span-filtert mit
    derselben Logik wie der Main-Chain. Dedup mit EIGENEM Namespace-Schluessel
    ("sub", agent_id, sessionId, ts_raw, output): die Sub-Zeilen tragen dieselbe
    sessionId wie der Parent-Chat, darum braucht es agent_id im Schluessel, damit
    parallele Subs nicht faelschlich gegeneinander dedupt werden (Codex-Blocker 2).
    Streaming-Pflicht wie Main-Chain (Sub-JSONL kann gross sein).

    Ehrliche Attribution (Codex-Blocker 1): exakt NUR bei echter Welle-Spanne
    (span_source == "live_stats_file"). Bei Tages-Rueckfall (day_fallback) wuerden
    mehrere Wellen desselben Tages dieselben Subs zugeordnet bekommen -> keine
    Zahlen, Status "span_ambiguous_day_fallback".

    Returns:
        (subs, subs_total, subs_status). subs = Liste pro Sub-Datei mit
        {agent_id, label, models, totals, turn_count}. subs_status in
        {"ok", "no_subagent_dir", "no_subs_in_span", "span_ambiguous_day_fallback"}.
    """
    if span_source != "live_stats_file":
        return [], _zero_sub_totals(), "span_ambiguous_day_fallback"

    sub_files: list[Path] = []
    for d in existing_dirs:
        sub_files.extend(sorted(d.glob("*/subagents/agent-*.jsonl")))
    if not sub_files:
        return [], _zero_sub_totals(), "no_subagent_dir"

    seen_sub_turns: set[tuple] = set()
    per_agent: dict[str, dict] = {}

    for sf in sub_files:
        agent_id = sf.stem  # "agent-<hex>"
        agent_label: str | None = None
        with sf.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    d = json.loads(line)
                except json.JSONDecodeError:
                    continue
                # Label aus erster user-Zeile (Sub-Auftrag), span-unabhaengig.
                if agent_label is None and d.get("type") == "user":
                    content = (d.get("message") or {}).get("content")
                    if isinstance(content, str):
                        agent_label = content.strip()[:80]
                    elif isinstance(content, list):
                        for blk in content:
                            if (isinstance(blk, dict) and blk.get("type") == "text"
                                    and blk.get("text")):
                                agent_label = blk["text"].strip()[:80]
                                break
                if d.get("type") != "assistant":
                    continue
                ts_raw = d.get("timestamp")
                if not ts_raw:
                    continue
                try:
                    ts = _parse_iso(ts_raw)
                except ValueError:
                    continue
                if not (span_start <= ts <= span_end):
                    continue
                msg = d.get("message") or {}
                usage = msg.get("usage") or {}
                if not usage:
                    continue
                sid = d.get("sessionId") or ""
                out_tokens = usage.get("output_tokens", 0)
                dedup_key = ("sub", agent_id, sid, ts_raw, out_tokens)
                if dedup_key in seen_sub_turns:
                    continue
                seen_sub_turns.add(dedup_key)
                cache_nested = usage.get("cache_creation") or {}
                acc = per_agent.setdefault(agent_id, {
                    "agent_id": agent_id, "label": "", "models": set(),
                    "totals": _zero_sub_totals(), "turn_count": 0,
                })
                t = acc["totals"]
                t["input"] += usage.get("input_tokens", 0)
                t["output"] += out_tokens
                t["cache_read"] += usage.get("cache_read_input_tokens", 0)
                t["cache_creation"] += usage.get("cache_creation_input_tokens", 0)
                t["cache_1h"] += cache_nested.get("ephemeral_1h_input_tokens", 0)
                t["cache_5m"] += cache_nested.get("ephemeral_5m_input_tokens", 0)
                acc["turn_count"] += 1
                acc["models"].add(msg.get("model", "unknown"))
        if agent_id in per_agent and agent_label:
            per_agent[agent_id]["label"] = agent_label

    if not per_agent:
        return [], _zero_sub_totals(), "no_subs_in_span"

    subs = []
    subs_total = _zero_sub_totals()
    for agent_id in sorted(per_agent):
        acc = per_agent[agent_id]
        t = acc["totals"]
        t["gesamt"] = t["input"] + t["output"] + t["cache_read"] + t["cache_creation"]
        for k in subs_total:
            subs_total[k] += t[k]
        subs.append({
            "agent_id": acc["agent_id"],
            "label": acc["label"],
            "models": sorted(acc["models"]),
            "totals": t,
            "turn_count": acc["turn_count"],
        })
    return subs, subs_total, "ok"


def aggregate_welle(welle_id: str, set_id: str, started_at: datetime,
                    ended_at: datetime, klasse: int = 0,
                    *, jsonl_dirs: list[Path] | None = None,
                    span_source: str = "live_stats_file") -> dict:
    """Aggregiert Main-Chain-Tokens fuer eine Welle (Konzept Sektion 4 Pattern A).

    Iteriert ueber ALLE *.jsonl in den uebergebenen Verzeichnissen (Cross-Session-
    Wellen moeglich, Memo #6). Kein sessionId-Filter beim Iterieren, aber Dedup
    ueber sessionId bei Multi-Source (z.B. Transitions-Tage Hauptordner + Set-
    Ordner). Zeilen-Streaming Pflicht (Konzept Sektion 5, JSONL bis ~100 MB).

    Phase-2-Default (jsonl_dirs is None): Set-Ordner via set_id.
    Phase-3-Aufruf: jsonl_dirs explizit via resolve_jsonl_dirs().
    """
    if jsonl_dirs is None:
        jsonl_dirs = [JSONL_PROJECTS_ROOT / f"G--01-Agent-{set_id}"]

    # Pruefe alle Quellen: wenn ALLE fehlen -> jsonl_dir_missing
    existing_dirs = [d for d in jsonl_dirs if d.is_dir()]
    if not existing_dirs:
        return _empty_stats(
            welle_id, set_id, started_at, ended_at, klasse,
            match_status="jsonl_dir_missing",
            jsonl_dir=", ".join(str(d) for d in jsonl_dirs),
        )

    span_end = ended_at + timedelta(seconds=TOLERANCE_SEC)

    turns: list[dict] = []
    session_uuids: set[str] = set()
    parse_errors = 0
    # Dedup-Schluessel: (sessionId, timestamp_raw, output_tokens) — gleiche
    # assistant-Zeile in Hauptordner + Set-Ordner soll nur einmal zaehlen.
    # Diese Tripel ist eindeutig pro Turn (Anthropic vergibt UUIDs+Stempel).
    seen_turns: set[tuple] = set()

    for jsonl_dir in existing_dirs:
        for jsonl_file in sorted(jsonl_dir.glob("*.jsonl")):
            with jsonl_file.open("r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        d = json.loads(line)
                    except json.JSONDecodeError:
                        parse_errors += 1
                        continue
                    if d.get("type") != "assistant":
                        continue
                    ts_raw = d.get("timestamp")
                    if not ts_raw:
                        continue
                    try:
                        ts = _parse_iso(ts_raw)
                    except ValueError:
                        parse_errors += 1
                        continue
                    if not (started_at <= ts <= span_end):
                        continue
                    msg = d.get("message") or {}
                    usage = msg.get("usage") or {}
                    if not usage:
                        continue
                    sid = d.get("sessionId") or ""
                    out_tokens = usage.get("output_tokens", 0)
                    dedup_key = (sid, ts_raw, out_tokens)
                    if dedup_key in seen_turns:
                        continue
                    seen_turns.add(dedup_key)
                    cache_nested = usage.get("cache_creation") or {}
                    turn = {
                        "model": msg.get("model", "unknown"),
                        "input": usage.get("input_tokens", 0),
                        "output": out_tokens,
                        "cache_read": usage.get("cache_read_input_tokens", 0),
                        "cache_creation": usage.get("cache_creation_input_tokens", 0),
                        "cache_1h": cache_nested.get("ephemeral_1h_input_tokens", 0),
                        "cache_5m": cache_nested.get("ephemeral_5m_input_tokens", 0),
                    }
                    turns.append(turn)
                    if sid:
                        session_uuids.add(sid)

    # Sub-Token (SYS-METRICS-01): unabhaengig vom Main-Chain-Treffer aggregieren.
    subs, subs_total, subs_status = aggregate_subs(
        existing_dirs, started_at, span_end, span_source
    )

    if not turns:
        stats = _empty_stats(
            welle_id, set_id, started_at, ended_at, klasse,
            match_status="no_jsonl_in_span",
        )
        _attach_subs(stats, subs, subs_total, subs_status)
        if parse_errors:
            stats["parse_errors"] = parse_errors
        return stats

    # --- Aggregate ---
    totals = {
        "input": sum(t["input"] for t in turns),
        "output": sum(t["output"] for t in turns),
        "cache_read": sum(t["cache_read"] for t in turns),
        "cache_creation": sum(t["cache_creation"] for t in turns),
        "cache_1h": sum(t["cache_1h"] for t in turns),
        "cache_5m": sum(t["cache_5m"] for t in turns),
    }
    # cache_1h/5m sind Anteile von cache_creation -> NICHT zusaetzlich addieren
    totals["gesamt"] = (
        totals["input"] + totals["output"]
        + totals["cache_read"] + totals["cache_creation"]
    )

    output_safe = totals["output"] if totals["output"] > 0 else 0
    ratios = {
        "cache_read_per_output": (
            round(totals["cache_read"] / output_safe, 2) if output_safe else 0.0
        ),
        "cache_total_per_output": (
            round((totals["cache_read"] + totals["cache_creation"]) / output_safe, 2)
            if output_safe else 0.0
        ),
    }

    model_counter: Counter = Counter()
    for t in turns:
        per_turn = t["input"] + t["output"] + t["cache_read"] + t["cache_creation"]
        model_counter[t["model"]] += per_turn

    duration_h = (ended_at - started_at).total_seconds() / 3600

    stats = {
        "welle_id": welle_id,
        "set_id": set_id,
        "session_uuids": sorted(session_uuids),
        "started_at": started_at.isoformat(),
        "ended_at": ended_at.isoformat(),
        "duration_h": round(duration_h, 4),
        "klasse": klasse,
        "scope": "main_chain_observed",
        "totals": totals,
        "ratios": ratios,
        "main_chain": {
            "turn_count": len(turns),
            "tokens": totals["gesamt"],
            "models": dict(model_counter),
        },
        "subs": subs,
        "subs_total": subs_total,
        "subs_match_status": subs_status,
        "drift_indikatoren": [],
        "match_status": "ok",
    }
    if parse_errors:
        stats["parse_errors"] = parse_errors
    return stats


def _fmt_int(n: int) -> str:
    """123456 -> '123.5k' / 6169629 -> '6.17M' fuer kompakte Bilanz."""
    if n >= 1_000_000:
        return f"{n / 1_000_000:.2f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}k"
    return str(n)


def print_bilanz(stats: dict) -> None:
    """4-Zeilen-Bilanz auf stdout (Konzept Sektion 4 Pattern C)."""
    welle_id = stats["welle_id"]
    klasse = stats["klasse"]
    duration_h = stats["duration_h"]
    totals = stats["totals"]
    ratios = stats["ratios"]
    main = stats["main_chain"]
    models = main.get("models") or {}
    model_list = ", ".join(sorted(models.keys())) if models else "-"
    turn_count = main.get("turn_count", 0)
    subs_n = len(stats.get("subs") or [])

    print(f"Welle {welle_id} (Klasse {klasse}, {duration_h:.2f} h):")
    # SYS-NEUTRAL-01 W-NEU-1b (Δ1, P0 „keine stillen Limits"): der Top-Level-match_status
    # wurde bisher NICHT gezeigt (nur subs_match_status unten) → eine fehlende JSONL-Quelle
    # (jsonl_dir_missing beim Bau-User) rutschte still als cache_read=0 durch. Jetzt sichtbar.
    # fail-closed (Codex-Gegencheck): NUR exakt "ok" ist grün; fehlt das Pflichtfeld
    # (defektes/altes Stats-Dict) → None → != "ok" → laut. Kein `or`-Fallback
    # (regeln/bei-skript-und-pruefer-bau/feedback_fallback_philosophie.md), kein Default-Literal.
    match_status = stats.get("match_status")
    if match_status != "ok":
        print(f"  🟡 Kosten-Telemetrie-Quelle unvollständig (match_status={match_status}) "
              f"— Token-Zahlen NICHT belastbar (Quelle fehlt ≠ echt niedrig).")
    print(
        "  Tokens: "
        f"{_fmt_int(totals['gesamt'])} gesamt "
        f"(Cache-Read {_fmt_int(totals['cache_read'])}, "
        f"Cache-Create {_fmt_int(totals['cache_creation'])}, "
        f"Out {_fmt_int(totals['output'])}, "
        f"In {_fmt_int(totals['input'])})"
    )
    print(f"  Modell: {model_list}  |  {subs_n} Subs erfasst")
    print(
        f"  Turns Main-Chain: {turn_count}  |  "
        f"Ratio Cache:Out = {ratios['cache_read_per_output']} : 1"
    )
    subs_total = stats.get("subs_total") or {}
    subs_status = stats.get("subs_match_status", "")
    if subs_n:
        print(
            f"  Subs gesamt: {_fmt_int(subs_total.get('gesamt', 0))} "
            f"(Cache-Read {_fmt_int(subs_total.get('cache_read', 0))}, "
            f"Out {_fmt_int(subs_total.get('output', 0))}) [{subs_status}]"
        )
    else:
        print(f"  Subs: 0 [{subs_status}]")


# ===========================================================================
# Phase-3-Historik-Erweiterung (W-PC-Tok-3 2026-05-28)
# ===========================================================================

# Multi-Regex Header-Parser (BAUPLAN Pflicht-Disziplin Phase 3 Punkt 2).
# Primaerer Pass: Datum + Trenner + Titel-Rest.
# Trenner: Em-Dash " - " (U+2014) ODER " -- " ODER " - ".
# Datum-Suffix toleriert: "2026-05-04_b", "2026-05-18 (Nacht)", "2026-05-03 Session_c".
_HEADER_DATE_RE = re.compile(
    r"^###\s+"
    r"(?P<date>\d{4}-\d{2}-\d{2})"
    r"(?P<date_suffix>(?:_[a-zA-Z0-9]+)?(?:\s+\([^)]+\))?(?:\s+Session_[a-zA-Z0-9]+)?)"
    r"\s+[—\-]+\s+"
    r"(?P<rest>.+)$"
)
# Welle-ID-Extraktion: ein oder mehrere Tokens "W-..." im Titel.
_WELLE_ID_RE = re.compile(r"\b(W-[A-Za-z0-9][A-Za-z0-9.\-]*)\b")
# Set-Extraktion aus dem Header-Rest (z.B. "(Klasse 2, Set-D, Initiative I-Tok)").
_SET_RE = re.compile(r"Set-([A-Fa-f])\b")
# Klasse-Extraktion (z.B. "Klasse 2", "Klasse 1-2", "Klasse 0-1").
# Akzeptiert Range -- wir nehmen die obere Grenze (konservativ = hoechster Aufwand).
_KLASSE_RE = re.compile(r"Klasse\s+(\d)(?:[-–](\d))?")


def parse_archive_wellen(archive_path: Path) -> list[dict]:
    """Parst Erledigt_Archiv.md fuer alle datierten Welle-Header.

    Erfasst NUR Header der Form `### YYYY-MM-DD <trenner> <Titel>`. Bucket-/Section-
    Header ohne Datum-Prefix (z.B. `### Bucket A`) sind durch Regex automatisch
    ausgeschlossen (Pflicht-Disziplin Phase 3 Punkt 4).

    Mini-Heilungen im Body (Bullets `**Mini-A** ...` innerhalb einer Welle) werden
    NICHT als eigene Welle erfasst -- nur datierte `^### ...`-Header.

    Returns:
        Liste von dicts mit: archive_line, archive_date, welle_id (oder welle_ids
        bei Cluster), set_id, klasse, header_title, parser_status, date_suffix.
        parser_status in {"ok", "partial_match", "ambiguous"}.
    """
    wellen: list[dict] = []
    text = archive_path.read_text(encoding="utf-8")
    for line_idx, line in enumerate(text.splitlines(), start=1):
        m = _HEADER_DATE_RE.match(line)
        if not m:
            continue
        date_raw = m.group("date")
        date_suffix = (m.group("date_suffix") or "").strip()
        rest = m.group("rest")
        try:
            _ = date.fromisoformat(date_raw)
        except ValueError:
            # Sollte durch Regex schon ausgeschlossen sein -- defensive
            continue

        # Welle-ID-Praefix isolieren: bis zum naechsten " — " / " - " / " (" / ":" / "," etc.
        # Innerhalb des Praefix sind " + " als Cluster-Trenner zulaessig.
        prefix_split = re.split(r"\s+[—\-–]\s+|\s*[\(:,]", rest, maxsplit=1)
        welle_id_prefix = prefix_split[0] if prefix_split else rest
        welle_ids = _WELLE_ID_RE.findall(welle_id_prefix)
        set_m = _SET_RE.search(rest)
        set_id: str | None = f"set-{set_m.group(1).lower()}" if set_m else None
        klasse_m = _KLASSE_RE.search(rest)
        if klasse_m:
            # Range "Klasse 1-2" -> obere Grenze 2 (konservativ).
            klasse: int | None = int(klasse_m.group(2) or klasse_m.group(1))
        else:
            klasse = None

        # parser_status entscheiden
        if len(welle_ids) > 1:
            parser_status = "ambiguous"
        elif set_id is None or klasse is None or not welle_ids:
            parser_status = "partial_match"
        else:
            parser_status = "ok"

        entry: dict = {
            "archive_line": line_idx,
            "archive_date": date_raw,
            "date_suffix": date_suffix,
            "header_title": rest.strip(),
            "set_id": set_id,
            "klasse": klasse,
            "parser_status": parser_status,
        }
        if len(welle_ids) > 1:
            entry["welle_ids"] = welle_ids
        elif welle_ids:
            entry["welle_id"] = welle_ids[0]
        else:
            # Keine W-ID gefunden -- Slug aus Titel-Anfang
            slug_base = re.sub(r"[^\w\-]+", "_", rest.split(" - ")[0]).strip("_").lower()
            entry["welle_id"] = f"_NOID_{slug_base[:40]}"
            entry["parser_status"] = "partial_match"
        wellen.append(entry)
    return wellen


def resolve_jsonl_dirs(welle_date: date, set_id: str | None) -> list[Path]:
    """Pre-Split-JSONL-Resolver (Konzept paragraph 4 Pattern E).

    Vor PRESPLIT_CUTOFF_DATE -> Hauptordner.
    >= TRANSITION_END_DATE -> Set-Ordner (wenn set_id).
    Dazwischen -> BEIDE (Dedup ueber sessionId in aggregate_welle).
    Pre-Split-Wellen ohne Set-Header bekommen Hauptordner zugewiesen.
    """
    main_dir = JSONL_PROJECTS_ROOT / MAIN_JSONL_DIR_NAME
    if welle_date < PRESPLIT_CUTOFF_DATE:
        return [main_dir]
    if welle_date >= TRANSITION_END_DATE:
        if set_id:
            return [JSONL_PROJECTS_ROOT / f"G--01-Agent-{set_id}"]
        return [main_dir]
    # Transitions-Tage: Hauptordner + Set-Ordner falls Set-ID bekannt
    dirs = [main_dir]
    if set_id:
        dirs.append(JSONL_PROJECTS_ROOT / f"G--01-Agent-{set_id}")
    return dirs


def _coverage_start_for_dir(jsonl_dir: Path) -> date | None:
    """Aelteste JSONL-Datei-mtime im Verzeichnis als Coverage-Anfang."""
    if not jsonl_dir.is_dir():
        return None
    files = list(jsonl_dir.glob("*.jsonl"))
    if not files:
        return None
    oldest = min(f.stat().st_mtime for f in files)
    return datetime.fromtimestamp(oldest, tz=timezone.utc).date()


def _welle_output_key(archive_entry: dict) -> str:
    """Slug-Builder fuer Output-Filename: <date>__<welle-slug>."""
    date_raw = archive_entry["archive_date"]
    if "welle_ids" in archive_entry:
        slug = "_".join(wid.lower() for wid in archive_entry["welle_ids"])
    else:
        slug = archive_entry.get("welle_id", "_unknown").lower()
    # Filesystem-sichere Form: nur [a-z0-9_-]
    slug = re.sub(r"[^a-z0-9_\-]+", "_", slug)
    return f"{date_raw}__{slug}"


def _to_utc(dt: datetime) -> datetime:
    """Normalisiert ein datetime auf tz-aware UTC.

    Naive Stempel -> als UTC interpretieren (kein Zeitzonen-Shift).
    Offset-aware Stempel (z.B. Live-Stats +02:00) -> nach UTC verschieben.
    Pflicht vor JSONL-Span-Vergleich (Konzept paragraph 4 Pattern E: Live-Stats
    tragen lokale Stempel, JSONL-Timestamps sind UTC -- beide auf UTC bringen).
    """
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def resolve_welle_span(welle_id: str, archive_date: date,
                       *, stats_dir: Path | None = None
                       ) -> tuple[datetime, datetime, str]:
    """Pro-Welle-Span-Resolver (Konzept paragraph 4 Pattern E, Stufe 1 + 3).

    Stufe 1 (live_stats_file): Existiert <stats_dir>/<welle-id>.json mit echtem
    Sekunden-Span (started_at/ended_at NICHT exakt 00:00:00 / 23:59:59 des Tages)?
    -> diesen Span nach UTC normalisiert zurueckgeben + span_source="live_stats_file".
    Stufe 2 (git_commit_fallback): geparkt fuer W-PC-Tok-4g-B.
    Stufe 3 (day_fallback): Pre-Lock-File-Welle ODER keine genauere Quelle
    -> voller Tagesbereich 00:00:00 .. 23:59:59 UTC. Legitime Systemgrenze
    (keine genauere Quelle vorhanden), explizit markiert -- nicht still.

    Defensiv: korrupte/unparsbare Live-Stats -> day_fallback_read_error + stderr-Notiz
    (loud catch, nicht still). Backward-Compat: Phase-3-Stats VOR dieser Welle
    haben kein _span_source -> Default-Annahme day_fallback (Konzept paragraph 3).

    Returns:
        (started_at_utc, ended_at_utc, span_source) -- beide datetimes tz-aware UTC.
        span_source in {"live_stats_file", "day_fallback", "day_fallback_read_error"}.
    """
    day_start = datetime(archive_date.year, archive_date.month, archive_date.day,
                         tzinfo=timezone.utc)
    day_end = datetime(archive_date.year, archive_date.month, archive_date.day,
                       23, 59, 59, tzinfo=timezone.utc)

    stats_dir = standard_ausgabe_ordner() if stats_dir is None else stats_dir
    stats_file = stats_dir / f"{welle_id}.json"
    if not stats_file.is_file():
        # Keine genauere Quelle (Pre-Lock-File-Welle ODER kein Live-Stats-File).
        return day_start, day_end, "day_fallback"

    try:
        live = json.loads(stats_file.read_text(encoding="utf-8"))
        started_raw = live["started_at"]
        ended_raw = live["ended_at"]
        live_start = _to_utc(_parse_iso(started_raw))
        live_end = _to_utc(_parse_iso(ended_raw))
    except (OSError, json.JSONDecodeError, KeyError, ValueError, TypeError) as exc:
        # Loud catch: Live-Stats-File existiert, ist aber korrupt/unparsbar.
        print(
            f"WARN resolve_welle_span: Live-Stats {stats_file} unlesbar "
            f"({type(exc).__name__}: {exc}) -> day_fallback",
            file=sys.stderr,
        )
        return day_start, day_end, "day_fallback_read_error"

    # Echter Sekunden-Span? (NICHT exakt der Tagesbereich des Welle-Datums.)
    # Ein Live-Stats-File dessen Span exakt 00:00:00..23:59:59 UTC ist liefert
    # keinen Mehrwert ueber day_fallback -> als day_fallback behandeln.
    if live_start == day_start and live_end == day_end:
        return day_start, day_end, "day_fallback"

    return live_start, live_end, "live_stats_file"


def aggregate_historisch(archive_path: Path, *, force_rebuild: bool = False,
                         output_dir: Path | None = None,
                         include_bands: bool = True) -> dict:
    """Aggregiert alle Wellen aus dem Erledigt-Archiv (Phase-3-Hauptlauf).

    Strategie (Pflicht-Disziplin Phase 3 Punkt 7):
    Collection-Pass-Optimierung: skip-existing default + Coverage-Cache pro Quelle.
    Tagesgranularity-Marker fuer Pre-Split-Wellen.
    Skip-existing wenn force_rebuild=False und Output-File existiert.

    Returns:
        Summary-dict: total_parsed, written, skipped_existing, by_set,
        match_status_counts, top_3_teuerste.
    """
    output_dir = standard_historisch_ordner() if output_dir is None else output_dir
    output_dir.mkdir(parents=True, exist_ok=True)
    wellen = parse_archive_wellen(archive_path)
    # SYS-04: Kalt-Baender mit-parsen (Default-Pfad); bei explizitem --archive-path
    # bleibt es single-file (dokumentierte Teilhistorie, CLI-Vertrag Codex W6)
    if include_bands:
        for bp in sorted(archive_path.parent.glob(_wurzeln.ARCHIV_ORDNER + "/Erledigt_Archiv_*.md")):
            wellen += parse_archive_wellen(bp)

    # Coverage-Start pro Quelle einmal ermitteln (fuer jsonl_missing-Marker)
    coverage_cache: dict[str, date | None] = {}
    def _coverage(jdir: Path) -> date | None:
        key = str(jdir)
        if key not in coverage_cache:
            coverage_cache[key] = _coverage_start_for_dir(jdir)
        return coverage_cache[key]

    written = 0
    skipped_existing = 0
    by_set_counter: Counter = Counter()
    match_counter: Counter = Counter()
    top_entries: list[tuple[int, str, str]] = []

    for entry in wellen:
        archive_date = date.fromisoformat(entry["archive_date"])
        set_id_raw = entry.get("set_id")
        bucket = set_id_raw if set_id_raw else MAIN_PRE_SPLIT_KEY
        out_subdir = output_dir / bucket
        out_subdir.mkdir(parents=True, exist_ok=True)
        out_path = out_subdir / f"{_welle_output_key(entry)}.json"

        # Skip-existing default
        if out_path.exists() and not force_rebuild and out_path.stat().st_size > 0:
            skipped_existing += 1
            by_set_counter[bucket] += 1
            # match_status aus bestehender Stats-Datei lesen, damit Re-Run-Bilanz konsistent
            # bleibt (W-PC-Tok-3 Auditor-Folge F2 2026-05-28 — Skip-Pfad-Bilanz-Heilung).
            # Loud-Catch: Lese-Fehler landen in eigener "skip_read_error"-Spur, nicht still.
            try:
                existing_stats = json.loads(out_path.read_text(encoding="utf-8"))
                match_counter[existing_stats.get("match_status", "skip_no_match_field")] += 1
            except (OSError, json.JSONDecodeError):
                match_counter["skip_read_error"] += 1
            continue

        jsonl_dirs = resolve_jsonl_dirs(archive_date, set_id_raw)
        # Pro-Welle-Span-Resolver (Konzept paragraph 4 Pattern E). Single-Welle ->
        # Live-Stats-File-Lookup moeglich. Cluster-Header (welle_ids[], kein einzelnes
        # welle_id) -> kein eindeutiges Stats-File -> day_fallback.
        single_welle_id = entry.get("welle_id") if "welle_ids" not in entry else None
        if single_welle_id:
            started_at, ended_at, span_source = resolve_welle_span(
                single_welle_id, archive_date,
            )
        else:
            started_at = datetime(archive_date.year, archive_date.month,
                                  archive_date.day, tzinfo=timezone.utc)
            ended_at = datetime(archive_date.year, archive_date.month,
                                archive_date.day, 23, 59, 59, tzinfo=timezone.utc)
            span_source = "day_fallback"

        # Coverage-Check: ist Welle-Datum vor Coverage-Start ALLER Quellen?
        coverage_starts = [_coverage(d) for d in jsonl_dirs if d.is_dir()]
        coverage_starts = [c for c in coverage_starts if c is not None]
        all_uncovered = (
            len(coverage_starts) > 0
            and all(archive_date < c for c in coverage_starts)
        )

        if all_uncovered:
            stats = _empty_stats(
                welle_id=entry.get("welle_id") or "_cluster",
                set_id=bucket,
                started_at=started_at,
                ended_at=ended_at,
                klasse=entry.get("klasse") or 0,
                match_status="jsonl_missing",
            )
        else:
            stats = aggregate_welle(
                welle_id=entry.get("welle_id") or "_cluster",
                set_id=bucket,
                started_at=started_at,
                ended_at=ended_at,
                klasse=entry.get("klasse") or 0,
                jsonl_dirs=jsonl_dirs,
                span_source=span_source,
            )

        # Historik-Felder anreichern
        stats["_historisch_granularity"] = "day"
        stats["_span_source"] = span_source
        stats["parser_status"] = entry["parser_status"]
        stats["parser_version"] = PARSER_VERSION
        stats["archive_line"] = entry["archive_line"]
        stats["archive_date"] = entry["archive_date"]
        stats["header_title"] = entry["header_title"]
        stats["jsonl_sources"] = [str(d) for d in jsonl_dirs]
        if "welle_ids" in entry:
            stats["welle_ids"] = entry["welle_ids"]
        if entry.get("date_suffix"):
            stats["date_suffix"] = entry["date_suffix"]

        atomic_write_json(str(out_path), stats, label="WELLE_STATS_HIST")
        written += 1
        by_set_counter[bucket] += 1
        match_counter[stats["match_status"]] += 1
        gesamt = stats.get("totals", {}).get("gesamt", 0) or 0
        top_entries.append((gesamt, entry.get("welle_id") or "_cluster", bucket))

    # _historisch/index.json schreiben — match_status aus geschriebenen Stats-Files
    # propagieren (W-PC-Tok-3 Auditor-Folge F2 2026-05-28). Loud-Catch bei Read-Fehler.
    index_entries = []
    for entry in wellen:
        bucket = entry.get("set_id") or MAIN_PRE_SPLIT_KEY
        out_path_for_index = output_dir / bucket / f"{_welle_output_key(entry)}.json"
        match_status_for_index: str | None = None
        try:
            if out_path_for_index.exists():
                _existing = json.loads(out_path_for_index.read_text(encoding="utf-8"))
                match_status_for_index = _existing.get("match_status")
        except (OSError, json.JSONDecodeError):
            match_status_for_index = "index_read_error"
        index_entries.append({
            "archive_line": entry["archive_line"],
            "archive_date": entry["archive_date"],
            "welle_id": entry.get("welle_id"),
            "welle_ids": entry.get("welle_ids"),
            "set_id": bucket,
            "klasse": entry.get("klasse"),
            "parser_status": entry["parser_status"],
            "match_status": match_status_for_index,
            "output_path": str(out_path_for_index),
        })
    index = {
        "parser_version": PARSER_VERSION,
        "archive_path": str(archive_path),
        "total_wellen": len(wellen),
        "written": written,
        "skipped_existing": skipped_existing,
        "entries": index_entries,
    }
    atomic_write_json(str(output_dir / "index.json"), index, label="WELLE_STATS_INDEX")

    # Top-3 teuerste Wellen
    top_entries.sort(reverse=True)
    top3 = top_entries[:3]

    return {
        "total_parsed": len(wellen),
        "written": written,
        "skipped_existing": skipped_existing,
        "by_set": dict(by_set_counter),
        "match_status_counts": dict(match_counter),
        "top_3_teuerste": top3,
    }


def print_historisch_summary(summary: dict) -> None:
    """Stdout-Summary nach --historisch-Lauf (Pflicht-Disziplin Punkt 8)."""
    print()
    print("=" * 70)
    print(f"Historik-Lauf abgeschlossen (Parser-Version {PARSER_VERSION}):")
    print(f"  Total geparst:    {summary['total_parsed']} Welle-Header")
    print(f"  Geschrieben:      {summary['written']}")
    print(f"  Skipped existing: {summary['skipped_existing']}")
    print()
    print("Pro Set/Bucket:")
    for bucket, count in sorted(summary["by_set"].items()):
        print(f"  {bucket:18s}  {count:3d} Wellen")
    print()
    print("match_status-Verteilung:")
    for status, count in sorted(summary["match_status_counts"].items()):
        print(f"  {status:25s}  {count:3d}")
    print()
    if summary["top_3_teuerste"]:
        print("Top-3 teuerste Wellen (gesamt-Tokens):")
        for gesamt, welle_id, bucket in summary["top_3_teuerste"]:
            print(f"  {_fmt_int(gesamt):>8s}  {welle_id:25s}  ({bucket})")
    print("=" * 70)


def _mk_assistant(ts: str, model: str, sid: str, out: int = 10,
                  inp: int = 5, cr: int = 100, cc: int = 20) -> str:
    """Selftest-Helfer: eine assistant-JSONL-Zeile mit usage."""
    return json.dumps({
        "type": "assistant", "timestamp": ts, "sessionId": sid,
        "message": {"model": model, "usage": {
            "input_tokens": inp, "output_tokens": out,
            "cache_read_input_tokens": cr, "cache_creation_input_tokens": cc,
            "cache_creation": {"ephemeral_1h_input_tokens": 0,
                               "ephemeral_5m_input_tokens": cc}}}})


def _mk_user(ts: str, sid: str, text: str) -> str:
    """Selftest-Helfer: eine user-JSONL-Zeile (Sub-Auftrag fuer Label)."""
    return json.dumps({
        "type": "user", "timestamp": ts, "sessionId": sid,
        "message": {"role": "user", "content": text}})


def run_selftest() -> int:
    """Fixture-Selftest fuer aggregate_subs/aggregate_welle (SYS-METRICS-01).

    Baut echte Projekt-Verzeichnisse <projekt>/<uuid>/subagents/agent-*.jsonl und
    prueft: live-Span erfasst Subs · day_fallback sperrt (Attribution-Tor) · kein
    subagents-Ordner · Sub ausserhalb Span · Dedup-Namespace (parallele Subs mit
    identischem sid/ts/out werden NICHT gegeneinander dedupt) · Main-Chain unberuehrt.
    """
    failures = []

    def check(name, cond):
        print(f"  [{'OK ' if cond else 'FAIL'}] {name}")
        if not cond:
            failures.append(name)

    sid = "sess1"
    ts_in = "2026-06-12T10:00:00.000Z"
    ts_in2 = "2026-06-12T10:05:00.000Z"
    ts_out = "2026-06-12T12:30:00.000Z"
    span_start = datetime(2026, 6, 12, 9, 0, 0, tzinfo=timezone.utc)
    span_end = datetime(2026, 6, 12, 11, 0, 0, tzinfo=timezone.utc)

    # --- Fixtures 1/2/5: ein Sub mit zwei in-span Turns ---
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp) / "G--01-Agent-set-x"
        subdir = base / sid / "subagents"
        subdir.mkdir(parents=True)
        (base / f"{sid}.jsonl").write_text(
            _mk_assistant(ts_in, "claude-opus-4-8", sid, out=50) + "\n",
            encoding="utf-8")
        (subdir / "agent-aaa.jsonl").write_text(
            "\n".join([
                _mk_user(ts_in, sid, "Bulk-Lese-Auftrag Foo"),
                _mk_assistant(ts_in, "claude-haiku-4-5", sid, out=10),
                _mk_assistant(ts_in2, "claude-haiku-4-5", sid, out=20),
            ]) + "\n", encoding="utf-8")

        st = aggregate_welle("W-X", "set-x", span_start, span_end,
                             jsonl_dirs=[base], span_source="live_stats_file")
        check("T1 subs_match_status=ok", st["subs_match_status"] == "ok")
        check("T1 ein Sub", len(st["subs"]) == 1)
        check("T1 turn_count=2", bool(st["subs"]) and st["subs"][0]["turn_count"] == 2)
        check("T1 subs_total.output=30", st["subs_total"]["output"] == 30)
        check("T1 Label gesetzt", bool(st["subs"]) and "Foo" in st["subs"][0]["label"])
        check("T1 Main-Chain unberuehrt (output=50)", st["totals"]["output"] == 50)

        st2 = aggregate_welle("W-X", "set-x", span_start, span_end,
                              jsonl_dirs=[base], span_source="day_fallback")
        check("T2 span_ambiguous_day_fallback",
              st2["subs_match_status"] == "span_ambiguous_day_fallback")
        check("T2 subs leer", st2["subs"] == [])
        check("T2 subs_total.gesamt=0", st2["subs_total"]["gesamt"] == 0)

        (subdir / "agent-aaa.jsonl").write_text(
            _mk_assistant(ts_out, "claude-haiku-4-5", sid, out=10) + "\n",
            encoding="utf-8")
        st5 = aggregate_welle("W-X", "set-x", span_start, span_end,
                              jsonl_dirs=[base], span_source="live_stats_file")
        check("T5 no_subs_in_span", st5["subs_match_status"] == "no_subs_in_span")

    # --- Fixture 3: kein subagents-Ordner ---
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp) / "G--01-Agent-set-x"
        (base / sid).mkdir(parents=True)
        (base / f"{sid}.jsonl").write_text(
            _mk_assistant(ts_in, "claude-opus-4-8", sid, out=50) + "\n",
            encoding="utf-8")
        st3 = aggregate_welle("W-X", "set-x", span_start, span_end,
                              jsonl_dirs=[base], span_source="live_stats_file")
        check("T3 no_subagent_dir", st3["subs_match_status"] == "no_subagent_dir")

    # --- Fixture 4: Dedup-Namespace (zwei parallele Subs, identisch sid/ts/out) ---
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp) / "G--01-Agent-set-x"
        subdir = base / sid / "subagents"
        subdir.mkdir(parents=True)
        (base / f"{sid}.jsonl").write_text(
            _mk_assistant(ts_in, "claude-opus-4-8", sid, out=10) + "\n",
            encoding="utf-8")
        (subdir / "agent-aaa.jsonl").write_text(
            _mk_assistant(ts_in, "claude-haiku-4-5", sid, out=10) + "\n",
            encoding="utf-8")
        (subdir / "agent-bbb.jsonl").write_text(
            _mk_assistant(ts_in, "claude-haiku-4-5", sid, out=10) + "\n",
            encoding="utf-8")
        st4 = aggregate_welle("W-X", "set-x", span_start, span_end,
                              jsonl_dirs=[base], span_source="live_stats_file")
        check("T4 beide parallelen Subs gezaehlt", len(st4["subs"]) == 2)
        check("T4 Main-Chain unberuehrt (output=10)", st4["totals"]["output"] == 10)

    # --- Fixture 6: Leerpfad (kein JSONL-Dir) -> Sub-Status entkoppelt+dokumentiert ---
    missing = Path(tempfile.gettempdir()) / "ks_metrics_nonexistent_dir_xyz123"
    st6 = aggregate_welle("W-X", "set-x", span_start, span_end,
                          jsonl_dirs=[missing], span_source="live_stats_file")
    check("T6 match_status=jsonl_dir_missing",
          st6["match_status"] == "jsonl_dir_missing")
    check("T6 subs_match_status=no_subagent_dir (entkoppelt)",
          st6["subs_match_status"] == "no_subagent_dir")
    check("T6 subs_total-Block da", st6["subs_total"]["gesamt"] == 0)

    print()
    if failures:
        print(f"SELFTEST FAIL: {len(failures)} Fehler -> {failures}")
        return 1
    print("SELFTEST OK: alle Sub-Token-Checks gruen.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Aggregiert Welle-Token-Stats aus Claude-Code-JSONL-Logs."
    )
    # Phase 3: Historik-Modus (mutually exclusive mit Phase-2-Live-Modus)
    parser.add_argument("--historisch", action="store_true",
                        help="Phase-3-Modus: alle Wellen aus Erledigt_Archiv.md rueckwirkend")
    parser.add_argument("--selftest", action="store_true",
                        help="Fixture-Selftest fuer Sub-Token-Erfassung (SYS-METRICS-01)")
    parser.add_argument("--archive-path", default=None,
                        help=f"Pfad zu Erledigt_Archiv.md (default <Papier-Wurzel>/{ARCHIV_REL.as_posix()}; "
                             f"Default parst zusaetzlich Kalt-Baender {_wurzeln.ARCHIV_ORDNER}/Erledigt_Archiv_*.md daneben — "
                             "explizit gesetzt = NUR diese Datei, Teilhistorie)")
    parser.add_argument("--force-rebuild", action="store_true",
                        help="Phase-3: Skip-existing aufheben und alle Stats neu schreiben")
    parser.add_argument("--historisch-output-dir", default=None,
                        help="Phase-3: Output-Verzeichnis (default <Sammelort>/_historisch)")
    # Phase 2: Live-Welle-Modus (alte CLI, unveraendert kompatibel)
    parser.add_argument("--welle-id", required=False,
                        help="Welle-ID (z.B. W-PC-Tok-2) -- Phase-2-Live-Welle")
    parser.add_argument("--set-id", required=False,
                        help="Set-ID -- Phase-2-Live-Welle")
    parser.add_argument("--started-at", required=False,
                        help="Welle-Start ISO-8601 mit Timezone")
    parser.add_argument("--ended-at", required=False,
                        help="Welle-Ende ISO-8601 mit Timezone")
    parser.add_argument("--klasse", type=int, default=0,
                        help="Welle-Klasse (0..4), default 0")
    parser.add_argument("--output", default=None,
                        help="Stats-Output-Pfad (default <Sammelort>/<welle-id>.json; Sammelort: "
                             "KS_PAPIER_ROOT, sonst Hauptordner)")

    args = parser.parse_args(argv)
    try:
        return _lauf(parser, args)
    except _wurzeln.WurzelFehler as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


def _lauf(parser: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    if args.selftest:
        return run_selftest()

    # Phase 3 Historik-Modus
    if args.historisch:
        # Mutually exclusive: Historik-Modus darf nicht mit Live-Welle-Args kombiniert werden
        if args.welle_id or args.set_id or args.started_at or args.ended_at:
            parser.error("--historisch ist mutually exclusive mit --welle-id/--set-id/--started-at/--ended-at")
        # Weiche haengt an gesetzt/nicht-gesetzt, NICHT an Pfad-String-Vergleich
        # (Codex W3: Slash-/Backslash-Formen des Default-Pfads waeren sonst Gluecksspiel)
        archive_path = Path(args.archive_path) if args.archive_path else standard_archiv_pfad()
        if not archive_path.is_file():
            print(f"ERROR: Archiv-Datei nicht gefunden: {archive_path}", file=sys.stderr)
            return 2
        output_dir = (Path(args.historisch_output_dir) if args.historisch_output_dir is not None
                      else standard_historisch_ordner())
        if not _output_guard(output_dir):
            return 2
        summary = aggregate_historisch(
            archive_path=archive_path,
            force_rebuild=args.force_rebuild,
            output_dir=output_dir,
            # explizit gesetzter --archive-path = bewusste Teilhistorie (nur diese Datei)
            include_bands=(args.archive_path is None),
        )
        print_historisch_summary(summary)
        return 0

    # Phase 2 Live-Welle-Modus (Pflicht-Args bei diesem Pfad)
    if not args.welle_id or not args.set_id or not args.started_at or not args.ended_at:
        parser.error("Phase-2-Live-Welle braucht --welle-id, --set-id, --started-at, --ended-at")

    started_at = _parse_iso(args.started_at)
    ended_at = _parse_iso(args.ended_at)
    # Defensiv: timezone-naive Inputs auf UTC heben
    if started_at.tzinfo is None:
        started_at = started_at.replace(tzinfo=timezone.utc)
    if ended_at.tzinfo is None:
        ended_at = ended_at.replace(tzinfo=timezone.utc)

    stats = aggregate_welle(
        welle_id=args.welle_id,
        set_id=args.set_id,
        started_at=started_at,
        ended_at=ended_at,
        klasse=args.klasse,
    )

    if args.output:
        output_path = Path(args.output)
    else:
        output_path = standard_ausgabe_ordner() / f"{args.welle_id}.json"

    if not _output_guard(output_path):
        return 2
    atomic_write_json(str(output_path), stats, label="WELLE_STATS")
    print_bilanz(stats)
    return 0


if __name__ == "__main__":
    sys.exit(main())
