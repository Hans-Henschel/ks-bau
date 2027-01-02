#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gate_vorflug.py — SYS-PREFLIGHT-01 / W-GV-0: die vier objektiven Prüf-Helfer.

Vertrag (Reihenfolge + Exit-Codes, kanonisch): regeln/bevor-ein-subagent-gebrieft-wird/regel_bau_phasen_start_preflight_dispatch_2026-11-15_ticket-1978.md
Phase PREFLIGHT, `WFB-PRE-01` (frisch) · `-02` (inbox) · `-03` (sauber) ·
`-04` (nachgezogen) · `-04a` (skelett). Bei Widerspruch gilt das Doc, NICHT
dieses Skript.

Reine Funktionen (KEINE Seiteneffekte, KEIN sys.exit — das lebt nur im CLI-main).
Jeder Helfer liefert eine Liste von Defekt-Dicts::

    [{"check": str, "severity": "block"|"info", "doc": str, "detail": str}, ...]

Leere Liste = sauber.

Die vier Säulen (Archiv-Bauplan BAUPLAN_SYS-PREFLIGHT-01_plan-start-preflight.md):
  a) check_frisch       — Worktree vs. origin/main (behind / divergent)
  b) check_inbox        — W-ABBAU-3 (E6): nach session_bausteine.py verschoben;
                          dieses Modul liest keine Sperrtafel mehr
  c) check_sauber       — die objektiven Doc-Regeln (REUSE aus hygiene_checks —
                          importiert, NICHT nachgebaut)
  d) check_nachgezogen  — hat der Welle-Bauplan in der Merge-Base-Range einen Commit?

Pfade sind auf ``__file__`` geankert (NICHT CWD-relativ) — Hans startet Skripte aus
``scripts/``; CWD-relative Pfade verdoppeln sich sonst zu ``scripts/scripts/`` (Memory
[[feedback_spike_cwd_independent]]).

W-GV-0 verdrahtet NICHTS in Claim/Merge — das sind W-GV-1/2. Hier nur die Helfer +
CLI + Selftest, plus der Backtest (gate_vorflug_backtest.py).
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys

try:  # robust gegen Windows-Konsolen-Encoding (verbatim-Muster aus hygiene_checks)
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

# ---------------------------------------------------------------------------
# Pfad-Verankerung — auf __file__, NICHT auf CWD (Memory feedback_spike_cwd_independent).
# ---------------------------------------------------------------------------
_SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))     # .../<repo>/scripts (nur Code-Ort)
# Reuse-Module liegen neben diesem Skript in scripts/ → Import-Pfad sicherstellen.
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)
import wurzeln  # noqa: E402 (Ort des Hauptordners aus der einen Quelle)
from start_hilfe import verborgen_kwargs  # noqa: E402  (Fenster-Verbot: Kindprozess ohne Konsolenfenster)
# Hauptordner-Single-Source: Ort-Einstellung bzw. KS_MAIN_ROOT, sonst Lage des Hauptordners.
MAIN_ROOT_DEFAULT = wurzeln.hauptordner_ort()


# ---------------------------------------------------------------------------
# Defekt-Helfer (einheitliches Dict-Format)
# ---------------------------------------------------------------------------
def _defect(check, severity, doc, detail, code=None):
    """Einheitliches Defekt-Dict. ``code`` (W-GV-1, Codex-Auflage A4/A5): ein STABILES
    Maschinen-Signal, an dem das Gate fail-closed entscheidet, statt am Detail-Text zu
    matchen (der sich ändern darf). None für gewöhnliche block/info-Defekte."""
    return {"check": check, "severity": severity, "doc": doc, "detail": detail, "code": code}


def _git(args, cwd, timeout=30, env=None):
    """git-Aufruf, fail-soft. Liefert (returncode, stdout, stderr) — wirft NICHT.

    Bei fehlendem git / Timeout: returncode != 0 + stderr gesetzt, kein Crash
    (die Helfer wandeln das in info-Defekte um, nicht in Exceptions).
    """
    try:
        p = subprocess.run(
            ["git"] + args,
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=env,
            **verborgen_kwargs(),
        )
        return p.returncode, p.stdout.strip(), p.stderr.strip()
    except subprocess.TimeoutExpired:
        return 124, "", f"timeout nach {timeout}s"
    except FileNotFoundError as exc:
        return 127, "", f"git nicht gefunden: {exc}"
    except Exception as exc:  # pragma: no cover - defensiv
        return 1, "", f"{type(exc).__name__}: {exc}"


# ===========================================================================
# a) check_frisch — Worktree vs. origin/main
# ===========================================================================
def check_frisch(worktree_root, do_fetch=True):
    """Ist der Worktree gegenüber origin/main aktuell?

    Ablauf: optional ``git fetch origin main``, dann behind/ahead GETRENNT zählen.

      - behind>0 & ahead>0  → "divergent"  (block)
      - behind>0 & ahead==0 → "behind"     (block)
      - sonst                → sauber
      - fetch-Fehler         → info-Defekt (kein Crash); Zählung läuft best-effort weiter

    ``do_fetch`` (Default True): vor dem Vergleich ``git fetch origin main``. Das ist
    eine DEKLARIERTE, erlaubte Vorab-Sync-Operation (Codex-Auflage W-GV-0 #1/#2): sie
    berührt NUR remote-tracking-Refs (``.git/refs/remotes`` + ``FETCH_HEAD``), NIE den
    Worktree oder den Index — also keine inhaltliche Mutation. Kontexte, die strikt
    seiteneffektfrei sein müssen (z.B. der Backtest, der nicht wiederholt fetchen soll),
    rufen mit ``do_fetch=False``; dann läuft der Vergleich gegen das vorhandene (evtl.
    ältere) origin/main + ein info-Hinweis.
    """
    defects = []
    doc = worktree_root

    if do_fetch:
        rc, _out, err = _git(["fetch", "origin", "main"], worktree_root)
        if rc != 0:
            # Fetch fehlgeschlagen → origin/main evtl. stale. Kein Crash, info-Defekt,
            # Zählung läuft auf dem (möglicherweise alten) origin/main best-effort weiter.
            defects.append(_defect(
                "frisch", "info", doc,
                f"git fetch origin main fehlgeschlagen ({err or 'rc=%d' % rc}) — "
                f"origin/main evtl. veraltet, Frisch-Urteil unsicher",
                code="fetch_failed",
            ))
    else:
        defects.append(_defect(
            "frisch", "info", doc,
            "do_fetch=False — origin/main NICHT aufgefrischt; Frisch-Urteil gegen "
            "evtl. älteren Stand (seiteneffektfreier Modus)",
            code="no_fetch",
        ))

    # behind = Commits in origin/main, die HEAD fehlen.
    rc_b, behind_s, err_b = _git(["rev-list", "--count", "HEAD..origin/main"], worktree_root)
    # ahead  = Commits in HEAD, die origin/main fehlen.
    rc_a, ahead_s, err_a = _git(["rev-list", "--count", "origin/main..HEAD"], worktree_root)

    if rc_b != 0 or rc_a != 0:
        defects.append(_defect(
            "frisch", "info", doc,
            f"rev-list gegen origin/main nicht auswertbar "
            f"(behind-rc={rc_b} ahead-rc={rc_a}: {err_b or err_a or 'unbekannt'})",
            code="eval_failed",
        ))
        return defects

    try:
        behind = int(behind_s or "0")
        ahead = int(ahead_s or "0")
    except ValueError:
        defects.append(_defect(
            "frisch", "info", doc,
            f"rev-list-Ausgabe nicht numerisch (behind={behind_s!r} ahead={ahead_s!r})",
            code="eval_failed",
        ))
        return defects

    if behind > 0 and ahead > 0:
        defects.append(_defect(
            "frisch", "block", doc,
            f"divergent zu origin/main: {behind} Commits hinterher UND {ahead} voraus "
            f"— Mensch muss auflösen (kein Auto-ff)",
        ))
    elif behind > 0:
        defects.append(_defect(
            "frisch", "block", doc,
            f"{behind} Commits hinter origin/main — erst frisch ziehen (ff)",
        ))
    # behind==0 → sauber (ahead>0 allein ist normal für einen Welle-Branch).
    return defects


# ===========================================================================
# b) check_inbox — W-ABBAU-3 (E6): samt _load_locks nach session_bausteine.py
# verschoben (Rufer alt: zwei gelöschte Module). Dieses
# Modul liest keine Sperrtafel mehr; das CLI-Verb `inbox` ist entfallen.
# ===========================================================================


# ===========================================================================
# c) check_sauber — objektive Doc-Regeln (REUSE, kein Duplikat)
# ===========================================================================
def _rel_to_repo(path, repo_root):
    """Repo-relativer Forward-Slash-Pfad (zum Vergleich mit hygiene `datei`-Feldern).

    Codex-Auflage W-GV-0 #3: ein RELATIVER ``path`` (z.B. ``vorhaben/bau-system/1500-x/X.md`` unter docs, aus
    einem Lock-Eintrag) wird auf ``repo_root`` geankert, NICHT auf das CWD — sonst
    verdoppelt er sich beim Start aus ``scripts/`` zu ``scripts/docs/...`` und ``git log``
    zählt falsch ([[feedback_spike_cwd_independent]]).
    """
    p = path
    if not os.path.isabs(p):
        p = os.path.join(repo_root, p)
    try:
        rel = os.path.relpath(os.path.abspath(p), os.path.abspath(repo_root))
    except ValueError:
        rel = p
    return rel.replace("\\", "/")


# KS-Worktree-Praefix: der Hauptordner (case-insensitiv).
# SYS-BAUSYSTEM-01 PE6 (Umbiege-Welle 1): zentraler Helfer.
_KS_WORKTREE_PREFIX_RE = wurzeln.worktree_prefix_re()


def _map_into_repo(path, repo_root):
    """Lock-Pfad (claimed_files/claimed_plan_docs) auf repo_root ankern — KONVENTIONS-fest.

    Lock-Einträge notieren Pfade inkonsistent: mal repo-relativ (``vorhaben/bau-system/1500-x/X.md``
    unter docs), mal absolut mit KS-Hauptordner-Präfix (``<Hauptordner>/...``). Für ``git log --
    <pathspec>`` in repo_root MUSS der Pfad repo-relativ sein. Ein roher absoluter
    Hauptordner-Pfad würde sonst via os.path.relpath zu ``../01_Agent/...`` → git log
    liefe ins Leere = **stiller false-negative** (Bauplan/Code nie gesehen → Gate
    greift nicht). Daher: das KS-Hauptordner-Präfix strippen und den Rest an
    repo_root neu ankern; Pfade ohne KS-Präfix (schon relativ / fremde Absolutpfade,
    z.B. Test-Fixtures) laufen unverändert über _rel_to_repo.
    """
    nd = str(path).replace("\\", "/")
    stripped = _KS_WORKTREE_PREFIX_RE.sub("", nd)
    if stripped != nd:  # war ein Hauptordner-Pfad → Rest an repo_root ankern
        return _rel_to_repo(os.path.join(repo_root, stripped), repo_root)
    return _rel_to_repo(path, repo_root)


def _doc_matches_befund(doc_rel, doc_base, befund_datei):
    """True wenn ein hygiene-Befund (Feld ``datei``) zum Ziel-Doc gehört.

    Codex-Auflage W-GV-0 #6: VOLLER repo-relativer Pfad zuerst (suffix-tolerant für
    Tiefen-Unterschiede), Basename-Match NUR als Fallback, wenn der Befund bloß einen
    Basename trägt (kein ``/``). So können gleichnamige Dateien in verschiedenen Ordnern
    nicht mehr fehl-zugeordnet werden, solange der Befund einen Pfad liefert.
    """
    if not befund_datei:
        return False
    bf = befund_datei.replace("\\", "/")
    if "/" in bf:
        # Befund trägt einen Pfad → nur Pfad-Suffix-Match (tiefen-tolerant), KEIN
        # blanker Basename-Treffer.
        return doc_rel.endswith(bf) or bf.endswith(doc_rel)
    # Befund trägt nur einen Basename → Basename-Match (bekannte Grenze: gleichnamige
    # Dateien kollidieren; betrifft nur Checks, die `datei` ohne Pfad liefern).
    return os.path.basename(bf) == doc_base


def check_sauber(doc_path, repo_root):
    """Die objektiven Doc-Regeln für EIN Doc, durch REUSE der vorhandenen Helfer.

    Importiert (NICHT nachgebaut):
      - hygiene_checks.check_stand_1line / parse_stand_date  (Stand ≤14 Tage, C12)
      - hygiene_checks.check_11 / check_19                    (Doppel /
        toter Link) — das sind **Root-Scans**: sie scannen den ganzen Baum unter
        Papier-Ordner ``vorhaben`` (``R["PLAN_ROOT"]``), wir filtern ihre Befunde auf ``doc_path`` (Wrapper, keine Logik-Kopie).
    Die Owner-Drift-Pruefung (owner_drift_check) entfiel mit #1004 (Modul geloescht).

    Hans-Übersicht / Vision-Anker werden bewusst NICHT geprüft — die sind schon am
    Claim hart (check_bauplan/check_vision_anker), nicht doppeln.

    Reine Funktion: nur Reads. Import-Fehler eines Helfers → info-Defekt (kein Hack,
    kein Crash; der Helfer-Block fällt weg, der Rest läuft).
    """
    defects = []
    doc_abs = os.path.abspath(doc_path)
    doc_base = os.path.basename(doc_abs)
    doc_rel = _rel_to_repo(doc_abs, repo_root)

    if not os.path.isfile(doc_abs):
        return [_defect("sauber", "info", doc_rel, "Doc-Datei nicht gefunden",
                        code="doc_missing")]

    # --- Reuse-Module laden (defensiv) -------------------------------------
    try:
        import hygiene_checks as H
    except Exception as exc:  # pragma: no cover - Import-Realität wird im Selftest belegt
        defects.append(_defect("sauber", "info", doc_rel,
                               f"hygiene_checks nicht importierbar: {type(exc).__name__}: {exc}"))
        H = None

    text = ""
    try:
        with open(doc_abs, encoding="utf-8") as f:
            text = f.read()
    except OSError as exc:
        return [_defect("sauber", "info", doc_rel, f"Doc nicht lesbar: {exc}",
                        code="doc_unreadable")]

    # --- (1) Stand ≤14 Tage — roh 1:1, text-basiert, gilt für JEDES Doc -----
    if H is not None:
        try:
            for befund_typ, detail in H.check_stand_1line(text, pfad=doc_rel):
                # "Format-unprüfbar" (kein Stand-Marker) ist KEIN Block — viele
                # Docs ohne Stand-Marker (z.B. reine Referenz-Listen). Nur die
                # Stand-veraltet-Befunde sind objektiv block-würdig.
                if befund_typ == "Stand-veraltet":
                    defects.append(_defect("sauber:stand", "block", doc_rel,
                                           f"{befund_typ}: {detail}"))
                else:
                    defects.append(_defect("sauber:stand", "info", doc_rel,
                                           f"{befund_typ}: {detail}"))
        except Exception as exc:  # pragma: no cover
            defects.append(_defect("sauber:stand", "info", doc_rel,
                                   f"Stand-Check-Fehler: {type(exc).__name__}: {exc}"))

    # --- (2) Root-Scan-Checks 11/19 — GENAU wie main() aufrufen, dann filtern.
    # main() baut R via _roots(main_root) und _is_excluded via make_is_excluded;
    # R["PLAN_ROOT"] scannt den Papier-Ordner `vorhaben`. Hier ankern wir an repo_root (der das
    # Doc enthält), damit das Doc im Scan-Scope liegt — sonst kann der Scan es gar
    # nicht sehen (dann legitim 0 Befunde).
    if H is not None:
        try:
            R = H._roots(repo_root)
            is_excluded = H.make_is_excluded(R["SELF_EXCLUDE_PATHS"])
            for cid in (11, 19):
                try:
                    _lines, jb = H.CHECKS[cid](R, is_excluded)
                except Exception as exc:  # pragma: no cover
                    defects.append(_defect(f"sauber:c{cid}", "info", doc_rel,
                                           f"Check {cid} Fehler: {type(exc).__name__}: {exc}"))
                    continue
                for b in jb:
                    if _doc_matches_befund(doc_rel, doc_base, b.get("datei")):
                        defects.append(_defect(
                            f"sauber:c{cid}", "block", doc_rel,
                            f"{b.get('befund_typ', '?')}: {b.get('beschreibung', '')}",
                        ))
        except Exception as exc:  # pragma: no cover
            defects.append(_defect("sauber:scan", "info", doc_rel,
                                   f"Root-Scan-Setup-Fehler: {type(exc).__name__}: {exc}"))

    return defects


# ===========================================================================
# Claim-Anker (W-GV-2 #3) — Branch-Spitze im Claim-Moment
# ===========================================================================
def compute_claim_anchor(worktree_root, branch):
    """Claim-Start-Anker: der Commit, von dem die NEUE Welle-Arbeit abzweigt.

    = Branch-Spitze, falls der Welle-Branch beim Claim schon existiert (wiederverwendeter
    Branch → alte Commits dürfen NICHT mitzählen); sonst Worktree-HEAD (= künftige
    Branch-Basis bei frischem ``git branch``). Liefert SHA-String oder None (worktree
    fehlt / kein Repo / git-Fehler → der Merge entscheidet dann fail-closed).
    """
    if not worktree_root:
        return None
    rc_b, _o_b, _e_b = _git(["rev-parse", "--verify", f"refs/heads/{branch}"], worktree_root)
    ref = f"refs/heads/{branch}" if rc_b == 0 else "HEAD"
    rc, sha, _err = _git(["rev-parse", "--verify", ref], worktree_root)
    return sha if (rc == 0 and sha) else None


# ===========================================================================
# Anker-Range-Helfer für check_nachgezogen (Range-Disziplin, keine Spiegelkopie)
# ===========================================================================
def resolve_claim_range(welle_id, branch, repo_root, claim_base_sha=None,
                        anchor_legacy=True, check="nachgezogen"):
    """Claim-Range einer Welle auflösen → ``(range_start|None, defects)``.

    Extrahiert aus check_nachgezogen (W-GV-2 #3), Verhalten UNVERÄNDERT:
      - Branch lokal nicht auflösbar → (None, [info]) — Historie-Normalfall.
      - claim_base_sha gesetzt + Vorfahr → (sha, []).
      - claim_base_sha gesetzt, KEIN Vorfahr → (None, [block anchor_invalid]).
      - claim_base_sha None + anchor_legacy=True → MB-Rückfall origin/main:
        (mb, [info anchor_legacy_fallback]) bzw. (None, [info]) wenn MB fehlt.
      - claim_base_sha None + anchor_legacy=False → (None, [block anchor_missing])
        — neues Schema ohne Anker ist fail-closed, kein MB-Rückfall.

    ``check`` beschriftet die Defekt-Dicts (jeder Aufrufer meldet unter dem
    eigenen Check-Namen); die stabilen ``code``-Signale bleiben identisch.
    range_start None → Aufrufer gibt die defects unverändert zurück.
    """
    doc_id = f"welle:{welle_id}"

    if not branch:
        return None, [_defect(check, "info", doc_id,
                              f"{welle_id}: kein Branch im Lock-Eintrag — Range nicht bildbar")]

    rc_t, _tip, _err_t = _git(["rev-parse", "--verify", branch], repo_root)
    if rc_t != 0:
        return None, [_defect(check, "info", doc_id,
                              f"{welle_id}: Branch '{branch}' lokal nicht auffindbar "
                              f"(gemerged+gelöscht?) — Range nicht auswertbar")]

    if claim_base_sha:
        rc_anc, _o_anc, _e_anc = _git(
            ["merge-base", "--is-ancestor", claim_base_sha, branch], repo_root)
        if rc_anc != 0:
            return None, [_defect(check, "block", doc_id,
                                  f"{welle_id}: Claim-Anker {claim_base_sha[:12]} ist kein Vorfahr "
                                  f"von {branch} (ungültig/History-Rewrite) — Range nicht "
                                  f"vertrauenswürdig", code="anchor_invalid")]
        return claim_base_sha, []

    if anchor_legacy:
        rc_mb, mb, err_mb = _git(["merge-base", "origin/main", branch], repo_root)
        if rc_mb != 0 or not mb:
            return None, [_defect(check, "info", doc_id,
                                  f"{welle_id}: merge-base(origin/main, {branch}) nicht auffindbar "
                                  f"({err_mb or 'leer'}) — Legacy-Lock, Range nicht bildbar")]
        return mb, [_defect(check, "info", doc_id,
                            f"{welle_id}: Legacy-Lock ohne claim_base_sha → MB-Rückfall "
                            f"(origin/main); Anker-Schärfe fehlt",
                            code="anchor_legacy_fallback")]

    return None, [_defect(check, "block", doc_id,
                          f"{welle_id}: claim_base_sha fehlt im (neuen) Lock-Schema — Anker "
                          f"nicht prüfbar, kein MB-Rückfall (fail-closed)",
                          code="anchor_missing")]


