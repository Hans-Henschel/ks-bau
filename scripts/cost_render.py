#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Kosten-Viewer (SYS-COSTVIEW-001 Teil 1) — historische Kosten-Ansicht.

Liest die per-Welle Kosten-Quittungen (Beleg-Ordner `welle_stats`, `*.json`) READ-ONLY von
der Platte (Hauptordner, wie board_render seine Single-Source) und aggregiert sie
zu einer Browser-Ansicht: drei getrennte Hauptzahlen (Main-Chain / Subs / Gesamt)
+ Aufschlüsselung pro Modell / Set / Tag + Wellen-Tabelle.

Codex-Auflagen (sys-costview-001_plan_review, 2026-06-15):
- top-level-Glob `*.json` schließt das `_historisch/`-Archiv (Unterordner) aus.
- `totals.gesamt` ist NUR Main-Chain — Subs separat (`subs_total.gesamt`), nie
  in eine Zahl vermischt.
- feldweise defensiv: Zettel ohne harte Token-Summe werden GEZÄHLT + getrennt
  ausgewiesen, nie still als 0 in Summen aufgenommen.
- alle Zettel-Werte HTML-escaped (Sub-Labels können Freitext enthalten).

Aufruf:  python3 scripts/cost_render.py            → Text-Bilanz nach stdout
         python3 scripts/cost_render.py --html     → schreibt _runtime/COST.html
