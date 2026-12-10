#!/usr/bin/env python3
"""SYS-NEUTRAL-01 W-NEU-3 - Harness-neutraler Git-pre-commit-Backstop (Stufe 3).

Zweiter Scanner neben secret_scan.py (Job `ks-gate` im Pull-Request; der fruehere lokale Haken
scripts/githooks/pre-commit liegt seit W-ABBAU-11 im Archiv). Prueft die
ZUM COMMIT gestagten Dateien auf ein Schutzziel mit Git-Spur, auf dem isolierten Kern
scripts/hooks/checks/secret.py - EIN Kern fuer Claude-Hook UND Backstop:

  Secret-Datei (fail-OPEN): gestagter Pfad ist .env / *.key / ein Schluessel-Ort -> block.
     Nutzt checks.secret._is_secret (pfad-/basename-basiert).
     Ergaenzt secret_scan.py (das nur INHALTE prueft) um die Datei-NAME-Luecke; kein Doppel.

SET-BLIND: urteilt ueber den Pfad, nicht ueber "wer" - kein actor/set noetig, nichts zu faelschen.
GESTRICHEN (W-NEU-3, B1): keine Hauptordner-Segment-Pruefung - am Commit-Backstop wirkungslos
  (im Set-Worktree No-op, im Haupt-Worktree Block-all). Mainfolder-Neutralitaet -> W-NEU-4/-5.
GESTRICHEN (W-SPERRABRISS-E3B1): der Persona-Teil (Header-/Cut-/Loeschungs-Schutz auf prompts/*.md).

ZUSAETZLICH (W-KERNUMBAU-5): Kern-Budget-Waechter auf AGENTS.md - Sperrklinke (kein Wachstum
ueber den kleinsten main-Stand) + feste Obergrenze 32 768 Byte + Zeilenlaenge 500 Zeichen.
Kern: scripts/hooks/checks/kern_budget.py (Werte + Quellen im Modul-Docstring). Laeuft NUR,
wenn der Commit AGENTS.md beruehrt; sonst kein git-log-Aufwand.

Guardrail, kein Tresor: 'git commit --no-verify' umgeht ihn (und secret_scan) bewusst; der
Server-Job ks-gate (.github/workflows/ks-gate-push.yml) faengt denselben Stand in CI.

FAILURE-POLICY-LANDKARTE (Design §8, keine Pauschal-Policy):
  - Secret-Kern nicht ladbar -> fail-OPEN (laut auf stderr warnen, NICHT blocken).
  - Staging-Enumeration schlaegt fehl (git kaputt) -> fail-CLOSED (block): die Secret-Pruefung
    kann ohne die Datei-Liste nicht garantieren -> im Zweifel sperren (wie secret_scan.py).
  - Kern-Budget-Kern nicht ladbar / keine main-Basis / Index-Stand unlesbar -> Meldung statt
    Block (warn): der Bauplan gibt fuer diese Infrastruktur-Luecken keine Vorgabe her; nur ein
    GEMESSENER Budget-Verstoss blockt.
"""
import os
import subprocess
import sys

# checks/-Paket liegt unter scripts/hooks/ - fuer 'from checks.X' auf den Pfad legen.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "hooks"))

# --- Secret-Kern: GUARDED (fail-open-Doktrin). Ladefehler -> Secret-Datei-Pruefung AUS + Warnung. ---
try:
    from checks.secret import _is_secret
    _SECRET_ERR = None
except Exception as _serr:  # noqa: BLE001
    _SECRET_ERR = _serr
    _is_secret = None

# --- Kern-Budget (W-KERNUMBAU-5): GUARDED (Meldung statt Block bei Ladefehler). ---
try:
    from checks.kern_budget import pruefe as _kern_budget_pruefe
    _KERN_BUDGET_ERR = None
except Exception as _kerr:  # noqa: BLE001
    _KERN_BUDGET_ERR = _kerr
    _kern_budget_pruefe = None


def _run(args):
    return subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace")


def _parse_name_status(out):
    """--name-status -z parsen -> Liste (code, old_path|None, path). R/C fuehren zwei Pfade."""
    toks = out.split("\0")
    entries = []
    i, n = 0, len(toks)
    while i < n:
        st = toks[i]
        if st == "":
            i += 1
            continue
        code = st[0]
        if code in ("R", "C"):  # Rename/Copy: <status>\0<old>\0<new>
            entries.append((code, toks[i + 1], toks[i + 2]))
            i += 3
        else:                    # A/M/D/T ...: <status>\0<path>
            entries.append((code, None, toks[i + 1]))
            i += 2
    return entries


def staged_entries():
    """Gestagte Aenderungen inkl. D (Loeschung) und R (Umbenennung) - NICHT --diff-filter=ACM,
    das wuerde eine geloeschte Datei unsichtbar machen (Codex-Blocker)."""
    r = _run(["git", "diff", "--cached", "--name-status", "-M", "-z"])
    if r.returncode != 0:
        raise RuntimeError("git diff --cached fehlgeschlagen: %s" % r.stderr)
    return _parse_name_status(r.stdout)