# ===========================================================================
# d) check_nachgezogen — Bauplan-Commit ab dem Claim-Anker?
# ===========================================================================
def check_nachgezogen(welle_id, branch, claimed_plan_docs, repo_root,
                      claim_base_sha=None, anchor_legacy=True,
                      require_code_files=None):
    """Hat (mind.) ein Bauplan der Welle SEIT DEM CLAIM einen Commit?

    Range-Anker (W-GV-2 #3 — schließt die lose-Range-Lücke):
      - claim_base_sha gesetzt + Vorfahr von <branch> → Range claim_base_sha..<branch>
        (nur Commits ab dem Claim; KEIN origin/main nötig). Anker = Branch-Spitze im
        Claim-Moment (compute_claim_anchor) → ein alter Bauplan-Commit auf einem
        wiederverwendeten Branch zählt NICHT mehr fälschlich als nachgezogen.
      - claim_base_sha gesetzt, KEIN Vorfahr/unauflösbar → block (ungültig/Rewrite).
      - claim_base_sha None + anchor_legacy=True (Feld fehlt = Vor-W-GV-2-Lock) →
        MB-Rückfall merge-base(origin/main,<branch>)..<branch> + sichtbarer info.
      - claim_base_sha None + anchor_legacy=False (neues Schema, Capture fehlgeschlagen)
        → block, KEIN MB-Rückfall (fail-closed; Default True hält die W-GV-0-CLI kompatibel).
      für jeden Bauplan: git log <range> --oneline --follow -- <bauplan>.
      Mind. ein Commit über alle Baupläne hinweg → sauber. Null → block.

    Rename/Squash: ``--follow`` folgt Umbenennungen (defensiv); ein Squash, der den
    Bauplan-Edit mit-squasht, zählt korrekt als Commit-in-Range. Grenze (dokumentiert,
    Bauplan Restgrenze B2): erkennt *kein Commit*, NICHT *Commit-aber-Inhalt-stale*.

    ``require_code_files`` (W-GV-3 Claim-Backstop — Default None hält W-GV-2 byte-identisch):
      - None  → Merge-Modus: „kein Bauplan-Commit in Range" reicht zum block. Am Merge ist
                „gebaut" implizit (man merged nur Gebautes).
      - Liste → Backstop-Modus: block NUR, wenn die Welle nachweislich CODE committet hat
                (mind. ein claimed_files-Pfad mit Commit in der Range). Sonst info
                ``backstop_kein_code`` — eine frisch geclaimte, noch nichts gebaute Vorgänger-
                Welle darf den nächsten Claim NICHT fälschlich blocken (Codex-Pre G2). Eine
                LEERE Liste ist ein bewusstes „keine Code-Dateien bekannt" → kein Code findbar
                → info (NICHT versehentlich Hammer-Modus; Aufrufer reicht nie None durch).
                Grenze: geprüft werden ``claimed_files``-Commits, nicht beliebiger Repo-Code.

    W-GV-3-Notiz (Live-Branch): Branch-Erkennung via ``rev-parse --verify`` verschluckt
    remote-only Refs — am Merge gegenstandslos (cmd_merge bricht bei lokal fehlendem Branch
    vorher ab); für den Backstop eine genannte Restgrenze (lokal gelöschter Vorgänger-Branch
    → info „nicht auffindbar", kein block; Remote-Fetch wäre ein Folgepunkt, keine Pflicht).

    Sonderfälle (info, nicht block — Backtest-Realität):
      - kein claimed_plan_docs                → info (Welle ohne Bauplan-Pfad)
      - kein/leerer Bauplan-Eintrag (nur PROT)→ gefiltert (nur BAUPLAN_*.md zählen
        als "Bauplan"; PROT/Fahrplan/Memo sind keine Baupläne im Sinne dieser Regel)
      - Branch existiert nicht (lokal)        → info (z.B. Historie: Branch gemerged+
                                                gelöscht — nicht auswertbar, kein Block)
      - merge-base nicht auffindbar (Legacy)  → info

    Reine Funktion: nur git-Reads, schreibt nichts.
    """
    defects = []
    doc_id = f"welle:{welle_id}"

    # Nur echte Baupläne zählen als "Bauplan" (PROT/Fahrplan/Memo sind keine).
    bauplaene = [d for d in (claimed_plan_docs or [])
                 if os.path.basename(str(d)).startswith("BAUPLAN_")
                 and str(d).lower().endswith(".md")]

    if not claimed_plan_docs:
        return [_defect("nachgezogen", "info", doc_id,
                        f"{welle_id}: kein claimed_plan_docs im Lock-Eintrag — "
                        f"Welle→Bauplan nicht auflösbar")]
    if not bauplaene:
        return [_defect("nachgezogen", "info", doc_id,
                        f"{welle_id}: claimed_plan_docs ohne BAUPLAN_*.md "
                        f"(nur PROT/Fahrplan/Memo) — keine Bauplan-Nachzieh-Pflicht")]

    # Range-Anker bestimmen (W-GV-2 #3).
    range_start, range_defects = resolve_claim_range(
        welle_id, branch, repo_root, claim_base_sha=claim_base_sha,
        anchor_legacy=anchor_legacy, check="nachgezogen")
    if range_start is None:
        return range_defects
    defects.extend(range_defects)   # legacy-MB-info reist mit (wie zuvor)

    rng = f"{range_start}..{branch}"
    touched = []
    untouched = []
    for bp in bauplaene:
        # Bauplan-Pfad auf repo_root ankern (Konventions-fest) für git log -- <pathspec>.
        bp_rel = _map_into_repo(bp, repo_root)
        rc_l, out, _err_l = _git(
            ["log", rng, "--oneline", "--follow", "--", bp_rel], repo_root)
        if rc_l != 0:
            # log-Fehler für diesen Pfad → info, nicht als untouched werten.
            defects.append(_defect("nachgezogen", "info", doc_id,
                                   f"{welle_id}: git log für {bp_rel} fehlgeschlagen"))
            continue
        if out.strip():
            touched.append(bp_rel)
        else:
            untouched.append(bp_rel)

    if touched:
        # Mind. ein Bauplan in der Range committed → sauber.
        return defects
    if untouched:
        plan_list = ', '.join(os.path.basename(u) for u in untouched)
        if require_code_files is None:
            # W-GV-2 Merge-Modus: „kein Bauplan-Commit" reicht (gebaut ist implizit).
            defects.append(_defect(
                "nachgezogen", "block", doc_id,
                f"{welle_id}: Bauplan(e) {plan_list} haben in {rng} KEINEN Commit — "
                f"Code gebaut, Bauplan nie nachgezogen", code="nicht_nachgezogen"))
        else:
            # W-GV-3 Backstop-Modus: block NUR, wenn nachweislich Code committet wurde.
            # Geprüft werden claimed_files-Commits in derselben Range (Auflage ③: NICHT
            # beliebiger Repo-Code). Leere Liste → keine findbaren Code-Pfade → kein block.
            code_committed = False
            for cf in require_code_files:
                cf_rel = _map_into_repo(cf, repo_root)
                rc_c, out_c, _err_c = _git(
                    ["log", rng, "--oneline", "--", cf_rel], repo_root)
                if rc_c == 0 and out_c.strip():
                    code_committed = True
                    break
            if code_committed:
                defects.append(_defect(
                    "nachgezogen", "block", doc_id,
                    f"{welle_id}: Code (claimed_files) in {rng} committet, aber Bauplan(e) "
                    f"{plan_list} KEINEN Commit — gebaut, Bauplan nie nachgezogen (Backstop)",
                    code="nicht_nachgezogen"))
            else:
                defects.append(_defect(
                    "nachgezogen", "info", doc_id,
                    f"{welle_id}: Bauplan(e) {plan_list} ohne Commit in {rng}, aber auch KEIN "
                    f"claimed_files-Commit — Welle (noch) nicht gebaut, kein Backstop",
                    code="backstop_kein_code"))
    return defects


# ===========================================================================
# e) write_skelett — Konzept-/Bauplan-Vorlage anlegen (SYS-SKILL-SKRIPT-01 W4b)
# ===========================================================================
#
# Löst den Skelett-Schritt des aufgelösten `ks-plan-start`-Skills ab. Kein
# read-only Helfer — dies ist eine bewusst schreibende, fail-closed Operation:
# existiert die Zieldatei bereits oder fehlt der Parent-Ordner, schreibt die
# Funktion nichts und meldet einen Fehler.
#
# Karten-Regel (regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_ziel_karte_beispiele_abnahme_2026-11-15_ticket-1978.md): Default-Form der
# Visuellen Karte = gerendertes SVG neben dem Doc; ASCII ist nur der erlaubte
# Schnell-Fallback (Viewer ohne SVG / Wegwerf-Skizze). Für ein neues, dauerhaftes
# Konzept/Bauplan ist SVG die Norm — das Skelett trägt daher einen bewussten
# Platzhalter-Kommentar an der Karten-Stelle und keinen ASCII-Vorschlag.
#
# Kopier-Quelle für Menschen: `regeln/vorlage_bauplan_header.md`. Das Bauplan-
# Gerüst liest sie wieder (Reha SYS-SCHLANK-01 E2b: Hans-Übersicht zurück).

# Karten-Platzhalter (kein ASCII-Fallback im Skelett — Regel siehe oben).
_KARTE_PLATZHALTER = (
    "<!-- Visuelle Karte: SVG-Datei neben diesem Doc anlegen und via "
    "![](name.svg) einbinden. ASCII nur als Schnell-Fallback (Viewer ohne "
    "SVG / Wegwerf-Skizze), begründet. Regel: regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_ziel_karte_beispiele_abnahme_2026-11-15_ticket-1978.md "
    "§Vision-Anker. -->"
)

# ===========================================================================
# SINGLE-SOURCE — kanonische Doc-Form je Typ (SYS-DOCWACHT-01 W1/W2/W3)
# ===========================================================================
# DIE eine Quelle, aus der drei Stellen lesen:
#   * W1 — `_rendere_skelett` hängt je Form-Punkt einen Regel-Zeiger als
#     HTML-Kommentar in die erzeugte Vorlage (unsichtbar im Render, sichtbar
#     beim Schreiben).
#   * W2 — die Orientierung legt die typ-richtige Punkte-Liste beim Einstieg vor.
#   * W3 — der Claim prüft die PRÄSENZ der Pflicht-Marker (typ-
#     abhängig, nur Form/Existenz, nie Inhalt).
# Punkte-Menge abgeglichen mit
#   REFERENZ_Doc-Vorlagen.md im Papier-Ordner vorhaben/referenz (Konzept §2 · Bauplan §3)
#   regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md (Schicht-Eigentum · Doc-Reihenfolge ·
#                                       Zell-Disziplin · Vision-Anker).
# Bauplan = 10 Punkte, Konzept = 7 Punkte (seit SYS-ZIELFADEN-01 W1: Ziel-Karte
# in beiden, Zuordnung Kernziel → Welle nur im Bauplan). Ein Konzept trägt AUSDRÜCKLICH KEINE
# Hans-Übersicht / Wellen-Tabelle / Legende — die gehören dem Bauplan.
# Jeder Eintrag: (kuerzel, klartext, regel_zeiger).
DOC_FORM_PUNKTE = {
    "bauplan": (
        ("rueck_link",
         "Link nach oben `> ⬆ Übersicht` ganz oben: Wellen-Plan → Hauptplan, Hauptplan/Einzelplan → Ticket (alte Pläne: RENOVATION_PLAN bleibt gültig)",
         "regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md §Doc-Reihenfolge"),
        ("stand_zeile",
         "Eine Kopfzeile: Entstehungsdatum, Code-Stand, Bearbeiter, Ticket, Verweise, Geltung/Zustand; 250 sichtbare Zeichen als Hinweis",
         "REFERENZ_Doc-Vorlagen.md §3"),
        ("hans_uebersicht",
         "Hans-Übersicht: Hauptplan nur Wellen, auch Park/kann; Wellen-Bauplan mit Etappen; "
         "keine Entscheid-Zeilen in der Tabelle. Bei Dir: offene Entscheidungen kurz nummeriert, "
         "ohne feste Zeilenzahl; im Hauptplan bei eigenem Wellen-Bauplan nur Anzahl+Link. "
         "Entschiedenes nach unten oder in die Akte; Als Nächstes/Zuletzt geändert höchstens drei kurze Zeilen",
         "regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md §Schicht 1"),
        ("ziel_karte",
         "Ziel-Karte (`## Ziel-Karte`) direkt nach der Hans-Übersicht — wörtliche Kopie "
          "aus dem Konzept im Hauptplan, Kernziele im Wortlaut, kein Zeiger; "
          "im Wellen-Bauplan mit gültigem Hauptplan: Verweis + Kernziel-IDs + Versuchsobjekt",
         "regel_ziel_karte_beispiele_abnahme_2026-11-15_ticket-1978.md §Ziel-Karte"),
        ("zuordnung_kernziel",
         "Zuordnung Kernziel → Welle (`## Zuordnung Kernziel → Welle`) direkt nach der "
          "Ziel-Karte, vor dem Vision-Anker — nur im Hauptplan; entfällt bei gültiger Wellen-Verweisform",
         "regel_ziel_karte_beispiele_abnahme_2026-11-15_ticket-1978.md §Ziel-Karte"),
        ("reihenfolge",
         "Reihenfolge Status → Tabelle → Vision (Tabelle VOR Vision-Anker)",
         "regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md §Doc-Reihenfolge"),
        ("vision_anker",
          "Vision-Anker (`## Vision-Anker`) NACH der Tabelle: Schritte/Karte im Hauptplan; "
          "im Wellen-Bauplan mit gültigem Hauptplan Verweis + 1-3 Änderungssätze",
         "regel_ziel_karte_beispiele_abnahme_2026-11-15_ticket-1978.md §Vision-Anker"),
        ("wellen_tabelle",
         "Eine Tabelle: Hauptplan je Welle eine Zeile, Wellen-Bauplan je Etappe eine Zeile; "
         "keine Entscheid-Zeilen; 6-Marker-Legende (✅ 🔜 📋 ⏸ 🔶 ⭕)",
         "regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md §Schicht 1"),
        ("zell_disziplin",
         "Zell-Disziplin: Label/Marker je Zelle, kein Absatz / keine Historie / kein Datum",
         "regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md §Tabellen-Zell-Disziplin"),
        ("schicht_eigentum",
         "Schicht-Eigentum: Schicht 1 + Ebene A clean für Hans · Ebene B = alle Tech-Details",
         "regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md §Schicht-Eigentum"),
    ),
    "konzept": (
        ("rueck_link",
         "Link nach oben `> ⬆ Übersicht` ganz oben: Wellen-Plan → Hauptplan, Hauptplan/Einzelplan → Ticket (alte Pläne: RENOVATION_PLAN bleibt gültig)",
         "regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md §Doc-Reihenfolge"),
        ("stand_zeile",
         "Stand-Zeile — EINE schmale Zeile, nur Info, kein Fließtext-Block",
         "REFERENZ_Doc-Vorlagen.md §2"),
        ("ziel_karte",
         "Ziel-Karte (`## Ziel-Karte`): wer tut danach was anders · Messgröße · "
         "Ausgangswert · Prüftermin · Versuchsobjekt · Kernziele",
         "regel_ziel_karte_beispiele_abnahme_2026-11-15_ticket-1978.md §Ziel-Karte"),
        ("vision_anker",
         "Vision-Anker (`## Vision-Anker`): In einem Satz + In Schritten + visuelle Karte",
         "regel_ziel_karte_beispiele_abnahme_2026-11-15_ticket-1978.md §Vision-Anker"),
        ("problem",
         "Problem — welche Lücke / welcher Defekt gelöst wird",
         "REFERENZ_Doc-Vorlagen.md §2"),
        ("pattern",
         "Pattern / mentales Modell — Akteure/Bausteine GROB (keine Pfade/Zeilen)",
         "REFERENZ_Doc-Vorlagen.md §2"),
        ("offene_fragen",
         "Offene Fragen (wandern ins MEMO, bis geklärt)",
         "REFERENZ_Doc-Vorlagen.md §2"),
    ),
}
# Konzept trägt bewusst KEINE Hans-Übersicht / Wellen-Tabelle / Legende.

# Pflicht-Marker, deren PRÄSENZ das W3-Tor hart prüft (Form/Existenz, NIE Inhalt).
# Die Regexe spiegeln papier_check.HANS_UEBERSICHT_RE / VISION_ANKER_RE, damit
# Tor (W3) und Melder (check_d) dasselbe akzeptieren. Bauplan: Hans-Übersicht
# UND Vision-Anker (analog Brief-Preflight-Tore 5d/5g). Konzept: NUR Vision-Anker —
# eine Hans-Übersicht wäre im Konzept falsch, ihr Fehlen darf hier NIE feuern.
# Reha SYS-SCHLANK-01 E2b (Hans 2026-11-07 „1 A“, Weg A strikt): die Hans-
# Übersicht ist an jedem Bauplan Pflicht; die Plan-Form-Weiche entfällt (Weg R).
DOC_FORM_PFLICHT_MARKER = {
    "bauplan": (
        ("Hans-Übersicht", r"^##\s+(?:Schicht\s*1\s*[—–\-]\s*)?Hans-Übersicht"),
        ("Vision-Anker", r"^##\s+Vision-Anker"),
    ),
    "konzept": (
        ("Vision-Anker", r"^##\s+Vision-Anker"),
    ),
}


def _text_ohne_code_fences(text):
    """Fenced ```-Blöcke entfernen — ein Marker nur in einem Beispiel-Fence zählt
    nicht (analog papier_check in_code_block: Tor-Bypass-Schutz)."""
    return re.sub(r"```.*?```", "", text or "", flags=re.DOTALL)