"""
import argparse
import glob
import html
import io
import json
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def _h(text, n=None):
    """HTML-escapen; bei n kürzen + Volltext als Hover-Tooltip. Klasse 0 bleibt 0.

    Kopie aus `board_render._h` (W-ABBAU-3 E7): der Kosten-Viewer hängt nicht
    mehr am Board-Renderer."""
    if text is None:
        s = ""
    elif not isinstance(text, str):
        s = str(text)
    else:
        s = text
    s = s.strip()
    if n and len(s) > n:
        return f'<span title="{html.escape(s)}">{html.escape(s[:n - 1])}…</span>'
    return html.escape(s)


try:
    from welle_stats_aggregator import _parse_iso  # noqa: E402
except Exception:  # pragma: no cover - Fallback wenn Aggregator-Import scheitert
    def _parse_iso(ts_raw):
        if ts_raw.endswith("Z"):
            ts_raw = ts_raw[:-1] + "+00:00"
        return datetime.fromisoformat(ts_raw)

# --- Pfade (wie board_render: Quelle IMMER aus dem Hauptordner) --------------
import wurzeln as _wurzeln  # noqa: E402 (W-BAUSYS-UMZUG-A: Ort aus der einen Quelle (Register-Zeile rolle=bau_system))
MAIN_ROOT = os.environ.get("KS_MAIN_ROOT", _wurzeln.DEFAULT_MAIN_ROOT)
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WELLE_STATS_DIR = os.path.join(MAIN_ROOT, "docs", "belege", "welle_stats")
COST_HTML_PATH = os.path.join(REPO_ROOT, "_runtime", "COST.html")

TABLE_CAP = 100  # Tabellen-Kappung (bei ~114 fast vollständig; greift erst bei Wachstum)


# --- Hilfen ----------------------------------------------------------------
def _fmt_tok(n):
    """Token kompakt: 4_022_460_720 -> '4.02 Mrd', 358_184_750 -> '358.2 Mio'."""
    try:
        n = float(n)
    except (TypeError, ValueError):
        return "?"
    if n >= 1_000_000_000:
        return f"{n / 1_000_000_000:.2f} Mrd"
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f} Mio"
    if n >= 1_000:
        return f"{n / 1_000:.1f}k"
    return str(int(n))


def _num(v):
    """Robuste Zahl: nur echte >0-Zahl zählt, sonst None (nicht still 0)."""
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)) and v > 0:
        return v
    return None


def _d(v):
    """dict-Wächter: nur echtes dict, sonst {} — gegen Nicht-dict-Schema-Fallen."""
    return v if isinstance(v, dict) else {}


def _add_models(acc, models):
    """Modell-Token additiv: nur str-Key + echte >0-Zahl (kein bool/negativ/None)."""
    for m, t in models.items():
        tv = _num(t)
        if tv is not None and isinstance(m, str):
            acc[m] = acc.get(m, 0) + tv


def _zettel_datum(z):
    """started_at -> 'YYYY-MM-DD', defensiv '?' bei fehlend/kaputt."""
    raw = z.get("started_at") or z.get("ended_at")
    if not isinstance(raw, str) or not raw:
        return "?"
    try:
        return _parse_iso(raw).date().isoformat()
    except (ValueError, TypeError):
        return "?"


def _haupt_modell(models):
    """Modell mit den meisten Main-Tokens (für die Tabellen-Spalte)."""
    if not isinstance(models, dict) or not models:
        return "?"
    best, best_t = "?", -1
    for m, t in models.items():
        tv = _num(t) or 0
        if isinstance(m, str) and tv > best_t:
            best, best_t = m, tv
    return best


# --- Die EINE Daten-Sammel-Funktion (read-only) ----------------------------
def collect_cost_data(stats_dir=None):
    """Globt top-level Live-Zettel + aggregiert. KEIN zweiter Datenweg.

    Liefert ein dict mit drei getrennten Hauptzahlen + Aufschlüsselungen +
    Wellen-Liste (neueste zuerst) + ehrlicher Abdeckungs-Zählung.
    """
    standard = stats_dir is None
    stats_dir = stats_dir or WELLE_STATS_DIR
    # top-level *.json — Unterordner (_historisch/) bewusst NICHT rekursiv.
    paths = sorted(glob.glob(os.path.join(stats_dir, "*.json")))
    if standard:
        # W-ABBAU-5: der Altbestand liegt seit dem Umzug im Archiv (plan, welle_stats).
        # Beide Orte lesen, je Dateiname einmal (der Live-Ort gewinnt: nie doppelt zaehlen).
        gesehen = {os.path.basename(p) for p in paths}
        archiv = os.path.join(MAIN_ROOT, "_archive", "plan", "welle_stats")
        paths += [p for p in sorted(glob.glob(os.path.join(archiv, "*.json")))
                  if os.path.basename(p) not in gesehen]
        paths.sort()

    wellen = []
    ohne_messung = []   # valide JSON, aber keine harte Main-Token-Summe
    n_unlesbar = 0      # JSON kaputt
    main_sum = subs_sum = 0
    pro_modell, pro_set, pro_tag, sub_modelle = {}, {}, {}, {}

    for p in paths:
        try:
            with io.open(p, "r", encoding="utf-8") as f:
                z = json.load(f)
        except (OSError, ValueError):
            n_unlesbar += 1
            continue
        if not isinstance(z, dict):
            n_unlesbar += 1
            continue

        wid = z.get("welle_id")
        wid = wid if isinstance(wid, str) and wid else os.path.splitext(os.path.basename(p))[0]
        sid = z.get("set_id")
        sid = sid if isinstance(sid, str) and sid else "?"
        main = _num(_d(z.get("totals")).get("gesamt"))

        if main is None:
            ohne_messung.append(wid)
            continue

        subs = _num(_d(z.get("subs_total")).get("gesamt")) or 0
        datum = _zettel_datum(z)
        # Schema-Fallen: totals/subs_total/main_chain/models mal Nicht-dict (Liste) —
        # _d() liefert nur echtes dict, sonst {}; nie .get()/.items() auf Nicht-dict.
        models = _d(_d(z.get("main_chain")).get("models"))

        main_sum += main
        subs_sum += subs
        pro_set[sid] = pro_set.get(sid, 0) + main
        pro_tag[datum] = pro_tag.get(datum, 0) + main
        _add_models(pro_modell, models)
        # Sub-Modell-Split best-effort (Schema speichert keine per-Turn-Aufteilung).
        subs_list = z.get("subs")
        for sub in (subs_list if isinstance(subs_list, list) else []):
            if isinstance(sub, dict):
                _add_models(sub_modelle, _d(sub.get("models")))

        wellen.append({
            "welle_id": wid, "set_id": sid, "datum": datum,
            "klasse": z.get("klasse"), "main": main, "subs": subs,
            "modell": _haupt_modell(models),
        })

    wellen.sort(key=lambda w: (w["datum"], w["welle_id"]), reverse=True)
    return {
        "wellen": wellen,
        "ohne_messung": ohne_messung,
        "n_total": len(paths),
        "n_valide": len(wellen),
        "n_ohne": len(ohne_messung),
        "n_unlesbar": n_unlesbar,
        "main_sum": main_sum,
        "subs_sum": subs_sum,
        "gesamt_sum": main_sum + subs_sum,
        "pro_modell": pro_modell,
        "modell_split_sum": sum(pro_modell.values()),
        "pro_set": pro_set,
        "pro_tag": pro_tag,
        "sub_modelle": sub_modelle,
        "now_iso": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
    }


# --- HTML-Ansicht ----------------------------------------------------------
_COST_CSS = """
*{box-sizing:border-box;} body{margin:0;background:#0f1115;color:#e6e9ef;
font:14px/1.5 system-ui,'Segoe UI',Roboto,sans-serif;padding:14px 18px;}
h1{font-size:16px;margin:0 0 4px;} .stamp{color:#9aa3b2;font-size:12px;margin-bottom:12px;}
.totals{display:flex;gap:10px;flex-wrap:wrap;margin-bottom:14px;}
.tot{background:#1a1d24;border:1px solid #2a2f3a;border-radius:8px;padding:8px 14px;}
.tot .v{font-size:18px;font-weight:600;} .tot .l{color:#9aa3b2;font-size:12px;}
.tot.gesamt{border-left:3px solid #4ea1ff;}
h2{font-size:13px;color:#9aa3b2;margin:16px 0 6px;text-transform:uppercase;letter-spacing:.04em;}
.bar{display:flex;align-items:center;gap:8px;margin:3px 0;}
.bar .name{width:160px;color:#cbd2dc;font-size:13px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}
.bar .track{flex:1;background:#1a1d24;border-radius:4px;height:14px;overflow:hidden;}
.bar .fill{height:100%;background:#4ea1ff;}
.bar .val{width:90px;text-align:right;color:#cbd2dc;font-size:12px;}
table{border-collapse:collapse;width:100%;margin-top:6px;font-size:13px;}
th,td{text-align:left;padding:4px 8px;border-bottom:1px solid #1f242d;}
th{color:#9aa3b2;font-weight:600;} td.num{text-align:right;font-variant-numeric:tabular-nums;}
.warn{color:#ffcf6b;font-size:12px;margin-top:8px;}
.muted{color:#9aa3b2;}
"""


def _bars(title, mapping, total, limit=8):
    """Balken-Block (Name + Balken + Wert), absteigend, escaped."""
    if not mapping:
        return ""
    rows = sorted(mapping.items(), key=lambda x: -x[1])[:limit]
    out = [f"<h2>{_h(title)}</h2>"]
    for name, val in rows:
        pct = (val / total * 100) if total else 0
        out.append(
            '<div class="bar"><span class="name">' + _h(name) + '</span>'
            '<span class="track"><span class="fill" style="width:%.1f%%"></span></span>'
            '<span class="val">' % pct + _h(_fmt_tok(val)) + '</span></div>'
        )
    return "".join(out)


def render_cost_html(d):
    """Browser-Ansicht (volles HTML-Dokument) — spiegelt collect_cost_data 1:1."""
    abdeckung = (
        f"{d['n_valide']} gemessen · {d['n_ohne']} ohne harte Summe"
        + (f" · {d['n_unlesbar']} unlesbar" if d["n_unlesbar"] else "")
        + f" · von {d['n_total']} Zetteln"
    )
    totals = (
        '<div class="totals">'
        '<div class="tot"><div class="v">' + _h(_fmt_tok(d["main_sum"])) +
        '</div><div class="l">Hauptchat</div></div>'
        '<div class="tot"><div class="v">' + _h(_fmt_tok(d["subs_sum"])) +
        '</div><div class="l">Subagenten</div></div>'
        '<div class="tot gesamt"><div class="v">' + _h(_fmt_tok(d["gesamt_sum"])) +
        '</div><div class="l">Gesamt</div></div>'
        '</div>'
    )

    bars = _bars("Pro Modell (Hauptchat)", d["pro_modell"], d["main_sum"])
    # Ehrlichkeit (keine stille Differenz): wenn der Modell-Split < Gesamt-Main ist,
    # weisen wir die Abdeckung aus, statt eine Lücke unsichtbar zu lassen.
    split = d.get("modell_split_sum", 0)
    if d["main_sum"] and split < d["main_sum"]:
        pct = 100 * split / d["main_sum"]
        bars += ('<div class="muted">Modell-Split deckt ' + _h(_fmt_tok(split)) + ' von '
                 + _h(_fmt_tok(d["main_sum"])) + f' ab ({pct:.0f}%) — Rest: Zettel ohne '
                 'Modell-Aufschlüsselung.</div>')
    bars += (_bars("Pro Set (Hauptchat)", d["pro_set"], d["main_sum"])
             + _bars("Pro Tag (Hauptchat)", d["pro_tag"], d["main_sum"], limit=14))
    if d["sub_modelle"]:
        bars += _bars("Sub-Modelle (separat)", d["sub_modelle"], d["subs_sum"])

    rows = []
    for w in d["wellen"][:TABLE_CAP]:
        kl = w.get("klasse")
        kl_disp = f"Kl-{_h(kl)}" if kl is not None else "—"
        rows.append(
            "<tr><td>" + _h(w["welle_id"], 32) + "</td><td>" + _h(w["datum"]) +
            "</td><td>" + _h(w["set_id"]) + "</td><td>" + kl_disp +
            "</td><td>" + _h(w["modell"], 22) + "</td>"
            '<td class="num">' + _h(_fmt_tok(w["main"])) + "</td>"
            '<td class="num">' + _h(_fmt_tok(w["subs"]) if w["subs"] else "–") + "</td></tr>"
        )
    rest = max(0, len(d["wellen"]) - TABLE_CAP)
    cap_note = (f'<div class="muted">… {rest} weitere ausgeblendet (Kappung {TABLE_CAP}).</div>'
                if rest else "")
    table = (
        "<h2>Wellen (neueste zuerst)</h2>"
        "<table><tr><th>Welle</th><th>Datum</th><th>Set</th><th>Kl</th>"
        "<th>Modell</th><th>Hauptchat</th><th>Subs</th></tr>"
        + "".join(rows) + "</table>" + cap_note
    )

    warn = ""
    if d["ohne_messung"]:
        warn = ('<div class="warn">⚠ ' + str(d["n_ohne"]) +
                ' Zettel ohne harte Token-Summe (Alt-/Notiz-Format) — nicht in den Summen.</div>')

    return (
        "<!DOCTYPE html>\n<html lang=\"de\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
        "<title>Kosten-Übersicht</title><style>" + _COST_CSS + "</style></head><body>"
        "<h1>Kosten-Übersicht</h1>"
        '<div class="stamp">' + _h(abdeckung) + " · Stand " + _h(d["now_iso"]) +
        " · read-only</div>"
        + totals + bars + table + warn +
        "</body></html>\n"
    )


def build_cost_html():
    """Server-Einstieg: sammeln + rendern, kein zweiter Datenweg."""
    return render_cost_html(collect_cost_data())


def _text_bilanz(d):
    """Kompakte Text-Bilanz für die CLI (ohne --html)."""
    lines = [
        f"Kosten-Übersicht ({d['now_iso']})",
        f"  Zettel: {d['n_total']} · gemessen {d['n_valide']} · ohne Summe {d['n_ohne']}"
        + (f" · unlesbar {d['n_unlesbar']}" if d["n_unlesbar"] else ""),
        f"  Hauptchat: {_fmt_tok(d['main_sum'])}  +  Subs: {_fmt_tok(d['subs_sum'])}"
        f"  =  Gesamt: {_fmt_tok(d['gesamt_sum'])}",
        "  Top-Modelle (Main): " + ", ".join(
            f"{m} {_fmt_tok(t)}" for m, t in sorted(d["pro_modell"].items(), key=lambda x: -x[1])[:4]
        ),
    ]
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Kosten-Viewer (SYS-COSTVIEW-001 Teil 1).")
    ap.add_argument("--html", action="store_true",
                    help=f"HTML nach {COST_HTML_PATH} schreiben (statt Text-Bilanz).")
    args = ap.parse_args(argv)
    d = collect_cost_data()
    if args.html:
        os.makedirs(os.path.dirname(COST_HTML_PATH), exist_ok=True)
        with io.open(COST_HTML_PATH, "w", encoding="utf-8") as f:
            f.write(render_cost_html(d))
        print(f"[cost_render] geschrieben: {COST_HTML_PATH}")
    else:
        print(_text_bilanz(d))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