def scan(entries=None):
    """Returns Liste (severity, kind, path, reason); severity in {'block','warn'}.

    `entries` kommt aus staged_entries(); ohne Argument wird es selbst erhoben (Test-Vertrag).
    """
    findings = []
    secret_warned = False
    for code, old, path in (staged_entries() if entries is None else entries):
        # Secret-DATEI (fail-open). Loeschung einer Secret-Datei ist harmlos -> D ueberspringen.
        if code != "D":
            if _SECRET_ERR is not None:
                if not secret_warned:
                    findings.append(("warn", "secret", path,
                                     "Secret-Kern (checks/secret) nicht ladbar (%s) "
                                     "-> Secret-Datei-Pruefung AUS (fail-open)." % _SECRET_ERR))
                    secret_warned = True
            elif _is_secret(path):
                findings.append(("block", "secret", path,
                                 "Geheimnis-Datei (.env / *.key / Schluessel-Ort) im Commit "
                                 "-> blockiert (P0 'Keine Secrets committen')."))
    return findings


def _repo_root():
    r = _run(["git", "rev-parse", "--show-toplevel"])
    return r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else None


def budget_findings(entries, nachricht=None):
    """Kern-Budget-Waechter (W-KERNUMBAU-5) - NUR wenn der Commit AGENTS.md beruehrt."""
    betroffen = [e for e in entries if e[2] == "AGENTS.md"]
    if not betroffen:
        wegbenannt = [e for e in entries if e[1] == "AGENTS.md"]
        if wegbenannt:
            return [("warn", "kern_budget", "AGENTS.md",
                     "AGENTS.md wird umbenannt/entfernt -> Budget-Pruefung uebersprungen "
                     "(kein Mess-Stand).")]
        return []
    if all(code == "D" for code, _old, _path in betroffen):
        return [("warn", "kern_budget", "AGENTS.md",
                 "AGENTS.md wird in diesem Commit geloescht -> Budget-Pruefung uebersprungen "
                 "(kein Mess-Stand).")]
    if _KERN_BUDGET_ERR is not None:
        return [("warn", "kern_budget", "AGENTS.md",
                 "Kern-Budget-Kern (checks/kern_budget) nicht ladbar (%s) -> "
                 "Budget-Pruefung AUS (Meldung statt Block)." % _KERN_BUDGET_ERR)]
    repo = _repo_root()
    if repo is None:
        return [("warn", "kern_budget", "AGENTS.md",
                 "Repo-Wurzel nicht ermittelbar -> Budget-Pruefung uebersprungen "
                 "(Meldung statt Block).")]
    try:
        findings, hinweise = _kern_budget_pruefe(repo, nachricht=nachricht)
    except Exception as exc:  # noqa: BLE001
        return [("warn", "kern_budget", "AGENTS.md",
                 "Budget-Pruefung fehlgeschlagen (%s) -> kein Block (Meldung statt Block)." % exc)]
    for h in hinweise:
        sys.stderr.write("ks-gate INFO [kern_budget] %s\n" % h)
    return findings


def _nachricht_aus_argv(argv):
    """CI: `--msg-bereich <base>..<head>` -> alle Commit-Nachrichten des PR-Bereichs (fuer die
    Freigabe-Zeile `Kern-Budget-Go:`). Ohne Argument: None. Unlesbarer Bereich -> Warnung
    (die Freigabe zaehlt dann nicht = strenger Ausgang, nie stilles Durchlassen)."""
    if "--msg-bereich" not in argv:
        return None
    i = argv.index("--msg-bereich")
    if i + 1 >= len(argv) or _KERN_BUDGET_ERR is not None:
        sys.stderr.write("ks-gate WARN [kern_budget] --msg-bereich ohne Bereich oder "
                         "Budget-Kern nicht ladbar -> Freigabe-Zeile wird nicht gelesen.\n")
        return None
    repo = _repo_root()
    try:
        from checks.kern_budget import nachrichten_bereich
        return nachrichten_bereich(repo, argv[i + 1])
    except Exception as exc:  # noqa: BLE001
        sys.stderr.write("ks-gate WARN [kern_budget] Commit-Nachrichten des Bereichs nicht "
                         "lesbar (%s) -> Freigabe-Zeile wird nicht gelesen.\n" % exc)
        return None


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        entries = staged_entries()
        findings = scan(entries)
    except Exception as exc:  # fail-closed: die Secret-Pruefung braucht die Datei-Liste
        sys.stderr.write("ks-gate: interner Fehler bei der Staging-Analyse "
                         "-> Commit blockiert (fail-closed, P0 Secret-Schutz).\n%s\n" % exc)
        return 1
    findings.extend(budget_findings(entries, _nachricht_aus_argv(argv)))
    warns = [f for f in findings if f[0] == "warn"]
    blocks = [f for f in findings if f[0] == "block"]
    for _, kind, path, reason in warns:
        sys.stderr.write("ks-gate WARN [%s] %s: %s\n" % (kind, path, reason))
    if blocks:
        sys.stderr.write("\nks-gate: Commit BLOCKIERT (harness-neutraler Backstop):\n")
        for _, kind, path, reason in blocks:
            sys.stderr.write("  [%s] %s\n    %s\n" % (kind, path, reason))
        sys.stderr.write("\nBewusst noetig? -> 'git commit --no-verify' "
                         "(umgeht ALLE pre-commit-Checks, auch den Secret-Scan).\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())