def doc_form_pflicht_defekte(doc_typ, text):
    """Fehlende PFLICHT-Marker für `doc_typ` (nur Form/Existenz, nie Inhalt).

    Rückgabe: Liste der Klartext-Namen fehlender Marker (leer = Form ok).
    Unbekannter/None Typ → [] (das W3-Tor prüft nur klassifizierte Baupläne/
    Konzepte). Typ-abhängig: Konzept verlangt KEINE Hans-Übersicht — ihr Fehlen
    feuert nie.

    Die Ziel-Faden-Marker (SYS-ZIELFADEN-01 W1) stehen bewusst NICHT hier: sie
    gelten nur für Docs, die es auf `main` noch nicht gibt (Hans-Entscheid H1) —
    siehe `zielfaden_tor_defekte`.
    """
    marker = DOC_FORM_PFLICHT_MARKER.get(doc_typ)
    if not marker:
        return []
    sauber = _text_ohne_code_fences(text)
    return [name for name, muster in marker
            if not re.search(muster, sauber, re.MULTILINE)]


# ===========================================================================
# Kopf-Feld `**Ticket:** #<n>` (Pflicht neuer Papiere; Leser Check D und F6)
# ===========================================================================
# Reha SYS-SCHLANK-01 E2b (Hans 2026-11-07, „1 A“, Weg A strikt): die Plan-Form-
# Weiche (Design-Dokument/Wellen-Datei, `neue_form_art`, R1n) entfällt; die alte
# Form mit Hans-Übersicht, Stand-Kopf und Legende ist wieder die einzige Form.
# Weg R — nichts bleibt als tote Weiche zurück (Umbau-Regel, kein Pflaster).
# ===========================================================================
_TICKET_FELD_RE = re.compile(r"\*\*Ticket:\*\*\s*((?:#\d+(?:\s*,\s*)?)+)")


def _kopf_sauber(text):
    """(sauber, kopf): Text ohne Code-Zäune und HTML-Kommentare, und sein Teil vor der
    ersten `## `-Überschrift."""
    sauber = _HTML_KOMMENTAR_RE.sub("", _text_ohne_code_fences(text))
    if sauber.startswith("## "):
        return sauber, ""
    return sauber, sauber.split("\n## ", 1)[0]


def ticket_nummern(text):
    """Nummern aus den Kopf-Feldern `**Ticket:** #<n>[, #<m>…]` vor der ersten `## `
    (jede Kopf-Zeile, auch `>`-Navigationszeilen). Leere Liste = kein Feld."""
    _sauber, kopf = _kopf_sauber(text)
    out = []
    for m in _TICKET_FELD_RE.finditer(kopf):
        for n in re.findall(r"#(\d+)", m.group(1)):
            if int(n) not in out:
                out.append(int(n))
    return out


def planform_tor_defekte(text, pfad):
    """Pflicht neuer Baupläne MIT Altbestand-Ausnahme (Reha SYS-SCHLANK-01 E2b,
    Weg R): ein neues Papier (nicht auf `main`, `ist_altbestand`) ohne das
    Kopf-Feld `**Ticket:** #<n>` ist ein Mangel; die Ziel-Karte prüft
    `zielfaden_tor_defekte`, die Hans-Übersicht Check D (`papier_check`) und
    die Docwacht (R1). Die Plan-Form-Weiche ist entfallen (Weg R); der
    Parameter `alte_form_melden` mit ihr. git wird nur gefragt, wenn etwas
    fehlt. Ist die Altbestand-Frage nicht beantwortbar, gilt das Papier als
    NEU (fail-closed) und `warnung` ist gesetzt."""
    defekte = []
    if not ticket_nummern(text):
        defekte.append("neues Papier ohne Kopf-Feld `**Ticket:** #<n>` "
                       "(vor der ersten `## `)")
    if not defekte:
        return [], None
    alt, grund = ist_altbestand(pfad)
    if alt:
        return [], None
    warnung = None
    if alt is None:
        warnung = (f"Altbestand-Prüfung (git cat-file) nicht ausführbar "
                   f"für {pfad}: {grund} — Papier gilt als NEU, Pflicht "
                   f"greift (fail-closed)")
    return defekte, warnung


# ===========================================================================
# SYS-ZIELFADEN-01 W1 — Ziel-Karte + Zuordnung Kernziel → Welle (Präsenz-Tor)
# ===========================================================================
# Bauplan BAUPLAN_SYS-ZIELFADEN-01 W1 Ebene A/B, Hans-Entscheide H1 (nur neue
# Docs), H3 (Stufe klein: Block bleibt Pflicht, Inhalt darf „entfällt, Stufe
# klein" sein), H12 (Pflichtzeile „Versuchsobjekt: <Initiative-ID> | keins").
# Geprüft wird NUR Präsenz, nie Inhalt — bis auf die Form des Versuchsobjekt-
# Werts (Initiative-ID oder `keins`), die der Plan ausdrücklich verlangt.
# EINE Quelle für alle Konsumenten: das Claim-Tor (W3), das Brief-Preflight 5d/5g
# und papier_check.check_d (Melder).
# W-ABBAU-6: der Abschnitt „Zuordnung Kernziel → Welle“ ist keine Pflicht mehr (das
# Kernziel ist ein Feld am Welle-Ticket, Plan-Form in regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md).
ZIELFADEN_PFLICHT_MARKER = {
    "bauplan": (
        ("Ziel-Karte", r"^##\s+Ziel-Karte"),
    ),
    "konzept": (
        ("Ziel-Karte", r"^##\s+Ziel-Karte"),
    ),
}
# Name der fehlenden Versuchsobjekt-Zeile (H12-A) in der Defekt-Liste.
ZIELFADEN_VERSUCHSOBJEKT_NAME = "Ziel-Karte-Zeile `Versuchsobjekt: <Initiative-ID> | keins`"
# Zeile in der Ziel-Karten-Tabelle; Wert = Initiative-ID (`SYS-…`/`I-…`) oder `keins`.
_VERSUCHSOBJEKT_WERT_MUSTER = r"(?:SYS-[A-Za-z0-9][A-Za-z0-9-]*|I-[A-Za-z0-9][A-Za-z0-9_-]*|keins)"
_VERSUCHSOBJEKT_RE = re.compile(
    r"^\|\s*\*\*Versuchsobjekt\*\*\s*\|\s*"
    + _VERSUCHSOBJEKT_WERT_MUSTER + r"\s*\|",
    re.MULTILINE)
# Stufe klein (H3-A): eine Zeile „entfällt, Stufe klein …" im Ziel-Karten-Block
# ersetzt Felder, Versuchsobjekt-Zeile und die Zuordnungs-Tabelle.
_STUFE_KLEIN_RE = re.compile(r"entfällt\W+Stufe\s+klein", re.IGNORECASE)
_HTML_KOMMENTAR_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_HAUPTPLAN_KOPF_LINK_RE = re.compile(r"\*\*Hauptplan:\*\*\s*\[[^\]]+\]\(([^)]+)\)")
_ZIEL_KARTE_KOPF_RE = re.compile(r"^##\s+Ziel-Karte[^\n]*$", re.MULTILINE)
_NAECHSTE_SEKTION_RE = re.compile(r"^##\s", re.MULTILINE)


def _ziel_karte_block(sauber):
    """Text des ersten `## Ziel-Karte…`-Abschnitts bis zur nächsten `## `-Sektion
    (ohne Code-Fences). None, wenn es keinen gibt."""
    m = _ZIEL_KARTE_KOPF_RE.search(sauber)
    if not m:
        return None
    rest = sauber[m.end():]
    n = _NAECHSTE_SEKTION_RE.search(rest)
    return rest[: n.start()] if n else rest


# ===========================================================================
# SYS-ZIELFADEN-01 W3-1 — Abgenommene Beispiele: Block lesen + Prüfziffern
# ===========================================================================
# Vertrag (Ebene B B1) und Regel-Form (regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md,
# „Abgenommene Beispiele"). W3-1 baut NUR die Lese-Funktion: kein Schreiben,
# kein Unterbefehl, kein Aufrufer. Punkt 19 (W3-2) und der Abschluss-Vergleich
# (W3-3) rufen sie auf; der Name `beispiel_bloecke` bindet diese Aufrufer.
#
# Prüfziffer-Verfahren wie `plan_fingerprint` (früheres Modul): SHA-256 über den
# Text, Zeilenenden normalisiert; hier zusätzlich Leerraum am Zeilenende
# entfernt; die ersten 12 Zeichen. Das frühere Modul wird NICHT importiert.
_BEISPIEL_ZEILENENDE_RE = re.compile(r"\r\n|\r")
# Block-Anfang: Überschrift `### Beispiele zur Abnahme` ODER das Fett-Feld
# `**Beispiele zur Abnahme:**` am Zeilenanfang. Ein Klammer-Zusatz im Feld-Namen
# (Hauptplan-Karte W5b) wird bewusst NICHT erkannt — der Vertrag nennt nur das
# Feld ohne Zusatz; diese Erweiterung wäre eine Entscheidung des Routers.
_BEISPIEL_UEBERSCHRIFT_RE = re.compile(r"###\s+Beispiele zur Abnahme\s*$")
_BEISPIEL_FELD_RE = re.compile(r"\*\*Beispiele zur Abnahme:\*\*")
_BEISPIEL_UEBERSCHRIFT_ANFANG_RE = re.compile(r"#{1,6}\s")
_BEISPIEL_TRENNLINIE_RE = re.compile(r"---\s*$")
_BEISPIEL_FETTFELD_RE = re.compile(r"\*\*")
# Markdown-Listen-/Zitat-Praefix vor dem Fett-Markup (`-`, `*`, `+`, `>`; auch
# mehrfach und mit Leerraum). Ein `*` gilt nur als Listenzeichen, wenn darauf
# Leerraum folgt — sonst waere das erste `*` eines `**Fett**`-Markups gemeint.
_BEISPIEL_LISTPRAEFIX_RE = re.compile(r"^(?:[ \t]*(?:[-+>]|\*(?=[ \t]))[ \t]*)*")
_BEISPIEL_BESCHRIFTUNG_RE = re.compile(r"^\s*\*\*(?P<name>[^*\n]+)\*\*")
_BEISPIEL_NUMMER_RE = re.compile(r"[ \t]*\d+\.[ \t]")
_BEISPIEL_TEST_ZEILE_RE = re.compile(
    r"^\*\*Test:\*\*\s*(?P<pfad>.+?)\s*·\s*Prüfziffer\s+(?P<ziffer>\S+)\s*$")
_BEISPIEL_ABNAHME_ZEILE_RE = re.compile(
    r"^\*\*Abnahme:\*\*\s*Hans\s+(?P<datum>\d{4}-\d{2}-\d{2})\s*·\s*"
    r"(?P<wortlaut>.*?)\s*·\s*Prüfziffer\s+(?P<ziffer>\S+)\s*$")
# Sitzungs-Form (W-HT-6): bei Halte-Tafel `beispiele` semi/aus nimmt die Sitzung ab;
# bei semi trägt die Zeile am Ende ` · vorläufig` (bis Hans abhakt). Prüfziffer wie bei Hans.
_BEISPIEL_ABNAHME_SITZUNG_RE = re.compile(
    r"^\*\*Abnahme:\*\*\s*Sitzung\s+(?P<datum>\d{4}-\d{2}-\d{2})\s*·\s*"
    r"Halte-Tafel\s+beispiele=(?P<stellung>semi|aus)\s*·\s*Zeile\s+(?P<zeile>\d+)\s*·\s*"
    r"Prüfziffer\s+(?P<ziffer>[^\s·]+)(?P<vorl>\s*·\s*vorläufig)?\s*$")
# `vorläufig` nur bei semi (aus trägt es nie); die Prüfung steht in `_beispiel_abnahme_zeile`.
# Sichtbarer Namens-Marker (kein stiller Ersatzwert): er steht nur in der Basis
# der Abnahme-Ziffer, wenn eine Test-Datei fehlt; die Abweichung selbst ist am
# Test-Zeilen-Eintrag benannt.
_BEISPIEL_FEHLT_MARKER = "<Test-Datei fehlt>"
_BEISPIEL_FORMFEHLER_MARKER = "<Test-Zeile Formfehler>"
_BEISPIEL_FORM_TEST = "**Test:** <pfad> · Prüfziffer <12 Zeichen>"
_BEISPIEL_FORM_ABNAHME = (
    "**Abnahme:** Hans <JJJJ-MM-TT> · <Wortlaut> · Prüfziffer <12 Zeichen> "
    "(oder Sitzungs-Form: **Abnahme:** Sitzung <JJJJ-MM-TT> · Halte-Tafel "
    "beispiele=<semi|aus> · Zeile <Nr> · Prüfziffer <12 Zeichen>[ · vorläufig])")


def _beispiel_zeilen_art(zeile):
    """Fett-Beschriftung ohne Leerraum/Doppelpunkte, unabhängig von Großschreibung.
    Erkennung des Versuchs, nicht der gültigen Soll-Form (E-d). Ein Markdown-
    Listen-/Zitat-Präfix vor dem Fett-Markup zählt als solcher Versuch, ist aber
    nicht die Soll-Form (führt also zum Formfehler)."""
    m = _BEISPIEL_LISTPRAEFIX_RE.match(zeile)
    rest = zeile[m.end():]
    m = _BEISPIEL_BESCHRIFTUNG_RE.match(rest)
    if m is None:
        return None
    name = re.sub(r"[\s:]", "", m.group("name")).casefold()
    return name if name in ("test", "abnahme") else None


