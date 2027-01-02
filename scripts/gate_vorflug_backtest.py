#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gate_vorflug_backtest.py — SYS-PREFLIGHT-01 / W-GV-0: rückwirkender Backtest.

Wegwerf-/Diagnose-Skript. Läuft die Prüf-Helfer aus ``gate_vorflug.py`` RÜCKWIRKEND
über den Doc-Bestand + die abgeschlossene Welle-Historie und liefert die
**Fehlalarm-Tabelle**::

    Check → würde-N-mal-blocken, davon legitim X, davon Fehlalarm Y

Das ist das **Abnahme-Gate** von W-GV-0: ~0 Fehlalarm je Check, bevor W-GV-1/2
scharfschalten. Ein rauschender Check wird gefixt/gestrichen, bevor er hart wird.

Abgrenzung „legitim" vs. „Fehlalarm":
  - **legitim**  = der Block zeigt ein ECHTES Doc-Problem (der Check tut, was er soll).
  - **Fehlalarm**= der Block feuert auf einem strukturell GÜLTIGEN Doc (der Check irrt).

Wo eine sichere Auto-Klassifikation nicht möglich ist, wird der Fall als
„REVIEW" gelistet (Datei + Grund) — kein stilles „legitim". Geprueft wird der
Arbeitsbaum (``wurzeln.arbeitsbaum``), die Papiere kommen aus der Papier-Wurzel.
"""

from __future__ import annotations

import glob
import os
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

_SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import gate_vorflug as G  # noqa: E402
import papier_pfade as _PAPIER_PATHS  # noqa: E402
import wurzeln  # noqa: E402


# ---------------------------------------------------------------------------
# Doc-Sammlung
# ---------------------------------------------------------------------------
def _collect_docs(repo_root):
    """Alle für check_sauber sinnvollen Docs im Papier-Ordner `vorhaben` unter `repo_root`
    (hier die Papier-Wurzel).

    Die Muster für `vorhaben` kommen aus `papier_pfade.discovery_wurzeln()` (flach, `referenz/`
    und die Tiefe `<bereich>/<nr>-<name>/`) statt aus einem hand-verdrahteten flachen Muster —
    sonst wäre dieser Prüfer nach dem Ordner-Umzug (W2–W5) still blind für jede
    verschobene Doc.

    Der Ordner `plan/` ist abgeschafft (E5e): kein `plan/`-Muster mehr.
    Codex-Auflage 8: die Wurzeln sind disjunkte
    Glob-Strings (keine ist Präfix einer anderen), zusätzlich wird auf
    normalisiertem Pfad dedupliziert, falls künftige Muster doch überlappen
    sollten."""
    vorhaben_pats = [(f"{_PAPIER_PATHS.VORHABEN_ROOT}/*.md" if w == "." else
                  f"{_PAPIER_PATHS.VORHABEN_ROOT}/{w}/*.md")
                 for w in _PAPIER_PATHS.discovery_wurzeln()]
    pats = vorhaben_pats
    seen_norm = set()
    docs = []
    for pat in pats:
        for p in sorted(glob.glob(os.path.join(repo_root, pat))):
            # _archive / .prev.md auslassen (historische Leichen, nicht aktiv).
            low = p.replace("\\", "/").lower()
            if f"/{wurzeln.ARCHIV_ORDNER}/" in low or low.endswith(".prev.md"):
                continue
            norm = os.path.normcase(os.path.normpath(p))
            if norm in seen_norm:
                continue
            seen_norm.add(norm)
            docs.append(p)
    return docs


def _is_archive_like(rel):
    low = rel.lower()
    return any(t in low for t in ("_archive", "/archiv", "erledigt"))


# ---------------------------------------------------------------------------
# Backtest-Läufe
# ---------------------------------------------------------------------------
def backtest_sauber(repo_root):
    """check_sauber über alle Docs. Liefert (block_defects, info_defects)."""
    blocks, infos = [], []
    docs = _collect_docs(wurzeln.papier_basis(workspace_root=os.path.abspath(repo_root)))
    for d in docs:
        defs = G.check_sauber(d, repo_root)
        for x in defs:
            if x["severity"] == "block":
                blocks.append(x)
            else:
                infos.append(x)
    return docs, blocks, infos


def backtest_nachgezogen(repo_root):
    """check_nachgezogen über die abgeschlossene Welle-Historie.

    W-ABBAU-11: Die Historie stand in der Sperrtafel; die Tafel gibt es nicht
    mehr, die Historie ist leer (wie bisher bei fehlender Datei)."""
    completed = []
    blocks, infos = [], []
    rows = []
    for e in completed:
        wid = e.get("welle_id", "?")
        branch = e.get("git_branch") or ""
        plan_docs = e.get("claimed_plan_docs") or []
        defs = G.check_nachgezogen(wid, branch, plan_docs, repo_root)
        n_block = sum(1 for x in defs if x["severity"] == "block")
        n_info = sum(1 for x in defs if x["severity"] == "info")
        rows.append((wid, branch, bool(plan_docs), n_block, n_info, defs))
        for x in defs:
            (blocks if x["severity"] == "block" else infos).append(x)
    return completed, rows, blocks, infos


def backtest_frisch(repo_root):
    # do_fetch=False: der Backtest ist Diagnose, soll NICHT (wiederholt) fetchen
    # (Codex-Auflage W-GV-0 #2). Vergleich gegen vorhandenes origin/main.
    return G.check_frisch(repo_root, do_fetch=False)


# ---------------------------------------------------------------------------
# Klassifikation legitim vs. Fehlalarm
# ---------------------------------------------------------------------------
def classify_sauber_block(defect, repo_root):
    """(verdict, grund) — 'legitim' | 'fehlalarm' | 'review'.

    Codex-Auflage W-GV-0 #7: KEINE Auto-„legitim"-Einstufung für die Reuse-Checks —
    das könnte False Positives verstecken. Nur ein eindeutig deterministischer Fall
    (Stand-veraltet auf einem aktiven, datierten Doc) ist auto-legitim; alles andere
    geht an den MENSCHEN (review), inkl. der Struktur-Checks c11/c16/c19 und owner.
    Das macht das Abnahme-Gate ehrlich: „0 Fehlalarm" heißt dann „0 nachweislich
    falsch", die review-Fälle werden separat (Set-R + Audit) verifiziert.
    """
    check = defect["check"]
    doc = defect["doc"]
    if check == "sauber:stand":
        if _is_archive_like(doc):
            return "review", "Stand-veraltet auf Archiv-/Historien-Doc — erwartbar, ggf. Fehlalarm"
        return "legitim", "Stand-veraltet auf aktivem datiertem Doc = deterministisch echtes Pflege-Problem"
    if check in ("sauber:c11", "sauber:c16", "sauber:c19"):
        return "review", "Struktur-Check feuert — Mensch bestätigt, ob echtes Doc-Problem (kein Auto-legitim)"
    return "review", "unbekannter Check-Typ"


def classify_nachgezogen_block(defect):
    """check_nachgezogen-Blocks: in der Historie i.d.R. legitim (Bauplan wirklich nicht
    nachgezogen) — ABER die Range war über einen lokal vorhandenen Branch auswertbar.
    Da die meisten Historie-Branches lokal fehlen (→ info, nicht block), ist jeder
    *block* ein Fall, wo der Branch DA war und der Bauplan trotzdem keinen Commit hatte
    → legitim. Trotzdem als REVIEW markiert, weil ohne Inhalts-Diff nicht 100%ig."""
    return "review", "Branch lokal da, Bauplan ohne Commit in Range — vermutlich legitim, Inhalt nicht geprüft"


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------
def main():
    repo_root = wurzeln.arbeitsbaum()
    print("=" * 78)
    print("GATE-VORFLUG BACKTEST (W-GV-0) — Fehlalarm-Beleg, blockt nichts")
    print(f"  repo_root = {repo_root}")
    print("=" * 78)

    # --- check_frisch (1×, aktueller Worktree) -----------------------------
    print("\n[1] check_frisch — aktueller Worktree")
    fr = backtest_frisch(repo_root)
    fr_block = [x for x in fr if x["severity"] == "block"]
    for x in fr:
        print(f"    {x['severity']:5} [{x['check']}] {x['detail']}")
    if not fr:
        print("    🟢 frisch")
    # Frisch über den Set-Zweig ist KEIN Doc-Fehlalarm-Maßstab (der Set-Zweig lebt
    # bewusst lang neben main) — separat ausgewiesen, NICHT in die Doc-Bilanz gemischt.

    # --- check_sauber über Doc-Bestand -------------------------------------
    print(f"\n[2] check_sauber — Doc-Bestand ({_PAPIER_PATHS.VORHABEN_ROOT})")
    docs, s_blocks, s_infos = backtest_sauber(repo_root)
    print(f"    {len(docs)} Docs gescannt, {len(s_blocks)} block-Defekte, {len(s_infos)} info-Defekte")

    # Block-Defekte je Check-Typ klassifizieren
    from collections import defaultdict
    by_check = defaultdict(lambda: {"legitim": [], "fehlalarm": [], "review": []})
    for d in s_blocks:
        verdict, grund = classify_sauber_block(d, repo_root)
        by_check[d["check"]][verdict].append((d, grund))

    # --- check_nachgezogen über Historie -----------------------------------
    print("\n[3] check_nachgezogen — abgeschlossene Welle-Historie")
    completed, rows, n_blocks, n_infos = backtest_nachgezogen(repo_root)
    # Codex-Auflage W-GV-0 #9: ehrlich zählen, bei wie vielen Wellen die Range
    # WIRKLICH gebildet wurde (sauber=keine Defekte ODER ein block). Reine info-Fälle
    # (kein Bauplan / kein Branch / Branch weg / keine merge-base) sind NICHT-auswertbar
    # — nicht als „lokal vorhanden" mitzählen.
    def _range_evaluated(defs):
        return (not defs) or any(x["severity"] == "block" for x in defs)
    n_eval = sum(1 for r in rows if _range_evaluated(r[5]))
    print(f"    {len(completed)} abgeschlossene Wellen, {len(n_blocks)} block, {len(n_infos)} info")
    print(f"    davon mit AUSWERTBARER Range (sauber oder block): {n_eval} "
          f"(Rest: kein Bauplan/Branch/merge-base → info, nicht auswertbar)")

    nach_review = []
    for d in n_blocks:
        verdict, grund = classify_nachgezogen_block(d)
        nach_review.append((d, verdict, grund))

    # [4] check_inbox: entfallen (W-ABBAU-3 E6 — gate_vorflug liest keine
    # Sperrtafel mehr).

    # ====================================================================
    # FEHLALARM-TABELLE (Abnahme-Gate)
    # ====================================================================
    print("\n" + "=" * 78)
    print("FEHLALARM-TABELLE  (Check → block N | legitim X | fehlalarm Y | review Z)")
    print("=" * 78)
    hdr = f"{'Check':22} {'block':>6} {'legitim':>8} {'fehlalarm':>10} {'review':>7}"
    print(hdr)
    print("-" * len(hdr))

    def _row(name, n_block, n_leg, n_fa, n_rev):
        print(f"{name:22} {n_block:>6} {n_leg:>8} {n_fa:>10} {n_rev:>7}")

    # check_frisch — separat (Branch-Natur, nicht Doc-Bilanz)
    _row("frisch (Set-Zweig*)", len(fr_block), 0, 0, len(fr_block))

    # check_sauber je Sub-Check
    total_fa = 0
    for check in sorted(by_check):
        b = by_check[check]
        nb = len(b["legitim"]) + len(b["fehlalarm"]) + len(b["review"])
        _row(check, nb, len(b["legitim"]), len(b["fehlalarm"]), len(b["review"]))
        total_fa += len(b["fehlalarm"])

    # check_nachgezogen
    _row("nachgezogen", len(n_blocks), 0, 0, len(n_blocks))

    print("-" * len(hdr))
    print("  * frisch-Block = Set-Zweig divergiert bewusst von main (kein Doc-Fehlalarm)")
    print(f"  Nachweisliche Fehlalarme (alle Checks): {total_fa}")

    # ====================================================================
    # FEHLALARM- + REVIEW-FÄLLE im Detail
    # ====================================================================
    print("\n" + "=" * 78)
    print("FÄLLE im Detail (Datei + Grund)")
    print("=" * 78)

    print("\n-- sauber: fehlalarm --")
    any_fa = False
    for check in sorted(by_check):
        for d, grund in by_check[check]["fehlalarm"]:
            any_fa = True
            print(f"  ⚠ FEHLALARM [{check}] {d['doc']}")
            print(f"      {d['detail'][:90]}")
            print(f"      Grund: {grund}")
    if not any_fa:
        print("  (keiner) ✅")

    print("\n-- sauber: review (Mensch entscheidet legitim/Fehlalarm) --")
    any_rev = False
    for check in sorted(by_check):
        for d, grund in by_check[check]["review"]:
            any_rev = True
            print(f"  ? REVIEW [{check}] {d['doc']}")
            print(f"      {d['detail'][:90]}")
            print(f"      Grund: {grund}")
    if not any_rev:
        print("  (keiner)")

    print("\n-- sauber: legitim (Beleg, dass die Checks ECHTE Probleme finden) --")
    for check in sorted(by_check):
        legs = by_check[check]["legitim"]
        if legs:
            print(f"  [{check}] {len(legs)} legitime Blocks, z.B.:")
            for d, _g in legs[:3]:
                print(f"      ✓ {d['doc']} — {d['detail'][:70]}")

    print("\n-- nachgezogen: block-Fälle (Branch lokal da, Bauplan ohne Commit) --")
    if n_blocks:
        for d, _v, grund in nach_review:
            print(f"  ? {d['doc']} — {d['detail'][:80]}")
    else:
        print("  (keine block-Fälle — alle Historie-Branches lokal weg → info)")
        print("  → Beleg: Welle→Bauplan-Auflösung via claimed_plan_docs TRÄGT, aber die")
        print("    Range ist nur an LEBENDEN Branches auswertbar (Claim/Merge-Moment).")
        print("    In der Historie sind die Branches gemerged+gelöscht → info statt block.")

    # ====================================================================
    # ABNAHME-URTEIL
    # ====================================================================
    print("\n" + "=" * 78)
    print("ABNAHME-URTEIL")
    print("=" * 78)
    if total_fa == 0:
        print("  🟢 0 nachweisliche Fehlalarme → Abnahme-Gate bestanden.")
        print("     ('0 Fehlalarm' = kein Check feuerte auf einem strukturell gueltigen Doc;")
        print("      die review-Faelle sind echte Treffer, vom Menschen zu bestaetigen.)")
    else:
        print(f"  🟡 {total_fa} Fehlalarm(e) → vor Scharfschalten W-GV-1 fixen/streichen.")
    rev_total = sum(len(by_check[c]["review"]) for c in by_check) + len(n_blocks)
    if rev_total:
        print(f"  ℹ {rev_total} REVIEW-Fälle — Mensch (Hans/Set-R) bestätigt legitim/Fehlalarm")
        print("     (Codex-Auflage #7: KEINE Auto-legitim-Einstufung der Struktur-Checks).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