def _beispiel_ziffer(text):
    """SHA-256 (erste 12 Zeichen) über Text — Zeilenenden normalisiert, Leerraum
    am Zeilenende entfernt. Rechenverfahren wie `plan_fingerprint`."""
    text = _BEISPIEL_ZEILENENDE_RE.sub("\n", text)
    text = "\n".join(z.rstrip() for z in text.split("\n"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


# Projekt-Form `<Projekt>:<relativer Pfad>` (SYS-FREMD-REPARATUR-01 W1, Abschnitt A).
# Keine stillen Limits · Wert: Projektname mindestens 2 Zeichen — Abgrenzung zu
#   `G:tests/x`, gemessen nicht absolut (ein Pfad mit Laufwerk UND Schrägstrich
#   ist `os.path.isabs`-wahr, die Projekt-Form ohne Schrägstrich nicht).
# Quelle: BAUPLAN_SYS-FREMD-REPARATUR-01_W1 Abschnitt A (Bestand: nur drei
#   getragene Doppelpunkt-Pfade, alle absolute Windows-Laufwerks-Pfade).
# Konsequenz: Ein Projekt mit einem Buchstaben kann die Form nicht nutzen (kein
#   solches Repo bekannt); `(?![/\\])` blockt den absoluten Rest hinter dem
#   Doppelpunkt.
_BEISPIEL_PROJEKT_FORM_RE = re.compile(
    r"^(?P<projekt>[A-Za-z0-9][A-Za-z0-9._-]+):(?P<pfad>(?![/\\]).+)$")


def beispiel_test_ort(pfad, basis_ordner):
    """Die EINE Auflösung der Projekt-Form `<Projekt>:<relativer Pfad>`
    (SYS-FREMD-REPARATUR-01 W1, Abschnitt A d).

    Prüfreihenfolge bleibt: absolut zuerst (unverändert, Rückgabe = Eingang),
    dann die Projekt-Form (aufgelöst), sonst relativ (unverändert).

    Auflösung der Projekt-Form (`<Erwartung>`, ohne Git-Aufruf für die Nummer,
    Lazy-Import nur hier):
      1. Nummer = Name des laufenden Steuer-Ordners (`basis_ordner`,
         `.worktrees/<nr>`, nur Ziffern).
      2. Hat das Werkstück die Datei, gilt sie streng. Werkstück ist
         `<Ablage>/<Projekt>/<nr>`, beim Projekt `ks-bau` der Ticket-Ordner
         selbst (`basis_ordner`). Orts-Fehler (z.B. Papier an beiden Orten)
         werden zu ValueError.
      3. Liegt sie stattdessen in der Zweig-Basis des Werkstücks
         (`git merge-base HEAD origin/main`, `git cat-file -e <basis>:<pfad>`)
         oder zeigt der Zweig eine Löschung (`git log --diff-filter=D
         <basis>..HEAD -- <pfad>`), ist sie im Ticket gelöscht — ValueError
         (rot), KEIN Griff auf die Grundkopie. Ist der Stand nicht lesbar,
         ebenfalls ValueError.
      4. Sonst `<Ablage>/<Projekt>/_haupt/<pfad>` (auch für ein Werkstück
         eines fremden Tickets, das die Datei nie hatte, und ohne Werkstück);
         hinkt der Hauptordner hinter `origin/main` (HEAD != origin/main,
         lesbar), ist die Abweichung laut mit dem Befehl
         `git -C <_haupt> merge --ff-only origin/main` — kein automatisches
         Nachziehen (die Leser dieser Stelle versprechen reines Lesen).

    Nicht lesbar ist nie grün: die Grundkopie wird nur als Ort benannt; ob sie
    die Datei und den eingetragenen Stand trägt, urteilen die Aufrufer
    (`_beispiel_test_datei_ziffer`, `_beispiele_test_ort` in
    `beispiel_vergleich.py`). Kein Nachziehen der Grundkopie — reines Lesen
    (`brief_preflight.py`, `holdout_probe.py` versprechen das).

    Rückgabe: Ort der Datei (Projekt-Form: absolut aufgelöst). Abweichung:
    ValueError mit `datei:grund` im Klartext — benannt, kein Ersatzwert.
    """
    m = None if os.path.isabs(pfad) else _BEISPIEL_PROJEKT_FORM_RE.match(pfad)
    if m is None:
        return pfad
    projekt, rest = m.group("projekt"), m.group("pfad")
    segs = [s for s in re.split(r"[\\/]+", rest) if s]
    if not rest or (rest[0] in "/\\" or re.match(r"^[A-Za-z]:[/\\]", rest)
                    or ".." in segs):
        raise ValueError(
            "Test-Datei %r: Pfadteil %r trägt ein '..'-Segment oder ist ein "
            "absoluter Rest — abgelehnt statt geraten" % (pfad, rest))
    nr = os.path.basename(os.path.normpath(str(basis_ordner)))
    if not nr.isdigit():
        raise ValueError(
            "Test-Datei %r: Nummer des Steuer-Ordners nicht erkennbar "
            "(Basis %r) — rot, kein Griff auf die Grundkopie" % (pfad, str(basis_ordner)))
    import ticket_sitzung as ts          # lazy: nur bei dieser Form, kein Kreis-Import beim Laden
    rel = rest.replace("\\", "/")
    try:
        stueck = (str(basis_ordner) if ts._ist_reserviert(projekt, ts.WERKZEUG_PROJEKT)
                  and ts._ist_ks_bau_ordner(basis_ordner)
                  else str(ts._werkstueck_pfad(projekt, nr)))
    except ts.wurzeln.WurzelFehler as exc:
        raise ValueError("Test-Datei %s: %s" % (pfad, exc)) from exc
    ort = os.path.join(stueck, *rel.split("/"))
    if os.path.exists(ort):
        return ort
    if os.path.isdir(stueck):
        rc_b, basis, err_b = _git(["merge-base", "HEAD", "origin/main"], stueck)
        if rc_b != 0 or not basis:
            raise ValueError(
                "Test-Datei %s: Stand des Werkstücks %s nicht lesbar (git "
                "merge-base HEAD origin/main: %s) — rot, kein Griff auf die "
                "Grundkopie" % (pfad, stueck, err_b or "leer"))
        # EINE Regel: fehlt die Datei im Werkstück und kennt Git sie dort
        # (HEAD, Index, Basis oder Löschung im Zweig), ist sie im Ticket
        # gelöscht → rot. Nur wenn Git sie nie kannte, gilt `_haupt`.
        quellen = ("HEAD:%s" % rel, ":%s" % rel, "%s:%s" % (basis, rel))
        bekannt = any(_git(["cat-file", "-e", q], stueck)[0] == 0
                      for q in quellen)
        rc_l, loesch, err_l = _git(
            ["log", "--diff-filter=D", "%s..HEAD" % basis, "--", rel], stueck)
        if rc_l != 0:
            raise ValueError(
                "Test-Datei %s: Verlauf des Werkstücks %s nicht lesbar (git "
                "log --diff-filter=D: %s) — rot, kein Griff auf die "
                "Grundkopie" % (pfad, stueck, err_l or "Exit %d" % rc_l))
        if bekannt or loesch.strip():
            raise ValueError(
                "Test-Datei %s ist im Ticket #%s gelöscht (Werkstück %s, "
                "Zweig-Basis %s: Git kennt die Datei im Werkstück oder sie "
                "ist im Zweig gelöscht) — rot, kein Griff auf die Grundkopie %s"
                % (pfad, nr, stueck, basis[:12], ts.GRUNDKOPIE))
    try:
        haupt_wurzel = str(ts.grundkopie_von(projekt))
    except ts.wurzeln.WurzelFehler as exc:
        raise ValueError("Test-Datei %s: %s" % (pfad, exc)) from exc
    haupt = os.path.join(haupt_wurzel, *rel.split("/"))
    # SYS-FREMD-REPARATUR-01 W1 (Abschnitt A b, Zeile 3): ein Hauptordner, der
    # hinter origin/main hinkt, ist LAUT mit dem Nachzieh-Befehl — die Welle
    # zieht ihn nicht nach (die Leser dieser Stelle brief_preflight und
    # holdout_probe versprechen reines Lesen). Nicht lesbares Rev-parse
    # (kein Origin-Ref, kein Repo): die Frische ist nicht entscheidbar und
    # damit eine benannte Abweichung (rot) — ein nicht lesbarer Stand ist nie grün.
    rc_h, stand, err_h = _git(["rev-parse", "HEAD", "origin/main"], haupt_wurzel)
    schas = [p for p in stand.split() if p] if rc_h == 0 else []
    if rc_h != 0 or len(schas) != 2:
        raise ValueError(
            "Test-Datei %s: Frische des Hauptordners %s nicht prüfbar (git "
            "rev-parse HEAD origin/main: %s) — rot, kein Griff auf die "
            "Grundkopie" % (pfad, haupt_wurzel, err_h or "Antwort unvollständig"))
    if schas[0] != schas[1]:
        raise ValueError(
            "Test-Datei %s: der Hauptordner %s hinkt hinter origin/main "
            "(HEAD %s, origin/main %s) — kein automatisches Nachziehen "
            "(die Leser dieser Stelle lesen nur); "
            "`git -C %s merge --ff-only origin/main` löst es, danach grün."
            % (pfad, haupt_wurzel, schas[0][:12], schas[1][:12], haupt_wurzel))
    # Nachbesserung Runde 1 (pi-NO-GO): HEAD == origin/main beweist nur die
    # Gleichheit der LOKALEN Refs. Ist auf dem Server inzwischen etwas gemergt,
    # `_haupt` aber noch nicht gefetcht, sind beide lokal gleich und zugleich
    # veraltet — die alte Datei wäre fälschlich grün. Deshalb wird der lokale
    # origin/main zusätzlich gegen den echten Server-Stand gehalten. Reines
    # Lesen: `git ls-remote` schreibt nichts (kein Fetch, kein Nachziehen).
    # Keine stillen Limits · Wert: 30 s Zeitgrenze (`_git`-Vorgabe) · Quelle:
    #   `frische_check`/`_git` in dieser Datei · Konsequenz: ein nicht
    #   antwortender Server ist nach 30 s rot, nie grün (fail-closed).
    rc_r, ferne, err_r = _git(
        ["ls-remote", "origin", "refs/heads/main"], haupt_wurzel)
    ferne_schas = [z.split("\t")[0] for z in ferne.splitlines() if z.strip()]
    if rc_r != 0 or len(ferne_schas) != 1:
        raise ValueError(
            "Test-Datei %s: Server-Stand von origin/main im Hauptordner %s "
            "nicht prüfbar (git ls-remote: %s) — rot, kein Griff auf die "
            "Grundkopie" % (pfad, haupt_wurzel, err_r or "Antwort unvollständig"))
    if ferne_schas[0] != schas[1]:
        raise ValueError(
            "Test-Datei %s: die lokale Grundkopie %s ist gegenüber dem Server "
            "veraltet (origin/main lokal %s, Server %s) — erst "
            "`git -C %s fetch origin main`; rot, kein Griff auf die Grundkopie"
            % (pfad, haupt_wurzel, schas[1][:12], ferne_schas[0][:12],
               haupt_wurzel))
    return haupt


def _beispiel_test_datei_ziffer(pfad, basis_ordner):
    """(ziffer, abweichung): Ziffer des Datei-Inhalts oder (None, Klartext).
    Fehlende/nicht lesbare/nicht-UTF-8-Datei → Abweichung benannt, kein
    Ersatzwert. Projekt-Form `<Projekt>:<relativer Pfad>` löst
    `beispiel_test_ort` auf; deren benannte Abweichung ist ebenfalls rot."""
    try:
        ort = beispiel_test_ort(pfad, basis_ordner)
    except ValueError as exc:
        return None, str(exc)
    # Bestands-Formen unverändert: relativ laeuft gegen `basis_ordner`.
    voll = ort if os.path.isabs(ort) else os.path.join(basis_ordner, ort)
    try:
        with open(voll, "rb") as fh:
            roh = fh.read()
    except OSError as exc:
        return None, "Test-Datei nicht lesbar: %s (%s)" % (pfad, exc)
    try:
        inhalt = roh.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        return None, "Test-Datei nicht UTF-8 (strict): %s (%s)" % (pfad, exc)
    return _beispiel_ziffer(inhalt), None


def _beispiel_test_zeile(zeile, basis_ordner):
    """Eintrag einer `**Test:**`-Zeile. Form kaputt → Abweichung benannt (E-d)."""
    m = _BEISPIEL_TEST_ZEILE_RE.match(zeile)
    if m is None:
        return {"zeile": zeile.rstrip(), "pfad": None, "eingetragen": None,
                "gerechnet": None,
                "abweichung": "Test-Zeile nicht lesbar (Form: %s)"
                              % _BEISPIEL_FORM_TEST}
    pfad = m.group("pfad").strip()
    eingetragen = m.group("ziffer")
    gerechnet, abw = _beispiel_test_datei_ziffer(pfad, basis_ordner)
    if abw is None and eingetragen != gerechnet:
        abw = "Prüfziffer stimmt nicht: eingetragen %s, gerechnet %s" % (
            eingetragen, gerechnet)
    return {"zeile": zeile.rstrip(), "pfad": pfad, "eingetragen": eingetragen,
            "gerechnet": gerechnet, "abweichung": abw}


def _beispiel_abnahme_zeile(zeile):
    """Eintrag einer `**Abnahme:**`-Zeile; Form kaputt → Abweichung (E-d). Die
    Ziffer-Abweichung setzt der Aufrufer nach der Rechnung (Kreis)."""
    m = _BEISPIEL_ABNAHME_ZEILE_RE.match(zeile)
    if m is None:
        ms = _BEISPIEL_ABNAHME_SITZUNG_RE.match(zeile)
        if ms is not None and ms.group("vorl") and ms.group("stellung") != "semi":
            ms = None
        if ms is not None:
            return {"zeile": zeile.rstrip(), "datum": ms.group("datum"),
                    "wortlaut": "Halte-Tafel beispiele=%s · Zeile %s"
                                % (ms.group("stellung"), ms.group("zeile")),
                    "eingetragen": ms.group("ziffer"), "abweichung": None,
                    "sitzung": True, "vorlaeufig": ms.group("vorl") is not None}
        return {"zeile": zeile.rstrip(), "datum": None, "wortlaut": None,
                "eingetragen": None,
                "abweichung": "Abnahme-Zeile nicht lesbar (Form: %s)"
                              % _BEISPIEL_FORM_ABNAHME}
    return {"zeile": zeile.rstrip(), "datum": m.group("datum"),
            "wortlaut": m.group("wortlaut"), "eingetragen": m.group("ziffer"),
            "abweichung": None}


def _beispiel_abnahme_mehrere(zeilen):
    """Mehr als eine Abnahme-Zeile im Block (E-d): weder gültige Abnahme noch
    Entwurf. `abweichung` benennt Anzahl und Wortlaute; die Einzelfelder bleiben
    leer, damit keine Zeile still als gültig durchgeht. Zusätzliche Schlüssel
    `anzahl` und `zeilen` machen den Befund maschinenlesbar."""
    wortlaute = [z.rstrip() for z in zeilen]
    return {"zeile": wortlaute[0], "datum": None, "wortlaut": None,
            "eingetragen": None,
            "abweichung": ("mehrere Abnahme-Zeilen (%d): %s — es ist genau eine "
                           "Abnahme-Zeile zulässig (Form: %s)"
                           % (len(wortlaute), " · ".join(wortlaute),
                              _BEISPIEL_FORM_ABNAHME)),
            "anzahl": len(wortlaute), "zeilen": wortlaute}


def _beispiel_block_lesen(block_zeilen, start_zeile, art, basis_ordner):
    """Werte eines Beispiel-Blocks aus seinen Zeilen (Zeile 0 = Kopf/Feld).
    Beispiel-Zeilen sind ausschließlich die nummerierten Zeilen; Fortsetzungs-
    zeilen zählen nicht (E-c). Test-Zeilen werden in ihrer Reihenfolge gelesen.
    Genau eine Abnahme-Zeile wird ausgewertet; bei keiner ist `abnahme` None
    (= Entwurf), bei mehreren liefert `abnahme` eine benannte Abweichung."""
    beispiele = []
    test_zeilen = []
    abnahme_zeilen = []
    for zeile in block_zeilen[1:]:
        if _BEISPIEL_NUMMER_RE.match(zeile):
            beispiele.append(zeile.rstrip())
        elif _beispiel_zeilen_art(zeile) == "test":
            test_zeilen.append(_beispiel_test_zeile(zeile, basis_ordner))
        elif _beispiel_zeilen_art(zeile) == "abnahme":
            abnahme_zeilen.append(zeile)
    abnahme = None
    if len(abnahme_zeilen) == 1:
        abnahme = _beispiel_abnahme_zeile(abnahme_zeilen[0])
    elif len(abnahme_zeilen) > 1:
        abnahme = _beispiel_abnahme_mehrere(abnahme_zeilen)
    basis = list(beispiele)
    for tz in test_zeilen:
        basis.append(tz["zeile"])
        if tz["pfad"] is None:
            basis.append(_BEISPIEL_FORMFEHLER_MARKER)
        else:
            basis.append(tz["gerechnet"] if tz["gerechnet"] is not None
                         else _BEISPIEL_FEHLT_MARKER)
    abnahme_ziffer = _beispiel_ziffer("\n".join(basis))
    if (abnahme is not None and abnahme["eingetragen"] is not None
            and abnahme["eingetragen"] != abnahme_ziffer):
        abnahme["abweichung"] = (
            "Prüfziffer stimmt nicht: eingetragen %s, gerechnet %s"
            % (abnahme["eingetragen"], abnahme_ziffer))
    return {"art": art, "start_zeile": start_zeile, "beispiele": beispiele,
            "test_zeilen": test_zeilen, "abnahme": abnahme,
            "abnahme_ziffer": abnahme_ziffer}


def beispiel_bloecke(text, basis_ordner):
    """Findet die „Beispiele zur Abnahme"-Blöcke eines Plan-Papiers und rechnet
    ihre Prüfziffern (SYS-ZIELFADEN-01 W3-1).

    Eingabe
      text         Volltext des Plan-Papiers (Wellen-Bauplan oder Hauptplan);
                   None wird mit TypeError abgelehnt.
      basis_ordner Ordner, gegen den die Pfade der `**Test:**`-Zeilen gelesen
                   werden (relative Pfade darin, absolute bleiben absolut).

    Rückgabe: Liste von Dicts, je Block:
      art             "ueberschrift" (Abschnitt `### Beispiele zur Abnahme`)
                      oder "feld" (Fett-Feld `**Beispiele zur Abnahme:**`).
      start_zeile     0-basierte Zeile des Kopfes im (bereinigten) Text.
      beispiele       Liste der nummerierten Beispiel-Zeilen im Wortlaut.
      test_zeilen     Liste von Dicts je `**Test:**`-Zeile: zeile · pfad ·
                      eingetragen · gerechnet (Ziffer des Datei-Inhalts oder
                      None) · abweichung (None = passt). Fehlt die Datei, ist
                      `gerechnet` None und `abweichung` benennt es — kein
                      Ersatzwert.
      abnahme         Dict der `**Abnahme:**`-Zeile: zeile · datum · wortlaut ·
                      eingetragen · abweichung (Sitzungs-Form zusätzlich
                      sitzung=True und vorlaeufig); ODER None, wenn keine
                      Abnahme-Zeile dasteht (= Entwurf). Stehen mehrere
                      Abnahme-Zeilen im Block, ist der Block weder gültig
                      abgenommen noch Entwurf: das Dict trägt `abweichung`
                      (Anzahl + Wortlaute) sowie `anzahl` und `zeilen`.
      abnahme_ziffer  gerechnete Ziffer über Beispiel-Zeilen UND Test-Zeilen
                      (Test-Zeile im Wortlaut plus Ziffer ihres Datei-Inhalts;
                      fehlende Datei als benannter Marker; formal kaputte Test-
                      Zeile im Wortlaut plus <Test-Zeile Formfehler>). Zeilenenden und
                      Leerraum am Zeilenende zählen nicht; jede andere Änderung
                      ändert die Ziffer.

    Text in Code-Zäunen und HTML-Kommentaren zählt nicht (vorhandene Helfer).
    Fett-Beschriftungen, die ohne Leerraum und Doppelpunkte, unabhängig von
    Großschreibung Test/Abnahme heißen, werden auch bei kaputter Form gelesen
    und beenden keinen Fett-Feld-Block; dasselbe gilt, wenn davor ein Markdown-
    Listen-/Zitat-Präfix (`-`, `*`, `+`, `>`) steht — auch das ist nicht die
    Soll-Form und wird als Formfehler gemeldet. Die exakte Soll-Form bleibt
    unverändert; Formfehler liefern eine benannte Abweichung, keine gültige
    Abnahme (E-d). Bewusste, benannte Grenze: Zeilen ohne Fett-Markup
    (`Test: …`, `Abnahme: …` als Fließtext) bleiben außerhalb der Erkennung,
    weil sie von Prosa nicht zu unterscheiden sind.
    Die Funktion schreibt nichts, hat keinen Unterbefehl und wird in W3-1 von
    niemandem im Produktiv-Code aufgerufen.
    """
    if text is None:
        raise TypeError("beispiel_bloecke: text darf nicht None sein")
    sauber = _HTML_KOMMENTAR_RE.sub("", _text_ohne_code_fences(text))
    zeilen = _BEISPIEL_ZEILENENDE_RE.sub("\n", sauber).split("\n")
    bloecke = []
    i = 0
    while i < len(zeilen):
        zeile = zeilen[i]
        if _BEISPIEL_UEBERSCHRIFT_RE.match(zeile):
            j = i + 1
            while (j < len(zeilen)
                   and not _BEISPIEL_UEBERSCHRIFT_ANFANG_RE.match(zeilen[j])):
                j += 1
            bloecke.append(_beispiel_block_lesen(
                zeilen[i:j], i, "ueberschrift", basis_ordner))
            i = j
            continue
        if _BEISPIEL_FELD_RE.match(zeile):
            j = i + 1
            while j < len(zeilen):
                z = zeilen[j]
                if (_BEISPIEL_UEBERSCHRIFT_ANFANG_RE.match(z)
                        or _BEISPIEL_TRENNLINIE_RE.match(z)
                        or (_BEISPIEL_FETTFELD_RE.match(z)
                            and _beispiel_zeilen_art(z) is None)):
                    break
                j += 1
            bloecke.append(_beispiel_block_lesen(
                zeilen[i:j], i, "feld", basis_ordner))
            i = j
            continue
        i += 1
    return bloecke


def beispiel_block_klassifizieren(block):
    """Ordnet Leser-Blöcke als entwurf, gueltig oder abweichung ein.

    Eine Abnahme gilt nur ohne Abnahme- und Testzeilen-Abweichung. Entwürfe
    bleiben unabhängig von ihren noch unfertigen Testzeilen Entwürfe.
    """
    if block["abnahme"] is None:
        return "entwurf"
    if (block["abnahme"]["abweichung"] is None
            and all(t["abweichung"] is None for t in block["test_zeilen"])):
        return "gueltig"
    return "abweichung"


def neue_form_art(text):
    """Immer None: die neue Plan-Form ist zurueckgebaut (Reha SYS-SCHLANK-01 E2b); es
    gibt nur noch die Altform. Name bleibt, weil `kontra.py` ihn aufruft."""
    return None


def wellen_hauptplan(text, pfad=None):
    """Gemeinsame BF3-Erkennung; None bedeutet volle lokale Pflichten.

    pfad ist optional fuer bisherige reine Text-Aufrufer. Ohne Dokumentort ist
    kein relativer Verweis beweisbar. Ein Hauptplan ist selbst kein Wellenplan:
    Ketten (auch Zyklen/Selbstverweise) werden abgewiesen, nicht rekursiv verfolgt.
    """
    if pfad is None or not os.path.basename(pfad).startswith("BAUPLAN"):
        return None
    sauber = _HTML_KOMMENTAR_RE.sub("", _text_ohne_code_fences(text))
    kopf = sauber.split("\n## ", 1)[0]
    # Alte Form zurueck (Reha SYS-SCHLANK-01 E2b, Weg A strikt: Wellen-Dateien
    # ohne Stand-Zeile gibt es nicht mehr). Das alte Verhalten: nur eine
    # Wellen-Bauplan mit `**Hauptplan:**` IN der Stand-Zeile ist ein Wellen-Bauplan.
    stand = re.search(r"^\*\*Stand:\*\*[^\n]*", kopf, re.MULTILINE)
    if stand is None:
        return None
    link = _HAUPTPLAN_KOPF_LINK_RE.search(stand.group(0))
    if link is None:
        return None
    ziel = _hauptplan_link_ziel(link.group(1), pfad)
    if ziel is None or ziel == os.path.realpath(pfad):
        return None
    try:
        with open(ziel, encoding="utf-8") as f:
            haupt = f.read()
    except (OSError, UnicodeDecodeError):
        return None
    haupt_sauber = _HTML_KOMMENTAR_RE.sub("", _text_ohne_code_fences(haupt))
    haupt_kopf = haupt_sauber.split("\n## ", 1)[0]
    if re.search(r"^\*\*Stand:\*\*[^\n]*\*\*Hauptplan:\*\*", haupt_kopf, re.MULTILINE):
        return None
    block = _ziel_karte_block(haupt_sauber)
    if block is None or _STUFE_KLEIN_RE.search(block):
        return None
    for feld in ("Wer tut danach was anders", "Woran gemessen", "Ausgangswert",
                 "Prüftermin", "Kernziele"):
        if not re.search(r"^\|\s*\*\*" + re.escape(feld), block, re.MULTILINE):
            return None
    if not re.search(r"^\s*-\s*\*\*Z\d+\b", block, re.MULTILINE):
        return None
    if zielfaden_defekte("bauplan", haupt):
        return None
    if doc_form_pflicht_defekte("bauplan", haupt):
        return None
    # Zuordnung Kernziel → Welle ist keine Pflicht mehr (D5, Änderung von #1328
    # bleibt); lazy an genau dieser Naht: hygiene konsumiert denselben Helfer.
    from hygiene_checks import vision_anker_status
    if vision_anker_status(haupt):
        return None
    return ziel, haupt


def _hauptplan_link_ziel(link, pfad):
    raw = link.split("#", 1)[0]
    if not raw or "://" in raw or "<" in raw or "…" in raw:
        return None
    ziel = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(pfad)), raw))
    if not re.fullmatch(r"BAUPLAN[^/\\]*\.md", os.path.basename(ziel)):
        return None
    return ziel


def hauptplan_verweis_im_block(block, hauptplan, pfad):
    """Ein echter Markdown-Verweis auf genau den erkannten Hauptplan."""
    return any(_hauptplan_link_ziel(m.group(1), pfad) == hauptplan
               for m in re.finditer(r"\[[^\]]+\]\(([^)]+)\)", block))


def _hauptplan_zielwerte(text):
    """Liest Block, Z-Kennungen, ersten Wert und alle Rohwerte ohne Beispiele.

    Code-Bloecke und danach HTML-Kommentare werden fuer beide Aufrufer entfernt.
    Keine Bewertung (auch bei leeren Zeilen); der Schreiber prueft alle Zeilen
    vor Dateianlage.
    """
    sauber = _HTML_KOMMENTAR_RE.sub("", _text_ohne_code_fences(text))
    block = _ziel_karte_block(sauber)
    if block is None:
        return None, [], None, []
    ids = list(dict.fromkeys(re.findall(r"^\s*-\s*\*\*(Z\d+)\b", block, re.MULTILINE)))
    zeile = r"^\|\s*\*\*Versuchsobjekt\*\*\s*\|\s*"
    versuch = re.search(zeile + r"([^|]+)\|", block, re.MULTILINE)
    versuche = re.findall(zeile + r"([^|]*)\|", block, re.MULTILINE)
    return block, ids, versuch.group(1).strip() if versuch else None, versuche


def zielfaden_defekte(doc_typ, text, pfad=None):
    """Fehlende Ziel-Faden-Pflichtteile für `doc_typ` — reine Präsenz-Prüfung,
    OHNE Altbestand-Ausnahme (die macht `zielfaden_tor_defekte`).

    Rückgabe: Liste der Klartext-Namen (leer = vorhanden). Unbekannter Typ → [].
    Konzept und Bauplan: Ziel-Karte + Zeile Versuchsobjekt (die Zuordnungs-
    Tabelle ist seit W-ABBAU-6 keine Pflicht mehr). Steht im Ziel-Karten-Block
    „entfällt, Stufe klein …" (H3-A), genügt der Block allein.
    BF3: gueltige lokale Vollform zuerst; nur eine reine Verweisform nutzt
    danach die gemeinsame Hauptplan-Erkennung. pfad=None bleibt lokal streng.
    """
    marker = ZIELFADEN_PFLICHT_MARKER.get(doc_typ)
    if not marker:
        return []
    sauber = _text_ohne_code_fences(text)
    block = _ziel_karte_block(sauber)
    # Erst die unveraenderten lokalen Pflichten: BF3 erlaubt die Kurzform,
    # verbietet aber keine gueltige Vollform (auch mit Hauptplan-Kopf).
    # Schreib-Hinweise im HTML-Kommentar zaehlen nicht als Stufe-klein-Zeile.
    if block is not None and _STUFE_KLEIN_RE.search(_HTML_KOMMENTAR_RE.sub("", block)):
        return []
    fehlend = [name for name, muster in marker
               if not re.search(muster, sauber, re.MULTILINE)]
    if block is not None and not _VERSUCHSOBJEKT_RE.search(block):
        fehlend.append(ZIELFADEN_VERSUCHSOBJEKT_NAME)
    if not fehlend:
        return []
    # Eine unvollstaendige lokale Tabelle/Zuordnung ist keine Verweisform.
    # Ein zusaetzlicher Link darf ihre Fehler nicht verdecken.
    if ((block is not None and re.search(r"^\s*\|", _HTML_KOMMENTAR_RE.sub("", block), re.MULTILINE))
            or re.search(r"^##\s+Zuordnung Kernziel", sauber, re.MULTILINE)):
        return fehlend
    haupt = wellen_hauptplan(text, pfad) if doc_typ == "bauplan" else None
    if haupt is not None and block is not None:
        ziel, haupt_text = haupt
        referenz = _HTML_KOMMENTAR_RE.sub("", block)
        _haupt_block, haupt_ids, haupt_versuch, _haupt_versuche = _hauptplan_zielwerte(haupt_text)
        ids = set(haupt_ids)
        kern = re.search(r"\*\*Kernziele:\*\*\s*([^\n·]+)", referenz)
        genannt = set(re.findall(r"\bZ\d+\b", kern.group(1))) if kern else set()
        versuch = re.search(r"\*\*Versuchsobjekt:\*\*\s*(SYS-[A-Za-z0-9-]+|I-[A-Za-z0-9_-]+|keins)\s*(?:$|[·\n])", referenz)
        fehler = []
        if not hauptplan_verweis_im_block(referenz, ziel, pfad):
            fehler.append("Ziel-Karte-Verweis auf Hauptplan fehlt")
        if not genannt or not genannt <= ids or (kern and "<" in kern.group(1)):
            fehler.append("Kernziel-IDs aus Hauptplan fehlen/ungueltig")
        if versuch is None or haupt_versuch is None or versuch.group(1) != haupt_versuch:
            fehler.append(ZIELFADEN_VERSUCHSOBJEKT_NAME)
        return fehler
    return fehlend


def ist_altbestand(pfad, ref="main"):
    """Gibt es das Doc auf `ref` schon? (Hans-Entscheid H1: `git cat-file -e`.)

    Rückgabe: (True|False, None) bei klarer Antwort · (None, grund) wenn git die
    Frage nicht beantworten kann (kein Repo, kein `ref`, git fehlt). Der Aufrufer
    behandelt None fail-closed (= neues Doc) und meldet `grund` laut.

    Gefragt wird relativ zum Ordner der Datei (`<ref>:./<name>`), damit es in
    jedem Worktree und an jedem KS-Standort gleich funktioniert, ohne
    Pfad-Umrechnung zwischen Laufwerks- und Repo-Pfad.

    Fehlt der Pfad auf `ref`, zählt auch eine gegenüber `ref` nur verschobene oder
    umbenannte Datei (auch mit Änderung, Schwelle `UMBENENNUNG_AEHNLICHKEIT`) als
    Altbestand, wenn ihr alter Pfad auf `ref` liegt (`_umbenannt_von`).
    """
    ordner = os.path.dirname(os.path.abspath(pfad))
    name = os.path.basename(pfad)
    if not os.path.isdir(ordner):
        return None, f"Ordner fehlt: {ordner}"
    rc, _out, _err = _git(["cat-file", "-e", f"{ref}:./{name}"], ordner)
    if rc == 0:
        return True, None
    # Nicht gefunden ODER git kann gar nicht antworten? Erst ein lesbares `ref`
    # macht aus dem Fehlschlag ein echtes „gibt es auf main nicht".
    rc, _out, err = _git(["rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"],
                         ordner)
    if rc != 0:
        return None, (f"`git rev-parse --verify {ref}` in {ordner} scheiterte "
                      f"(rc={rc}{': ' + err if err else ''})")
    # Unter diesem Pfad nicht auf `ref` — aber vielleicht nur verschoben/umbenannt
    # (Ordner-Umzug, auch mit Änderung am Inhalt). Dann ist es dasselbe Papier: Altbestand.
    alt_pfad, grund = _umbenannt_von(ordner, name, ref)
    if grund is not None:
        return None, grund
    if alt_pfad is None:
        return False, None
    rc, _out, err = _git(["cat-file", "-e", f"{ref}:{alt_pfad}"], ordner)
    if rc != 0:
        return None, (f"Umbenennung erkannt ({alt_pfad} -> {name}), aber "
                      f"`git cat-file -e {ref}:{alt_pfad}` scheiterte "
                      f"(rc={rc}{': ' + err if err else ''})")
    return True, None


# Ähnlichkeits-Schwelle der Git-Umbenennungserkennung für `ist_altbestand`.
# Wert: 50 % (`-M50%`). Quelle: Git-Standard (`git diff -M` ohne Zahl = 50 %, git-diff(1)).
# Konsequenz: Eine verschobene Datei, deren Inhalt zu mindestens 50 % gleich blieb, gilt
# als dasselbe Papier (Altbestand, keine Plan-Form-Nachrüstung). Darunter gilt sie als
# NEU — die Pflicht greift (strenge Richtung). Der Anlass (W-ABBAU-10, Ordner-Umzug plus
# Abnahme-Zeile) liegt bei 99 %; 50 % lässt Raum für größere Nachträge, ohne ein
# umgeschriebenes Papier als alt durchzuwinken.
UMBENENNUNG_AEHNLICHKEIT = "50%"


def _umbenannt_von(ordner, name, ref):
    """Alter Pfad (repo-relativ) auf `ref`, falls `<ordner>/<name>` gegenüber `ref` per
    Git-Umbenennungserkennung (Stand = Arbeitsbaum) aus einer anderen Datei hervorging.

    Rückgabe: (alter_pfad|None, None) bei klarer Antwort · (None, grund) wenn git nicht
    antworten kann — der Aufrufer meldet das laut (fail-closed als NEU).

    Ohne Pfad-Einschränkung, weil die Erkennung Quelle UND Ziel im Diff braucht; `-l0`
    hebt die Kandidaten-Grenze (`diff.renameLimit`) auf, damit ein großer Ordner-Umzug
    nicht still ohne Erkennung bleibt. Meldet git trotzdem übersprungene Erkennung, ist
    das ein lauter Fehler."""
    rc, prefix, err = _git(["rev-parse", "--show-prefix"], ordner)
    if rc != 0:
        return None, (f"`git rev-parse --show-prefix` in {ordner} scheiterte "
                      f"(rc={rc}{': ' + err if err else ''})")
    ziel = prefix.replace("\\", "/") + name
    import git_lesen
    try:
        with git_lesen.mit_index_kopie(ordner) as env:
            rc, out, err = _git(["diff", f"-M{UMBENENNUNG_AEHNLICHKEIT}", "-l0", "-z",
                                 "--name-status", "--diff-filter=R", ref, "--"], ordner, env=env)
    except git_lesen.IndexKopieFehler as exc:
        return None, str(exc)
    if rc != 0:
        return None, (f"`git diff -M{UMBENENNUNG_AEHNLICHKEIT} --diff-filter=R {ref}` "
                      f"in {ordner} scheiterte (rc={rc}{': ' + err if err else ''})")
    if "rename detection was skipped" in err:
        return None, (f"Umbenennungserkennung gegen {ref} in {ordner} übersprungen: {err}")
    felder = out.split("\0")
    # -z --name-status: je Umbenennung drei Felder „R<nn>", alter Pfad, neuer Pfad.
    for i in range(0, len(felder) - 2, 3):
        if felder[i].startswith("R") and felder[i + 2] == ziel:
            return felder[i + 1], None
    return None, None


def zielfaden_tor_defekte(doc_typ, text, pfad):
    """Ziel-Faden-Defekte MIT Altbestand-Ausnahme (H1) — die eine Funktion, die
    alle Tore und der Melder rufen.

    Rückgabe: (fehlend, warnung). `fehlend` = Liste wie `zielfaden_defekte`, aber
    leer für Docs, die auf `main` schon existieren. `warnung` ist gesetzt, wenn
    die Altbestand-Frage nicht beantwortbar war: dann gilt das Doc als NEU
    (fail-closed) und der Aufrufer MUSS die Warnung ausgeben. git wird nur
    gefragt, wenn überhaupt etwas fehlt.
    """
    fehlend = zielfaden_defekte(doc_typ, text, pfad=pfad)
    if not fehlend:
        return [], None
    alt, grund = ist_altbestand(pfad)
    if alt:
        return [], None
    warnung = None
    if alt is None:
        warnung = (f"Altbestand-Prüfung (git cat-file main:<pfad>) nicht ausführbar "
                   f"für {pfad}: {grund} — Doc gilt als NEU, Ziel-Faden-Pflicht "
                   f"greift (fail-closed)")
    return fehlend, warnung


# ===========================================================================
# f) Abnahme-Block — der Leser (W-GRAPH-E5A-BAU-1, Form-Vertrag Abschnitt 1–3)
# ===========================================================================
# Reine Lese-Funktionen, KEIN Tor, KEIN CLI-Unterbefehl. Der Leser prüft nur die
# FORM eines `abnahme`-Blocks, nie die Qualität der Kriterien. Er hängt in keinem
# Claim-/Abschluss-Weg; gerufen wird er erst von der späteren Prüfung.
ABNAHME_INFO = "abnahme"
ABNAHME_PFLICHTFELDER = ("id", "sagt", "art", "nachweis", "zustand")
ABNAHME_ART_WERTE = ("befehl", "messung", "fundstelle", "gegenprobe",
                     "handprobe", "nicht-herstellbar")
ABNAHME_ZUSTAND_WERTE = ("offen", "erfuellt", "nicht-herstellbar", "entfallen")
# (Feld, Wert) — trifft eines davon zu, ist `grund` Pflicht.
ABNAHME_GRUND_PFLICHT_BEI = (("art", "nicht-herstellbar"),
                             ("zustand", "nicht-herstellbar"),
                             ("zustand", "entfallen"))

_ABNAHME_ZAUN_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
_ABNAHME_FELD_RE = re.compile(r"^([a-z][a-z0-9_-]*):(.*)$")


def _abnahme_zaun(zeile):
    """(zeichen, laenge, info) einer Zaun-Zeile, sonst None (CommonMark-Lesart)."""
    m = _ABNAHME_ZAUN_RE.match(zeile)
    if not m:
        return None
    zeichen, laenge, info = m.group(1)[0], len(m.group(1)), m.group(2)
    if zeichen == "`" and "`" in info:
        return None  # Backtick in der Info-Zeichenkette: Inline-Code, kein Zaun
    return zeichen, laenge, info.strip()


def _abnahme_datensaetze(zeilen):
    """Zerlegt die Inhalts-Zeilen eines Blocks in Datensätze.

    `zeilen` = Liste (zeilennummer, text). Datensätze trennt mindestens eine
    Leerzeile. Gewertet werden nur Zeilen der Form `feld: wert` (Feldname klein,
    ASCII, ab Zeilenanfang); alle anderen Zeilen werden nicht gewertet und sind
    kein Mangel. Steht ein Feld im Datensatz zweimal, zählt das erste. Ein
    Datensatz ohne jede `feld: wert`-Zeile entsteht nicht; seine `zeile` ist
    die der ersten Feld-Zeile.
    """
    saetze, aktuell = [], None
    for nr, text in zeilen:
        if not text.strip():
            aktuell = None
            continue
        m = _ABNAHME_FELD_RE.match(text)
        if not m:
            continue
        if aktuell is None:
            aktuell = {"zeile": nr, "felder": {}}
            saetze.append(aktuell)
        name, wert = m.group(1), m.group(2).strip()
        if name not in aktuell["felder"]:
            aktuell["felder"][name] = wert
    return saetze


def abnahme_bloecke(text):
    """Alle Abnahme-Blöcke des Dokuments, in Dokument-Reihenfolge.

    Ein Block ist ein Code-Zaun AUF OBERSTER EBENE, dessen Info-Zeichenkette
    (nach strip) genau `abnahme` lautet. Zaun-Regel wie CommonMark: bis zu drei
    Leerzeichen, dann mindestens drei gleiche `` ` `` oder `~`; ein offener Zaun
    schließt nur eine Zaun-Zeile desselben Zeichens, mindestens so lang, ohne
    Info-Zeichenkette; ein nie geschlossener Zaun läuft bis Dateiende. Was in
    einem äußeren Zaun steht (auch ein `abnahme`-Zaun) und jeder Zaun mit
    anderer Info (z. B. `abnahme-beispiel`) zählt nie. Alle Blöcke zählen.

    Rückgabe: [{"zeile": <1-basierte Zeile der öffnenden Zaun-Zeile>,
    "datensaetze": [{"zeile": int, "felder": {name: wert}}]}]. `felder` führt
    jede `feld: wert`-Zeile (auch unbekannte Namen — die werden nur nicht
    gewertet).
    """
    bloecke, offen, inhalt = [], None, []
    for nr, roh in enumerate(text.splitlines(), 1):
        zaun = _abnahme_zaun(roh)
        if offen is None:
            if zaun is not None:
                offen = (zaun[0], zaun[1], zaun[2] == ABNAHME_INFO, nr)
                inhalt = []
            continue
        if zaun is not None and zaun[0] == offen[0] and zaun[1] >= offen[1] \
                and zaun[2] == "":
            if offen[2]:
                bloecke.append({"zeile": offen[3],
                                "datensaetze": _abnahme_datensaetze(inhalt)})
            offen = None
            continue
        inhalt.append((nr, roh))
    if offen is not None and offen[2]:
        bloecke.append({"zeile": offen[3],
                        "datensaetze": _abnahme_datensaetze(inhalt)})
    return bloecke


def _abnahme_mangel(zeile, id_wert, typ, satz):
    return {"zeile": zeile, "id": id_wert or None, "typ": typ, "text": satz}


def abnahme_maengel(text):
    """Form-Mängel aller Abnahme-Blöcke — genau vier Typen, je Datensatz höchstens
    einer je Typ: `pflichtfeld-fehlt` (Pflichtfeld fehlt oder leer; ein Block ganz
    ohne Datensatz ergibt einen) · `art-unbekannt` · `zustand-unbekannt` ·
    `grund-fehlt` (bei art/zustand `nicht-herstellbar` oder zustand `entfallen`).

    Kein Urteil über Inhalt. Ein Dokument ohne Block hat keinen Mangel. Zeilen
    ohne `feld: wert` und unbekannte Feldnamen werden bewusst nicht gewertet.
    Rückgabe: [{"zeile": int, "id": str|None, "typ": str, "text": str}].
    """
    maengel = []
    for block in abnahme_bloecke(text):
        if not block["datensaetze"]:
            maengel.append(_abnahme_mangel(
                block["zeile"], None, "pflichtfeld-fehlt",
                "Abnahme-Block ohne Datensatz."))
            continue
        for satz in block["datensaetze"]:
            felder, zeile = satz["felder"], satz["zeile"]
            kennung = felder.get("id")
            fehlt = [f for f in ABNAHME_PFLICHTFELDER if not felder.get(f)]
            if fehlt:
                maengel.append(_abnahme_mangel(
                    zeile, kennung, "pflichtfeld-fehlt",
                    f"Pflichtfeld fehlt oder ist leer: {', '.join(fehlt)}."))
            art, zustand = felder.get("art"), felder.get("zustand")
            if art and art not in ABNAHME_ART_WERTE:
                maengel.append(_abnahme_mangel(
                    zeile, kennung, "art-unbekannt",
                    f"Unbekannter art-Wert „{art}“ "
                    f"(erlaubt: {', '.join(ABNAHME_ART_WERTE)})."))
            if zustand and zustand not in ABNAHME_ZUSTAND_WERTE:
                maengel.append(_abnahme_mangel(
                    zeile, kennung, "zustand-unbekannt",
                    f"Unbekannter zustand-Wert „{zustand}“ "
                    f"(erlaubt: {', '.join(ABNAHME_ZUSTAND_WERTE)})."))
            if not felder.get("grund") and any(
                    felder.get(f) == w for f, w in ABNAHME_GRUND_PFLICHT_BEI):
                maengel.append(_abnahme_mangel(
                    zeile, kennung, "grund-fehlt",
                    "Feld grund fehlt oder ist leer, obwohl art oder zustand "
                    "nicht-herstellbar bzw. zustand entfallen ist."))
    return maengel


def abnahme_form_maengel(pfad):
    """Andock-Punkt: liest die Datei (UTF-8) und gibt `abnahme_maengel(text)`
    zurück. Lese-Fehler (fehlende Datei, falsche Kodierung) laufen durch.
    """
    with open(pfad, encoding="utf-8") as fh:
        return abnahme_maengel(fh.read())


def form_punkte_kommentar(doc_typ):
    """HTML-Kommentar-Block mit ALLEN Form-Punkten des Typs (W1-Regel-Zeiger).

    Unsichtbar im Render, sichtbar beim Schreiben. Additiv: verändert die
    vorhandene Struktur (## Hans-Übersicht / ## Vision-Anker) nicht. Die Punkte
    stehen bewusst mit mittelzeiligem `##` (nie am Zeilenanfang), damit der
    `^##`-Marker-Riegel der Tore diesen Kommentar nicht fälschlich als echte
    Sektion liest.
    """
    punkte = DOC_FORM_PUNKTE.get(doc_typ)
    if not punkte:
        return ""
    typ_label = "Bauplan" if doc_typ == "bauplan" else "Konzept"
    zeilen = [
        f"<!-- ═══ FORM-CHECKLISTE {typ_label} ({len(punkte)} Punkte) — "
        f"SYS-DOCWACHT-01, beim Schreiben abarbeiten (unsichtbar im Render) ═══",
    ]
    for i, (_kuerzel, klartext, zeiger) in enumerate(punkte, 1):
        zeilen.append(f"     [{i}] {klartext}  →  {zeiger}")
    if doc_typ == "konzept":
        zeilen.append("     ⚠ KEINE Hans-Übersicht / Wellen-Tabelle / Legende — "
                      "die gehören dem Bauplan.")
    zeilen.append("     Quelle: REFERENZ_Doc-Vorlagen.md + "
                  "regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_ziel_karte_beispiele_abnahme_2026-11-15_ticket-1978.md -->")
    return "\n".join(zeilen)

# SYS-ZIELFADEN-01 W1 — Ziel-Karten-Block (Konzept + Design-Dokument). Schreib-
# Hinweise stehen als HTML-Kommentar (unsichtbar im Render); sie zählen für das
# Tor nicht als Stufe-klein-Zeile. Der Platzhalter beim Versuchsobjekt besteht
# das Tor bewusst NICHT, bis er ausgefüllt ist.
def _ziel_karte_skelett(doc_typ):
    if doc_typ == "bauplan":
        herkunft = ("<!-- Im Design-Dokument stehen die Kernziele im Wortlaut in der Ziel-Karte "
                    "selbst, kein Zeiger (einzige Quelle; Konzept und Hauptplan sind ein Dokument). "
                    "Eine Änderung an einem der Felder braucht Hans' ausdrückliche Abnahme, es ist "
                    "seine Absicht (regeln/bei-scope-verletzungen-1-subagent-verstoss/regel_scope_aenderung_markieren_abtreten_2026-11-15_ticket-1978.md). -->\n")
        kernziel_kopf = "**Kernziele Z1–Zn** — im Wortlaut, nichts gekürzt, nichts umformuliert:\n"
        nicht_ziele = "| **Nicht-Ziele** | <was das Vorhaben ausdrücklich nicht tut> |\n"
    else:
        herkunft = ("<!-- Eine Änderung an einem der Felder braucht Hans' ausdrückliche "
                    "Abnahme, es ist seine Absicht (regeln/bei-scope-verletzungen-1-subagent-verstoss/regel_scope_aenderung_markieren_abtreten_2026-11-15_ticket-1978.md). -->\n")
        kernziel_kopf = "**Kernziele Z1–Zn:**\n"
        nicht_ziele = ""
    return (
        "## Ziel-Karte\n"
        "\n"
        "<!-- Aufwands-Stufe (Regel: regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_ziel_karte_beispiele_abnahme_2026-11-15_ticket-1978.md §Ziel-Karte, "
        "Geltung WFB-TREUE-01; Herkunft Konzept SYS-ZIELFADEN-01 §Anti-Ritual, dort "
        "geändert durch W7): klein = Einzel-Welle ohne eigenen Hauptplan "
        "(mit (Bestands-)Konzept oder Hauptplan mit Wellen nicht zulässig) → "
        "Tabelle und Kernziele durch EINE Zeile "
        "ersetzen: Ziel-Karte entfällt (Stufe klein), weil <Grund> · mittel = "
        "Initiative mit Bauplan → Tabelle ausfüllen · groß = Klasse ≥3 oder "
        "konkurrierende Wege → Tabelle ausfüllen; aktive Wege-Suche und bedingter Praxistest "
        "nach regeln/bevor-ein-bau-plan-an-hans-geht/regel_plan_gegencheck_dreizehn_regeln_2026-11-15_ticket-1978.md, WFB-PLAN-01 Regel 1. Bei Praxisbeleg: "
        "Abschnitt „Was der Prototyp gezeigt hat“ im Konzept, ohne Konzept im Plan. -->\n"
        f"{herkunft}"
        "\n"
        "| Feld | Inhalt |\n"
        "|---|---|\n"
        "| **Wer tut danach was anders** | <wer handelt nach dem Bau anders, und wie> |\n"
        "| **Woran gemessen (eine Messgröße)** | <eine Messgröße> — *Die Messgröße "
        "folgt dem Ziel, nicht der Messbarkeit; kein Messweg → „Messweg fehlt\", "
        "Messen wird Bauaufgabe.* |\n"
        "| **Ausgangswert** | <heutiger Wert der Messgröße, mit Quelle> |\n"
        "| **Prüftermin** | <JJJJ-MM-TT — wann die Messgröße abgelesen wird> |\n"
        "| **Versuchsobjekt** | <Initiative-ID> \\| keins |\n"
        "| **Kernziele** | Z1–Zn im Block direkt unter dieser Tabelle |\n"
        f"{nicht_ziele}"
        "\n"
        f"{kernziel_kopf}"
        "\n"
        "- **Z1 — <Name>:** *„<Wortlaut>\"*\n"
    )


_KEIN_EINTRAG = "kein Eintrag\n"
_BEISPIELE_HINWEIS = (
    "<!-- Nummerierte Beispiele (Gegeben / wenn / dann), mindestens zwei. Nach Hans' Abnahme "
    "darunter: je Beispiel-Test-Datei eine Zeile Test (Pfad und Prüfziffer, nur bei ausführbaren "
    "Beispielen), zuletzt die Zeile Abnahme (Hans, Datum, Wortlaut, Prüfziffer). Ohne Abnahme-Zeile "
    "sind es Entwürfe. Form: regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_ziel_karte_beispiele_abnahme_2026-11-15_ticket-1978.md, Abgenommene Beispiele. -->\n")


# Minimal-Skelett des Bauplan-Headers, falls der Copy-Anker
# `regeln/vorlage_bauplan_header.md` nicht lesbar ist. Reine Rückfall-Fassung;
# die Anker-Datei bleibt Quelle der Wahrheit. Reha SYS-SCHLANK-01 E2b (Weg A):
# der Header tauscht an die alte Form mit Hans-Übersicht zurück.
_BAUPLAN_HEADER_FALLBACK = """## Hans-Übersicht

**Was die Initiative tut:** <1-2 Sätze Laien-Sprache. Kein Tech-Vokabular ohne sofortige Übersetzung. Wenn nicht in 2-3 Sätzen klar formulierbar → Plan ist noch nicht klar genug.>

| Welle | Was sie tut (in einfach) | notwendigkeit | Status |
|---|---|---|---|
| <Klartext-Name> (W-X-1) | <1 Satz Laien-Sprache> | muss | 📋 |

**Legende:** ✅ erledigt · 🔜 nächste · 📋 offen · ⏸ Park · 🔶 wartet auf Dich · ⭕ Lauf beendet, Ziel nicht erreicht

**Als Nächstes:** <höchstens 3 kurze Zeilen>

**Bei Dir:** <je offene Entscheidung eine kurze nummerierte Zeile, ohne feste Zeilenzahl; Entschiedenes nach unten oder in einen ADR; bei eigenem Wellen-Bauplan nur Anzahl+Link>

**Zuletzt geändert:** <höchstens 3 kurze Zeilen>

**Ziel-Abnahme:** offen — fällig, sobald alle muss-Wellen ✅ sind; danach nach jeder weiteren ✅-Welle erneuern
"""


def _lade_bauplan_header(repo_root):
    """Liest `regeln/vorlage_bauplan_header.md` und extrahiert den Header-Block.

    Der Copy-Anker führt den Musterblock zwischen den ersten drei ```markdown-
    Zäunen. Fehlt die Datei oder findet sich der Block nicht, wird der
    Fallback-Header (siehe oben) genutzt und ein `info`-Hinweis auf stderr
    geschrieben.

    Rückgabe: (header_text, quelle) — quelle ∈ {"anker", "fallback"}.
    """
    ankerp = os.path.join(repo_root, "regeln", "vorlage_bauplan_header.md")
    try:
        with open(ankerp, encoding="utf-8") as f:
            txt = f.read()
    except OSError as exc:
        print(f"  ℹ Copy-Anker nicht lesbar ({exc}) — Fallback-Header verwendet",
              file=sys.stderr)
        return _BAUPLAN_HEADER_FALLBACK.rstrip("\n"), "fallback"
    m = re.search(r"```markdown\s*\n(.*?)\n```", txt, re.DOTALL)
    if not m:
        print("  ℹ Copy-Anker enthält keinen ```markdown-Block — "
              "Fallback-Header verwendet", file=sys.stderr)
        return _BAUPLAN_HEADER_FALLBACK.rstrip("\n"), "fallback"
    block = m.group(1)
    # Der Anker-Block trägt einen ersten `# BAUPLAN — <Name>`-Titel + eine
    # Stand-Zeile, die im gerenderten Skelett vom Aufrufer-eigenen Titel + der
    # gestempelten Stand-Zeile ersetzt werden. Wir schneiden alles vor der
    # ersten `## Hans-Übersicht`-Sektion weg (inkl. der ersten Trennlinie).
    idx = block.find("## Hans-Übersicht")
    if idx == -1:
        print("  ℹ Copy-Anker enthält keine ## Hans-Übersicht-Sektion — "
              "Fallback-Header verwendet", file=sys.stderr)
        return _BAUPLAN_HEADER_FALLBACK.rstrip("\n"), "fallback"
    tail = block[idx:]
    stop = re.search(r"\n---\n", tail)
    if stop:
        tail = tail[: stop.start()]
    return tail.rstrip("\n"), "anker"


# Technik wird separat vom Hans-Header gerendert (auch beim Wellenplan).
# Wortlaut wie in beiden Gerüsten von regeln/vorlage_bauplan_header.md;
# der Konsumenten-Test prüft Vorlage UND echte Skelett-Ausgabe.
_BAUPLAN_BAUWEISE = (
    "**Vorhandenes — prüfe, ob es taugt:** <Fundstellen in Verweisform oder „keins gefunden“>; "
    "der Bauer nutzt, verbessert oder baut neu und begründet jede dieser Wahlen im Feld `bericht`, "
    "nicht nur den Neubau; ein begründetes „taugt nicht“ geht in die Fund-Triage A–D.\n"
    "**Bauweise vorgegeben (Auftrag/Router):** ja: <welche> | nein\n"
)

# Etappen-Zeile unter Etappen-Ueberschrift `<Klartext-Name> (Kennung)` (Docwacht R16 ordnet sie dem
# Tabellen-Platzhalter `<Klartext-Name> (W-X-1)` zu); je offener Etappe einen solchen Abschnitt anlegen.
_BAUPLAN_ETAPPE = (
    "#### <Klartext-Name> (W-X-1)\n\n"
    "**Passt in eine Sitzung:** <ja/nein, Grund; bei nein Teilung oder Begründung>\n"
)


def _rendere_skelett(doc_typ, titel, stand, header_body,
                     hauptplan=None, uebersicht=None, ticket=None, code_stand="<Code-Stand>",
                     kernziele=None, versuchsobjekt=None):
    """Rendert den Skelett-Text: Konzept, Hauptplan (`bauplan`/`hauptplan`) oder
    Wellen-Bauplan (`wellenbauplan`).

    Reha SYS-SCHLANK-01 E2b (Hans 2026-11-07, „1 A“, Weg A strikt): Hauptplan und
    Wellen-Bauplan tragen wieder die alte Form — Stand-Kopf, Hans-Übersicht mit
    Wellen-Tabelle, Legende, drei Kurzfelder, Ziel-Abnahme-Zeile — aus dem
    Copy-Anker `regeln/vorlage_bauplan_header.md` (Fallback oben); kein ASCII-
    Fallback in der Karte (regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_ziel_karte_beispiele_abnahme_2026-11-15_ticket-1978.md, Vision-Anker).
    Keine Zuordnung Kernziel → Welle (D5, entfällt seit #1328), keine Akte.
    Das Konzept bleibt unverändert.
    """
    if doc_typ == "konzept":
        return (
            f"# KONZEPT — {titel}\n\n"
            f"**Stand:** {stand}\n\n"
            f"{form_punkte_kommentar('konzept')}\n\n"
            "---\n\n"
            f"{_ziel_karte_skelett('konzept')}\n\n"
            "---\n\n"
            "## Vision-Anker\n\n"
            "**In einem Satz:** <was diese Initiative im Kern tut>\n\n"
            "**In Schritten:**\n"
            "1. <erster Schritt>\n"
            "2. <zweiter Schritt>\n"
            "3. <…>\n\n"
            "**Visuelle Karte:**\n"
            f"{_KARTE_PLATZHALTER}\n\n"
            "---\n\n"
            "## Problem\n\n"
            "<Was löst diese Initiative? Welche Lücke / welcher Defekt?>\n\n"
            "## Pattern / mentales Modell\n\n"
            "<Wie denkt man über die Lösung? Welche Bausteine, welche "
            "Verbindungen?>\n\n"
            "## Offene Fragen\n\n"
            "- <Frage 1>\n"
        )
    ticket_kopf = str(ticket) if ticket is not None else "<n>"
    from projekt_einrichten import BAUSYSTEM_REPO
    geltung = (f"**Geltung/Zustand:** siehe [Ticket #{ticket_kopf}]"
               f"(https://github.com/{BAUSYSTEM_REPO}/issues/{ticket_kopf})")
    if uebersicht is not None:
        rueck = f"> ⬆ **Übersicht:** [Übersicht]({uebersicht})\n"
    elif doc_typ == "wellenbauplan":
        rueck = f"> ⬆ **Übersicht:** [Hauptplan]({hauptplan})\n"
    elif ticket is not None:
        from projekt_einrichten import BAUSYSTEM_REPO
        rueck = (f"> ⬆ **Übersicht:** [Ticket #{ticket}]"
                 f"(https://github.com/{BAUSYSTEM_REPO}/issues/{ticket})\n")
    else:
        rueck = "> ⬆ **Übersicht:** [Ticket #<n>](<Ticket-URL>)\n"
    if doc_typ == "wellenbauplan":
        if not kernziele or not versuchsobjekt:
            raise ValueError("Wellen-Geruest braucht gepruefte Kernziele und Versuchsobjekt")
        header_body = (
            "## Hans-Übersicht\n\n**Was die Welle tut:** <1-2 Sätze>\n\n"
            "| Welle | Was sie tut (in einfach) | notwendigkeit | Status |\n"
            "|---|---|---|---|\n"
            "| <Klartext-Name> (W-X-1) | <1 Satz> | muss | 🔜 |\n\n"
            "**Legende:** ✅ erledigt · 🔜 nächste · 📋 offen · ⏸ Park · 🔶 wartet auf Dich · ⭕ Lauf beendet, Ziel nicht erreicht\n\n"
            "**Als Nächstes:** <höchstens 3 kurze Zeilen>\n\n"
            "**Bei Dir:** <je offene Entscheidung eine kurze nummerierte Zeile, ohne feste Zeilenzahl; Entschiedenes nach unten oder in einen ADR>\n\n"
            "**Zuletzt geändert:** <höchstens 3 kurze Zeilen>\n\n"
            "**Ziel-Abnahme:** nicht erhoben · Grund: wird im Hauptplan geführt\n"
        )
        return (rueck + f"> 🧭 **Hauptplan:** [Hauptplan]({hauptplan}) · **Konzept:** keines\n\n"
                f"# BAUPLAN — {titel}\n\n"
                f"**Stand:** {stand} · **Code-Stand:** `{code_stand}` · **Bearbeiter:** <Set-X> · **Ticket:** #{ticket_kopf} · **Hauptplan:** [Hauptplan]({hauptplan}) · {geltung}\n\n"
                f"{header_body}\n\n"
                "---\n\n"
                "## Ziel-Karte\n\n"
                f"**Verweis:** [Ziel-Karte im Hauptplan]({hauptplan}#ziel-karte) · **Kernziele:** {', '.join(kernziele)} · **Versuchsobjekt:** {versuchsobjekt}\n\n"
                "## Vision-Anker\n\n"
                f"**Verweis:** [Vision im Hauptplan]({hauptplan}#vision-anker) · <1-3 Sätze zur Aenderung>\n\n"
                "---\n\n"
                "## EBENE A — Welle-Details (Hans-Sprache)\n\n"
                "### Offene Entscheidungen bei Dir\n\n### Karte der Welle\n\n### Beispiele zur Abnahme\n\n"
                + _BEISPIELE_HINWEIS + "\n"
                "## EBENE B — Tech-Details\n\n### Technik\n\n"
                + _BAUPLAN_BAUWEISE + "\n" + _BAUPLAN_ETAPPE)
    return (
        rueck + "> 🧭 **Konzept:** keines · **Memo:** [M](…)\n\n"
        f"# BAUPLAN — {titel}\n\n"
        f"**Stand:** {stand} · **Code-Stand:** `{code_stand}` · **Bearbeiter:** <Set-X> · **Ticket:** #{ticket_kopf} · **Konzept:** keines · **Memo:** [M](…) · {geltung}\n\n"
        "---\n\n"
        f"{header_body}\n\n"
        "---\n\n"
        f"{_ziel_karte_skelett('bauplan')}\n\n"
        "---\n\n"
        "## Vision-Anker\n\n"
        "**In Schritten:**\n"
        "1. <was geplant ist>\n"
        "2. <…>\n\n"
        "**Visuelle Karte:**\n"
        f"{_KARTE_PLATZHALTER}\n\n"
        "---\n\n"
        "## EBENE A — Welle-Details (Hans-Sprache)\n\n"
        "<Je erledigter Welle eine Ergebnis-Zeile; Karte und Bericht tragen git und der PR-Text.>\n\n"
        "### Karte einer offenen kleinen Welle\n\n**Beispiele zur Abnahme:** <Beispiele; nach Hans' Abnahme darunter die Abnahme-Zeile mit Prüfziffer>\n\n"
        "## EBENE B — Tech-Details\n\n"
        "### Alternativen und Entscheid\n\n<Warum in Hans-Sprache>\n\n"
        f"{_BAUPLAN_BAUWEISE}\n"
        "<Technik zu offenen kleinen Wellen: Dateien/Pfade · Abhängigkeiten · Reißleine · 1-Zeilen-Laiennotiz je Welle. Eigener Abschnitt `## Fremdlösung`.>\n\n"
        f"{_BAUPLAN_ETAPPE}"
    )


SKELETT_DOC_TYPEN = ("konzept", "hauptplan", "bauplan", "wellenbauplan")


def write_skelett(doc_typ, ziel, repo_root, titel=None, stand=None, hauptplan=None,
                  uebersicht=None, ordner_anlegen=False, ticket=None, kernziele=None):
    """Legt eine Skelett-Datei an (Konzept, Design-Dokument oder Wellen-Datei).

    Rückgabe: (exit_code, message). exit_code:
      * 0 = Skelett geschrieben
      * 2 = ungültige Argumente (auch leerer Hauptplan/nicht relativ
            darstellbarer Link, Kernziele fehlen/leer/unbekannt, Hauptplan oder
            Versuchsobjekt nicht lesbar, Hauptplan ohne Ziel-Karte/Z-Kennungen,
            --kernziele bei anderem Doc-Typ) ODER Zieldatei existiert ODER Parent-Ordner
            fehlt (fail-closed — der Autor muss den Ort bewusst wählen)
      * 1 = IO-Fehler beim Schreiben des Ziels
    `repo_root` bleibt für die Aufrufer stehen; das Bauplan-Gerüst liest wieder
    den Copy-Anker `regeln/vorlage_bauplan_header.md` (Fallback oben, Reha E2b).

    Fail-closed umfassend: kein Auto-Mkdir, kein Überschreiben, kein
    stiller Fallback. Alles reist im Rückgabe-Text; der CLI-Wrapper druckt ihn.
    Hauptplan und explizite Übersicht: Dateipfad absolut oder relativ zum CWD,
    nicht zum Zielordner/repo_root. Ausgabe jeweils relativ zur Zieldatei.
    Nur bei Nicht-Teil-Plaenen darf der Hauptplan ein zukünftiger Autor-Platzhalter
    sein. Wellen-Plaene brauchen eine lesbare Ziel-Karte, bekannte --kernziele und
    ein lesbares Versuchsobjekt; sonst Exit 2 vor mkdir/Write. Ein geschriebenes
    Gerüst ist kein Tor-GO und bestätigt nicht die gesamte Hauptplanform.
    Ohne Übersicht: Wellen-Plan → Hauptplan, Hauptplan/Einzelplan → Ticket.
    `ticket=None`: sichtbarer Ticket-Platzhalter mit Info-Zeile statt geratenem Link.
    `ordner_anlegen=True` (nur der Weg `--ticket`/`--name`): der Ticket-Ordner der neuen Tiefe
    entsteht erst mit dem Plan-Papier, nach allen Prüfungen und unmittelbar vor dem Schreiben.
    """
    if doc_typ == "konzept":
        return 2, "Neue Initiativen tragen Ziel, Nicht-Ziel, Alternativen/Entscheid und Abnahme im Hauptplan."
    if doc_typ not in SKELETT_DOC_TYPEN:
        return 2, (f"ungültiger --doc-typ {doc_typ!r} "
                   f"(erwartet: {' | '.join(SKELETT_DOC_TYPEN)}; eine Akte entsteht nicht mehr)")
    if doc_typ == "wellenbauplan" and hauptplan is None:
        return 2, f"{doc_typ} braucht eine ausdrueckliche --hauptplan-Angabe"
    if hauptplan is not None and not hauptplan.strip():
        return 2, "Ungeeigneter --hauptplan: nichtleerer Dateipfad erforderlich"
    ziel_abs = os.path.abspath(ziel)
    if os.path.exists(ziel_abs):
        return 2, f"Zieldatei existiert bereits: {ziel_abs} (fail-closed, kein Überschreiben)"
    parent = os.path.dirname(ziel_abs)
    if parent and not os.path.isdir(parent) and not ordner_anlegen:
        return 2, (f"Parent-Ordner fehlt: {parent} "
                   "(fail-closed, kein Auto-Mkdir — der Autor wählt den Ort bewusst)")
    uebersicht_link = None
    if uebersicht is not None:
        if not uebersicht.strip() or any(c in uebersicht for c in "\r\n\x00()#"):
            return 2, "Ungeeignete --uebersicht: nichtleerer Dateipfad ohne Link-/Zeilentrenner erforderlich"
        uebersicht_abs = os.path.abspath(uebersicht)
        if not os.path.isfile(uebersicht_abs):
            return 2, f"--uebersicht ist keine vorhandene Datei: {uebersicht_abs}"
        try:
            uebersicht_link = os.path.relpath(uebersicht_abs, parent).replace("\\", "/")
        except ValueError as exc:
            return 2, f"--uebersicht nicht relativ zur Zieldatei darstellbar: {exc}"
    if not titel:
        titel = re.sub(r"^(?:BAUPLAN|MEMO|KONZEPT)_", "",
                       os.path.splitext(os.path.basename(ziel_abs))[0]) or "<Initiative>"
    if not stand:
        stand = datetime.date.today().isoformat()
    haupt_link = None
    if hauptplan is not None:
        try:
            haupt_link = os.path.relpath(os.path.abspath(hauptplan), parent).replace("\\", "/")
        except ValueError as exc:
            return 2, f"--hauptplan nicht relativ zur Zieldatei darstellbar: {exc}"
    ziel_ids, versuchsobjekt = None, None
    if doc_typ != "wellenbauplan" and kernziele is not None:
        return 2, "--kernziele nur bei wellenbauplan erlaubt"
    if doc_typ == "wellenbauplan":
        if kernziele is None:
            return 2, "--kernziele fehlt: Kernziele aus dem Hauptplan angeben"
        ziel_ids = list(dict.fromkeys(kennung for kennung in re.split(r"[,\s]+", kernziele)
                                      if kennung))
        if not ziel_ids:
            return 2, "--kernziele leer: mindestens eine Kennung erforderlich"
        try:
            with open(os.path.abspath(hauptplan), encoding="utf-8") as f:
                haupt_text = f.read()
        except (OSError, UnicodeDecodeError) as exc:
            return 2, f"Hauptplan nicht lesbar: {hauptplan}: {exc}"
        block, vorhandene_ids, versuchsobjekt, versuchsobjekte = _hauptplan_zielwerte(haupt_text)
        if block is None:
            return 2, "Hauptplan ohne Ziel-Karte"
        if not vorhandene_ids:
            return 2, "Hauptplan ohne Z-Kennungen"
        unbekannt = [kennung for kennung in ziel_ids if kennung not in vorhandene_ids]
        if unbekannt:
            return 2, (f"unbekannte Kernziele: {', '.join(unbekannt)}; "
                       f"vorhanden: {', '.join(vorhandene_ids)}")
        if len(versuchsobjekte) > 1:
            return 2, f"Versuchsobjekt steht {len(versuchsobjekte)}-mal in der Ziel-Karte"
        if versuchsobjekt is None or not re.fullmatch(_VERSUCHSOBJEKT_WERT_MUSTER, versuchsobjekt):
            return 2, "Versuchsobjekt nicht lesbar im Hauptplan (erwartet SYS-…, I-… oder keins)"
    # Header-Reha SYS-SCHLANK-01 E2b: nur das Bauplan-Skelett lädt den Copy-Anker;
    # Konzept und Wellen-Bauplan tragen keinen Anker-Header (wellenbauplan rendert
    # seinen Header selbst).
    if doc_typ in ("bauplan", "hauptplan"):
        header_body, _ankquelle = _lade_bauplan_header(repo_root)
    else:
        header_body = ""
    # Systemgrenze Git: fehlende Herkunft bleibt sichtbar, niemals geraten.
    code_stand = "<Code-Stand>"
    code_grund = None
    try:
        p = subprocess.run(["git", "rev-parse", "--short=9", "HEAD"], cwd=repo_root,
                           capture_output=True, text=True, encoding="utf-8",
                           stdin=subprocess.DEVNULL, check=False, **verborgen_kwargs())
        if p.returncode == 0 and p.stdout.strip():
            code_stand = p.stdout.strip()
        else:
            code_grund = p.stderr.strip()
    except OSError as exc:
        code_grund = str(exc)
    inhalt = _rendere_skelett(doc_typ, titel, stand, header_body,
                              hauptplan=haupt_link, uebersicht=uebersicht_link, ticket=ticket,
                              code_stand=code_stand, kernziele=ziel_ids,
                              versuchsobjekt=versuchsobjekt)
    try:
        if ordner_anlegen:
            os.makedirs(parent, exist_ok=True)
        with open(ziel_abs, "w", encoding="utf-8", newline="\n") as f:
            f.write(inhalt)
    except OSError as exc:
        return 1, f"Schreib-Fehler an {ziel_abs}: {exc}"
    if hauptplan is not None:
        _docwacht_hauptplan_anzeige(os.path.abspath(hauptplan))
    nachricht = f"Skelett geschrieben: {ziel_abs} ({doc_typ}, stand={stand})"
    if code_stand == "<Code-Stand>":
        nachricht += f"\nCode-Stand nicht ermittelbar ({code_grund}); Platzhalter vor dem Landen ausfüllen"
    if doc_typ in ("bauplan", "hauptplan") and ticket is None and uebersicht is None:
        nachricht += "\nTicket-Link nicht ermittelbar, vor dem Landen eintragen oder --uebersicht angeben"
    return 0, nachricht


def _docwacht_hauptplan_anzeige(hauptplan_abs):
    """SYS-DOCWACHT-01 BW-4: Befunde des genannten Hauptplans auf stderr — reine
    Anzeige (B4 = B), der Exit-Vertrag von write_skelett bleibt unberührt. stderr,
    weil `skelett --json` stdout als JSON-Strom braucht. Lazy-Import: der Wächter
    importiert seinerseits gate_vorflug. Lade-/Lesefehler = eine laute Zeile, kein
    Retry (nur bei Nicht-Teil-Plaenen darf der Hauptplan ein künftiger Autor-Platzhalter sein)."""
    try:
        import docwacht_bauplan_waechter as wd
        with open(hauptplan_abs, encoding="utf-8") as fh:
            text = fh.read()
        zeilen = wd.formatiere_befunde(wd.pruefe_plan(text, hauptplan_abs))
    except Exception as exc:  # noqa: BLE001 — lauter Rückfall, nie ein Exit-Wechsel
        zeilen = [f"[DOCWACHT] ⚠ Hauptplan-Befunde nicht ermittelbar ({hauptplan_abs}): "
                  f"{type(exc).__name__}: {exc} — nur Anzeige entfällt, Exit unverändert"]
    for zeile in zeilen:
        print(zeile, file=sys.stderr)


# ===========================================================================
# CLI
# ===========================================================================
def _print_defects(defects, label):
    if not defects:
        print(f"  🟢 {label}: sauber")
        return 0
    n_block = sum(1 for d in defects if d["severity"] == "block")
    n_info = len(defects) - n_block
    mark = "🔴" if n_block else "🟡"
    print(f"  {mark} {label}: {n_block} block, {n_info} info")
    for d in defects:
        m = "⛔" if d["severity"] == "block" else "ℹ "
        print(f"     {m} [{d['check']}] {d['doc']} — {d['detail']}")
    return 1 if n_block else 0


def run_selftest():
    """Selftest mit Mini-Fixtures — kein Touch an echten Repos/Locks.

    Belegt: (1) die vier Helfer laufen + liefern Listen, (2) die Reuse-Importe
    klappen (hygiene_checks), (3) die Defekt-Klassifikation
    stimmt an konstruierten Fällen. Nutzt ein temporäres git-Repo + Fixture-Docs.
    """
    import tempfile
    import shutil

    ok = [True]

    def _t(label, cond, detail=""):
        mark = "🟢" if cond else "🔴"
        print(f"  {mark} {label}" + (f" — {detail}" if detail else ""))
        if not cond:
            ok[0] = False

    print("gate_vorflug --selftest:")

    # (0) Reuse-Importe klappen?
    try:
        import hygiene_checks as H
        _t("hygiene_checks importierbar",
           hasattr(H, "check_stand_1line") and hasattr(H, "CHECKS")
           and 11 in H.CHECKS and 19 in H.CHECKS)
    except Exception as exc:
        _t("hygiene_checks importierbar", False, f"{type(exc).__name__}: {exc}")

    base = tempfile.mkdtemp(prefix="gate_vorflug_selftest_")
    tmp = os.path.join(base, "work")          # Arbeits-Worktree
    bare = os.path.join(base, "origin.git")   # bare-Remote AUSSERHALB des Worktrees
    os.makedirs(tmp, exist_ok=True)
    try:
        # --- Fixture-Repo aufbauen -----------------------------------------
        def g(*args):
            return _git(list(args), tmp)

        g("init", "-q")
        g("config", "user.email", "selftest@example.com")
        g("config", "user.name", "selftest")
        g("checkout", "-q", "-b", "main")

        # Fixture-Doc-Struktur (neue Tiefe vorhaben/bau-system/<nr>-<name>/ + ein veraltetes Stand-Doc)
        os.makedirs(os.path.join(tmp, "docs", "vorhaben", "bau-system", "1500-selftest"), exist_ok=True)

        # Das "frische" Doc traegt das Datum von HEUTE, nicht ein festes Datum:
        # das feste "2026-06-23" ist nach der 14-Tage-Schwelle
        # (hygiene_checks.STAND_VERALTET_SCHWELLE_DAYS) unweigerlich veraltet —
        # der Test maß ab daem Zeitpunkt sein eigenes Fixture als veraltet und
        # fiel ohne jeden Produktions-Bezug rot. Das veraltete Doc bleibt als
        # Festwert (2020-01-01 ist zu jedem Messzeitpunkt veraltet).
        frisch_datum = datetime.date.today().isoformat()
        frisch_doc = os.path.join(tmp, "docs", "vorhaben", "bau-system", "1500-selftest", "BAUPLAN_Selftest.md")
        with open(frisch_doc, "w", encoding="utf-8") as f:
            f.write(f"# BAUPLAN Selftest\n\n**Stand:** {frisch_datum}\n\nFrischer Bauplan.\n")
        stale_doc = os.path.join(tmp, "docs", "vorhaben", "bau-system", "1500-selftest", "BAUPLAN_Veraltet.md")
        with open(stale_doc, "w", encoding="utf-8") as f:
            f.write("# BAUPLAN Veraltet\n\n**Stand:** 2020-01-01\n\nUralter Bauplan.\n")
        stale_memo = os.path.join(os.path.dirname(stale_doc), "MEMO_Veraltet.md")
        with open(stale_memo, "w", encoding="utf-8") as f:
            f.write("# MEMO Veraltet\n\n**Stand:** 2020-01-01\n\nUraltes Memo.\n")

        g("add", "-A")
        g("commit", "-q", "-m", "fixture: baseline auf main")

        # origin/main simulieren: bare-Remote (AUSSERHALB des Worktrees, sonst wird
        # er als tracked subdir mit-committet und der Push schlägt fehl) + push.
        _git(["init", "--bare", "-q", bare], base)
        g("remote", "add", "origin", bare)
        g("push", "-q", "origin", "main")

        # (a) check_frisch — frisch (HEAD == origin/main) → sauber
        d_frisch_clean = check_frisch(tmp)
        _t("check_frisch sauber bei HEAD==origin/main",
           all(x["severity"] != "block" for x in d_frisch_clean),
           f"{len(d_frisch_clean)} Defekt(e)")

        # Branch mit eigenem Commit (ahead, nicht behind) → immer noch sauber
        g("checkout", "-q", "-b", "feature")
        with open(frisch_doc, "a", encoding="utf-8") as f:
            f.write("\nFeature-Zeile.\n")
        g("add", "-A")
        g("commit", "-q", "-m", "feature: bauplan nachgezogen")
        d_frisch_ahead = check_frisch(tmp)
        _t("check_frisch sauber bei ahead-only",
           all(x["severity"] != "block" for x in d_frisch_ahead),
           f"{len(d_frisch_ahead)} Defekt(e)")

        # main voranschieben → feature ist jetzt behind → block
        g("checkout", "-q", "main")
        with open(stale_doc, "a", encoding="utf-8") as f:
            f.write("\nNeuer main-Commit.\n")
        g("add", "-A")
        g("commit", "-q", "-m", "main: vorgeschoben")
        g("push", "-q", "origin", "main")
        g("checkout", "-q", "feature")
        d_frisch_behind = check_frisch(tmp)
        _t("check_frisch block bei divergent/behind",
           any(x["severity"] == "block" and x["check"] == "frisch" for x in d_frisch_behind),
           f"{[x['detail'][:40] for x in d_frisch_behind]}")

        # (b) check_inbox: nach session_bausteine.py verschoben (W-ABBAU-3 E6).

        # (c) check_sauber — veraltetes Stand-Doc → block; frisches → kein Stand-block
        d_sauber_stale = check_sauber(stale_memo, tmp)
        _t("check_sauber block bei veraltetem Stand",
           any(d["check"] == "sauber:stand" and d["severity"] == "block"
               for d in d_sauber_stale),
            f"{[d['check'] for d in d_sauber_stale]}")
        _t("check_sauber kein Stand-block bei altem Plan",
           not any(d["check"] == "sauber:stand" and d["severity"] == "block"
                   for d in check_sauber(stale_doc, tmp)))
        d_sauber_fresh = check_sauber(frisch_doc, tmp)
        _t("check_sauber kein Stand-block bei frischem Doc",
           not any(d["check"] == "sauber:stand" and d["severity"] == "block"
                   for d in d_sauber_fresh),
           f"{[d['check'] for d in d_sauber_fresh]}")

        # (d) check_nachgezogen — feature hat den Bauplan committed → sauber
        d_nach_clean = check_nachgezogen(
            "W-Selftest-1", "feature",
            [os.path.join(tmp, "docs", "vorhaben", "bau-system", "1500-selftest", "BAUPLAN_Selftest.md")], tmp)
        _t("check_nachgezogen sauber bei committed Bauplan",
           not any(d["severity"] == "block" for d in d_nach_clean),
           f"{[(d['severity'], d['detail'][:30]) for d in d_nach_clean]}")

        # Bauplan, der NICHT in der Range angefasst wurde → block
        # BAUPLAN_Veraltet wurde nur auf main angefasst (vor MB), nicht auf feature.
        d_nach_block = check_nachgezogen(
            "W-Selftest-2", "feature",
            [os.path.join(tmp, "docs", "vorhaben", "bau-system", "1500-selftest", "BAUPLAN_Veraltet.md")], tmp)
        _t("check_nachgezogen block bei un-nachgezogenem Bauplan",
           any(d["severity"] == "block" and d["check"] == "nachgezogen"
               for d in d_nach_block),
           f"{[(d['severity'], d['detail'][:40]) for d in d_nach_block]}")

        # Branch existiert nicht → info (nicht block)
        d_nach_nobranch = check_nachgezogen(
            "W-Selftest-3", "welle/set-z/nonexistent",
            [os.path.join(tmp, "docs", "vorhaben", "bau-system", "1500-selftest", "BAUPLAN_Selftest.md")], tmp)
        _t("check_nachgezogen info (nicht block) bei fehlendem Branch",
           all(d["severity"] != "block" for d in d_nach_nobranch),
           f"{[(d['severity']) for d in d_nach_nobranch]}")

        # claimed_plan_docs ohne BAUPLAN → info
        d_nach_noplan = check_nachgezogen(
            "W-Selftest-4", "feature",
            [os.path.join(tmp, "plan", "protokolle", "PROT_x.md")], tmp)
        _t("check_nachgezogen info bei claimed_plan_docs ohne BAUPLAN",
           all(d["severity"] != "block" for d in d_nach_noplan))

        # (d2) W-GV-2 Claim-Anker (#3): Range ab Anker statt loser MB ----------
        bp_self = os.path.join(tmp, "docs", "vorhaben", "bau-system", "1500-selftest", "BAUPLAN_Selftest.md")
        base_sha = _git(["rev-parse", "feature~1"], tmp)[1]   # Vorfahr von feature
        main_adv_sha = _git(["rev-parse", "main"], tmp)[1]    # NICHT Vorfahr von feature
        d_anc_ok = check_nachgezogen("W-Anchor-1", "feature", [bp_self], tmp,
                                     claim_base_sha=base_sha)
        _t("check_nachgezogen Anker (Vorfahr) → kein block",
           not any(d["severity"] == "block" for d in d_anc_ok),
           f"{[(d['severity'], d.get('code')) for d in d_anc_ok]}")
        d_anc_bad = check_nachgezogen("W-Anchor-2", "feature", [bp_self], tmp,
                                      claim_base_sha=main_adv_sha)
        _t("check_nachgezogen Anker kein-Vorfahr → block (anchor_invalid)",
           any(d["severity"] == "block" and d.get("code") == "anchor_invalid"
               for d in d_anc_bad),
           f"{[(d['severity'], d.get('code')) for d in d_anc_bad]}")
        d_anc_missing = check_nachgezogen("W-Anchor-3", "feature", [bp_self], tmp,
                                          claim_base_sha=None, anchor_legacy=False)
        _t("check_nachgezogen neues Schema ohne Anker → block (anchor_missing)",
           any(d["severity"] == "block" and d.get("code") == "anchor_missing"
               for d in d_anc_missing),
           f"{[(d['severity'], d.get('code')) for d in d_anc_missing]}")
        d_anc_legacy = check_nachgezogen("W-Anchor-4", "feature", [bp_self], tmp,
                                         claim_base_sha=None, anchor_legacy=True)
        _t("check_nachgezogen Legacy → MB-Rückfall + info (kein block)",
           not any(d["severity"] == "block" for d in d_anc_legacy)
           and any(d.get("code") == "anchor_legacy_fallback" for d in d_anc_legacy),
           f"{[(d['severity'], d.get('code')) for d in d_anc_legacy]}")
        anc = compute_claim_anchor(tmp, "feature")
        feat_tip = _git(["rev-parse", "feature"], tmp)[1]
        _t("compute_claim_anchor liefert Branch-Spitze bei existierendem Branch",
           anc == feat_tip, f"anc={anc} tip={feat_tip}")

        # (d3) W-GV-3 Backstop-Modus (require_code_files) ----------------------
        # Neuer Branch vom baseline (= feature~1): EIN Commit, der NUR Code anfasst,
        # KEINEN Bauplan → der „gebaut, Bauplan nie nachgezogen"-Zielfall.
        g("checkout", "-q", "feature~1")               # detached HEAD am baseline
        g("checkout", "-q", "-b", "feature_bs")
        os.makedirs(os.path.join(tmp, "scripts"), exist_ok=True)
        code_file = os.path.join(tmp, "scripts", "feature_code.py")
        with open(code_file, "w", encoding="utf-8") as f:
            f.write("# gebauter Code, Bauplan NICHT nachgezogen\nx = 1\n")
        g("add", "-A")
        g("commit", "-q", "-m", "feature_bs: code gebaut, kein bauplan")
        bp_veraltet = os.path.join(tmp, "docs", "vorhaben", "bau-system", "1500-selftest", "BAUPLAN_Veraltet.md")
        # Code committet + Bauplan untouched + require_code_files=[code] → block
        d_bs_block = check_nachgezogen("W-BS-1", "feature_bs", [bp_veraltet], tmp,
                                       claim_base_sha=base_sha,
                                       require_code_files=[code_file])
        _t("Backstop: Code committet + Bauplan untouched → block (nicht_nachgezogen)",
           any(d["severity"] == "block" and d.get("code") == "nicht_nachgezogen"
               for d in d_bs_block),
           f"{[(d['severity'], d.get('code')) for d in d_bs_block]}")
        # Bauplan untouched + KEIN passendes Code-File committet → info (kein block)
        d_bs_nocode = check_nachgezogen("W-BS-2", "feature_bs", [bp_veraltet], tmp,
                                        claim_base_sha=base_sha,
                                        require_code_files=[os.path.join(tmp, "scripts",
                                                                         "nicht_gebaut.py")])
        _t("Backstop: kein Code-Commit → info backstop_kein_code (kein block)",
           not any(d["severity"] == "block" for d in d_bs_nocode)
           and any(d.get("code") == "backstop_kein_code" for d in d_bs_nocode),
           f"{[(d['severity'], d.get('code')) for d in d_bs_nocode]}")
        # Leere require_code_files → kein Code findbar → info (kein block, bewusst, Auflage ①)
        d_bs_empty = check_nachgezogen("W-BS-3", "feature_bs", [bp_veraltet], tmp,
                                       claim_base_sha=base_sha, require_code_files=[])
        _t("Backstop: leere claimed_files → info, kein still-Hammer (Codex-Auflage ①)",
           not any(d["severity"] == "block" for d in d_bs_empty),
           f"{[(d['severity'], d.get('code')) for d in d_bs_empty]}")
        # Regression: require_code_files=None (Merge-Modus) → block (W-GV-2 byte-identisch)
        d_bs_merge = check_nachgezogen("W-BS-4", "feature_bs", [bp_veraltet], tmp,
                                       claim_base_sha=base_sha, require_code_files=None)
        _t("Backstop-Regression: None=Merge-Modus → block (W-GV-2 unverändert)",
           any(d["severity"] == "block" and d.get("code") == "nicht_nachgezogen"
               for d in d_bs_merge),
           f"{[(d['severity'], d.get('code')) for d in d_bs_merge]}")

        # (d4) _map_into_repo — Konventions-fest: das KS-Hauptordner-Praefix wird
        # gestrippt + an repo_root geankert; relative Pfade unveraendert.
        # Schliesst den stillen false-negative bei absolut notierten claimed-Pfaden.
        # W-ZIELBILD-ORT-4-SELFTEST-1 (R3): das Praefix kommt aus dem JE LAUF
        # gefundenen Bau-System-Root (`wurzeln.DEFAULT_MAIN_ROOT` ist genau dieser
        # Ort — `_KS_WORKTREE_PREFIX_RE` wird daraus gebaut). Ein festes
        # Literal war nur am alten Ort zufaellig gruen: an einem zweiten
        # Ort strippt der Erkenner nur den dortigen Root, das Literal bliebe
        # ungestrippt und `git log -- <pathspec>` liefe wieder ins Leere.
        # Praefix = dieselbe Ableitung wie `worktree_prefix_re` (Ort-Einstellung, sonst Lage).
        _ks_root = (wurzeln.systemorte(env={k: v for k, v in os.environ.items()
                                           if k == "KS_SYSTEM_ORT"}).hauptordner)
        _x = f"{wurzeln.REL_VORHABEN}/bau-system/1500-x/X.md"
        _t("_map_into_repo strippt Hauptordner-Praefix",
           _map_into_repo(f"{_ks_root}/{_x}", tmp) == _x,
           _map_into_repo(f"{_ks_root}/{_x}", tmp))
        _t("_map_into_repo laesst repo-relativen Pfad unveraendert",
           _map_into_repo(_x, tmp) == _x, _map_into_repo(_x, tmp))
        # Wirk-Test: absolut Hauptordner-notierte claimed_files greifen jetzt am Backstop
        # (vorher ../01_Agent/... → git log leer → stiller Durchlass). Der Pfad trägt
        # DENSELBEN gefundenen Root wie der Erkenner und wird auf den committeten
        # Fixture-Pfad `scripts/feature_code.py` abgebildet.
        d_bs_abs = check_nachgezogen("W-BS-5", "feature_bs", [bp_veraltet], tmp,
                                     claim_base_sha=base_sha,
                                     require_code_files=[f"{_ks_root}/scripts/feature_code.py"])
        _t("Backstop greift bei absolut Hauptordner-notiertem claimed_files (kein false-neg)",
           any(d["severity"] == "block" and d.get("code") == "nicht_nachgezogen"
               for d in d_bs_abs),
           f"{[(d['severity'], d.get('code')) for d in d_bs_abs]}")
        g("checkout", "-q", "feature")                 # zurück auf feature

    finally:
        # Aufräumen. Windows hält git-Pack-File-Handles offen → rmtree mit onerror-
        # Retry (chmod +w) statt still ignore_errors; bleibt doch was liegen, EINE
        # sichtbare Zeile statt stiller Leftover (Codex-Auflage W-GV-0 #10 / Audit).
        def _onerror(func, path, _exc):
            try:
                os.chmod(path, 0o700)
                func(path)
            except Exception:
                pass
        shutil.rmtree(base, onerror=_onerror)
        if os.path.isdir(base):
            print(f"  ℹ Selftest-Leftover (Windows-git-Handles offen): {base}")

    print("  " + ("🟢 SELFTEST OK" if ok[0] else "🔴 SELFTEST FAILED"))
    return 0 if ok[0] else 1


# Plan-Datei-Präfix je Skelett-Typ für den Weg `--ticket`/`--name` (Namensform: papier_pfade.KANON_NAMENSFORM).
_SKELETT_DATEI_PRAEFIX = {"konzept": "KONZEPT", "hauptplan": "BAUPLAN", "bauplan": "BAUPLAN",
                          "wellenbauplan": "BAUPLAN"}


def ziel_aus_ticket(doc_typ, nr, name, repo_root, marken):
    """Zielpfad (absolut) des Plans aus Ticket-Nummer, Name und Marken über `papier_pfade.plan_pfad`
    (die EINE Bereichswahl: Marke `projekt:<x>` -> Bereich <x>, bei `ks-bau`
    über `papier_pfade.PROJEKT_BEREICH` -> `bau-system`; ohne Projekt-Marke ebenfalls `bau-system`).
    Der Plan ist ein Papier: Basis ist `wurzeln.papier_basis` (KS_PAPIER_ROOT, sonst `repo_root`).
    Ungültige Angaben: ValueError (der Aufrufer meldet Exit 2). Legt nichts an."""
    import papier_pfade
    datei = f"{_SKELETT_DATEI_PRAEFIX[doc_typ]}_{name}.md"
    papier = wurzeln.papier_basis(workspace_root=os.path.abspath(repo_root))
    return os.path.normpath(os.path.join(papier, *papier_pfade.plan_pfad(nr, name, datei, marken).split("/")))


def _ticket_marken(nr, marken_json):
    """Marken des Tickets: `--marken-json` (Test-Naht, ohne Netz) oder die vorhandene Lese-Funktion
    `ticket_sitzung._ticket_projekt` (einziger gh-Weg; Fehler enden dort laut mit Abbruch)."""
    if marken_json is not None:
        marken = json.loads(marken_json)
        if not isinstance(marken, list) or not all(isinstance(m, str) for m in marken):
            raise ValueError("--marken-json muss eine JSON-Liste von Zeichenketten sein")
        return marken
    import ticket_sitzung
    projekt = ticket_sitzung._ticket_projekt(str(nr))
    return [ticket_sitzung.MARKE_PROJEKT + projekt] if projekt else []


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="gate_vorflug — objektive Plan-Start-Preflight-Helfer "
                    "(SYS-PREFLIGHT-01 W-GV-0). Verdrahtet NICHTS — nur Prüfung.")
    ap.add_argument("--selftest", action="store_true",
                    help="Mini-Fixture-Selftest (kein Touch an echten Repos/Locks)")
    ap.add_argument("--repo-root", default=None,
                    help="Repo-Wurzel (Default: Arbeitsbaum aus wurzeln.arbeitsbaum)")
    ap.add_argument("--main-root", default=MAIN_ROOT_DEFAULT,
                    help=f"Hauptordner (Default: {MAIN_ROOT_DEFAULT})")
    ap.add_argument("--json", action="store_true", help="Alle Defekte als JSON ausgeben")

    sub = ap.add_subparsers(dest="cmd")

    p_frisch = sub.add_parser("frisch", help="check_frisch über einen Worktree")
    p_frisch.add_argument("--worktree", default=None,
                          help="Default: --repo-root")

    p_sauber = sub.add_parser("sauber", help="check_sauber über ein Doc")
    p_sauber.add_argument("--doc", required=True)

    p_nach = sub.add_parser("nachgezogen", help="check_nachgezogen über eine Welle")
    p_nach.add_argument("--welle-id", required=True)
    p_nach.add_argument("--branch", required=True)
    p_nach.add_argument("--plan-doc", action="append", default=[],
                        help="Bauplan-Pfad (mehrfach)")
    p_nach.add_argument("--claim-base-sha", default=None,
                        help="Claim-Start-Anker (W-GV-2 #3); ohne = Legacy/MB-Rückfall")
    p_nach.add_argument("--anchor-strict", action="store_true",
                        help="fehlender Anker = block statt MB-Rückfall (neues Schema)")

    # skelett: SYS-SKILL-SKRIPT-01 W4b — Konzept-/Bauplan-Vorlage anlegen.
    # Bewusst schreibend, fail-closed (Exit 2 bei existierender Datei / fehlendem
    # Parent / ungültigem --doc-typ; Exit 1 bei IO-Störung). Karten-Regel siehe
    # regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_ziel_karte_beispiele_abnahme_2026-11-15_ticket-1978.md.
    p_skel = sub.add_parser("skelett",
                            help="Bauplan-Skelett anlegen; neue Konzepte werden abgelehnt")
    p_skel.add_argument("--doc-typ", required=True,
                        choices=list(SKELETT_DOC_TYPEN),
                        help="konzept wird abgelehnt; bauplan ist Alias fuer hauptplan (Design-Dokument); "
                             "wellenbauplan (Wellen-Datei) braucht --hauptplan und --kernziele")
    p_skel.add_argument("--hauptplan", default=None,
                         help="Dateipfad des Hauptplans: relativ zum CWD (auch ein Dateiname) oder absolut, "
                              "nicht zu --ziel/--repo-root; Link wird relativ zur Zieldatei ausgegeben. "
                              "Leer/nicht relativ darstellbar: Exit 2 vor Write. Nur bei Nicht-Teil-Plaenen "
                              "darf er ein zukünftiger Autor-Platzhalter sein; beim Wellenplan vorhandene "
                              "Datei mit Ziel-Karte und lesbarem Versuchsobjekt erforderlich. Kein Tor-GO")
    p_skel.add_argument("--kernziele", default=None,
                        help='Pflicht nur bei wellenbauplan: Kennungen aus dem Hauptplan, z. B. "Z1, Z3"; '
                             "Komma oder Leerraum trennt, doppelte einmal in Eingabe-Reihenfolge. "
                             "Fehlend/leer/unbekannt oder anderer Doc-Typ: Exit 2 vor Write")
    p_skel.add_argument("--uebersicht", default=None,
                        help="Echte Übersichts-Datei, Quelle ist der Aufrufer: relativ zum CWD (auch ein Dateiname) "
                             "oder absolut, nicht zu --ziel/--repo-root; Link relativ zur Zieldatei. "
                              "Standard: Link auf Hauptplan bzw. Ticket. "
                             "Angegeben, aber leer/keine Datei oder mit Link-/Zeilentrenner: "
                             "Usage/Exit 2 vor Write, kein Ersatz-Link")
    p_skel.add_argument("--ziel", default=None,
                        help="Zieldatei (Pfad); alternativ --ticket/--name (genau eines von beiden)")
    p_skel.add_argument("--ticket", default=None,
                        help=f"Ticket-Nummer: Ziel = {wurzeln.REL_VORHABEN}/<bereich>/<nr>-<name>/<BAUPLAN|KONZEPT>_<name>.md "
                             "über papier_pfade.plan_pfad; Bereich aus der Marke projekt:<x> des Tickets, "
                             "sonst bau-system; der Ticket-Ordner entsteht erst mit dem Papier")
    p_skel.add_argument("--name", default=None, help="Kurzname des Plans (mit --ticket)")
    p_skel.add_argument("--marken-json", default=None,
                        help='Test-Naht ohne Netz: Marken des Tickets als JSON-Liste, z. B. ["projekt:po"]; '
                             "ohne Angabe liest ticket_sitzung die Marken des Tickets")
    p_skel.add_argument("--titel", default=None,
                        help="Doc-Titel (Default: Basename der Zieldatei ohne .md)")
    p_skel.add_argument("--stand", default=None,
                        help="Stand-Datum YYYY-MM-DD (Default: heute)")

    args = ap.parse_args(argv)

    if args.selftest:
        return run_selftest()

    if not args.cmd:
        ap.print_help()
        return 0

    if args.repo_root is None:
        args.repo_root = wurzeln.arbeitsbaum()

    if args.cmd == "frisch":
        defects = check_frisch(args.worktree or args.repo_root)
    elif args.cmd == "sauber":
        defects = check_sauber(args.doc, args.repo_root)
    elif args.cmd == "nachgezogen":
        defects = check_nachgezogen(args.welle_id, args.branch, args.plan_doc, args.repo_root,
                                    claim_base_sha=args.claim_base_sha,
                                    anchor_legacy=not args.anchor_strict)
    elif args.cmd == "skelett":
        # skelett hat einen EIGENEN Exit-Vertrag (0/1/2), NICHT den Aggregat-
        # Vertrag der Defekt-Helfer (0/1). --json ist bei skelett kein Defekt-
        # JSON; die Nachricht wird stattdessen als schlichter Text gemeldet.
        mit_ziel = args.ziel is not None
        mit_ticket = args.ticket is not None or args.name is not None
        if (mit_ziel == mit_ticket or (mit_ticket and (args.ticket is None or args.name is None))
                or (args.marken_json is not None and args.ticket is None)):
            print("  🔴 skelett: genau eines von --ziel ODER --ticket mit --name angeben "
                  "(--marken-json nur mit --ticket)", file=sys.stderr)
            return 2
        ziel, ordner_anlegen = args.ziel, False
        if args.ticket is not None:
            try:
                ziel = ziel_aus_ticket(args.doc_typ, args.ticket, args.name, args.repo_root,
                                       _ticket_marken(args.ticket, args.marken_json))
            except (ValueError, KeyError) as exc:
                print(f"  🔴 skelett: {exc}", file=sys.stderr)
                return 2
            ordner_anlegen = True
        rc_s, msg = write_skelett(args.doc_typ, ziel, args.repo_root,
                                  titel=args.titel, stand=args.stand, hauptplan=args.hauptplan,
                                  uebersicht=args.uebersicht, ordner_anlegen=ordner_anlegen,
                                  ticket=args.ticket, kernziele=args.kernziele)
        if args.json:
            print(json.dumps({"cmd": "skelett", "exit": rc_s, "message": msg},
                             ensure_ascii=False, indent=2))
        else:
            mark = "🟢" if rc_s == 0 else "🔴"
            print(f"  {mark} skelett: {msg}")
        return rc_s
    else:  # pragma: no cover
        ap.print_help()
        return 0

    if args.json:
        print(json.dumps(defects, ensure_ascii=False, indent=2))
        rc = 1 if any(d["severity"] == "block" for d in defects) else 0
    else:
        rc = _print_defects(defects, args.cmd)
    return rc


if __name__ == "__main__":
    sys.exit(main())
