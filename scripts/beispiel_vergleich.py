#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Beispiel-Vergleich vor Publish — der lesende Abgleich der Abnahme-Beispiele an
EINER Stelle (SYS-SCHLANK-01 W-ABBAU-3 E7; Bauplan
archivierter Bauplan SYS-SCHLANK-01_W-ABBAU-3).

Die Prüfung wohnte bisher in `welle_abschluss_engine.py`. Sie zieht hierher, damit
der Ticket-Weg (`ticket_sitzung.py`) sie ohne den alten Abschluss ruft;
`welle_abschluss_engine.py` holt die Namen per Rueck-Import von hier
(Schnitt-Regel 1) und reicht seine Board-Notiz als Argument `alte_notiz` herein.

ZIRKEL-FREI: importiert `welle_abschluss_engine` nicht; `gate_vorflug` lazy.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys

_KS_SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if _KS_SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _KS_SCRIPTS_DIR)
import lastsicht  # noqa: E402  (W-TESTGATE-LASTSICHT-1: Prozessstart-Zaehlstelle, gleicher Ordner)


def _beispiele_git(worktree, argv, *, eingabe=None):
    """Lesender Git-Aufruf in Bytes; optionales stdin für Revisions-/Pfadlisten."""
    proc = lastsicht.run(subprocess.Popen, ["git", "-C", worktree, *argv], capture_output=True,
                          input=eingabe)
    if proc.returncode != 0:
        raise ValueError("git %s: Exit %s: %s" % (
            " ".join(argv), proc.returncode,
            proc.stderr.decode("utf-8", errors="strict").strip()))
    return proc.stdout


def _beispiele_papier_commits(worktree, base_sha, pfad):
    """Pfadbegrenzte volle OIDs, auch bei gelöschtem Papier.

    Git rev-list --stdin liest nach '--' Pfade, auch nicht mehr vorhandene.
    Optionen bleiben im argv prüfbar; Pfade werden nie als Revision geraten.
    Quelle: git-scm.com/docs/git-rev-list, --stdin.
    """
    return _beispiele_git(
        worktree, ["rev-list", "--reverse", "--topo-order", "--stdin"],
        eingabe=f"{base_sha}..HEAD\n--\n{pfad}\n".encode("utf-8")
    ).decode("utf-8", errors="strict").splitlines()


def _beispiele_git_text(worktree, ref, pfad):
    """Papier an einem Commit: fehlender Baum-Eintrag ist ein leerer Stand.

    Ein vorhandener Blob muss lesbar und strict UTF-8 sein. Git-Fehler beim
    Feststellen der Existenz werden nicht mit einer Löschung verwechselt.
    """
    eintrag = _beispiele_git(worktree, ["ls-tree", "-z", ref, "--", pfad])
    if not eintrag:
        return None
    return _beispiele_git(worktree, ["show", f"{ref}:{pfad}"]).decode(
        "utf-8", errors="strict")


def _beispiele_test_ort_fremd(test_wurzel, worktree, pfad):
    """Test-Ort mit der Plan-Wurzel als Vergleich fuer `fremd` (L7, B'4.3).

    Die Test-Wurzel darf ein anderes Repo sein als die Plan-Wurzel (`worktree`);
    `fremd` gilt dann auch fuer relative Pfade, die `_beispiele_test_ort` allein
    gegen die Test-Wurzel aufloest. Zweigname nur als Hinweis, kein Fallback."""
    repo, git_pfad, fremd, zweig = _beispiele_test_ort(test_wurzel, pfad)
    if not fremd and (os.path.normcase(os.path.realpath(repo))
                      != os.path.normcase(os.path.realpath(worktree))):
        fremd = True
        zweig = _beispiele_git(repo, ["branch", "--show-current"]).decode(
            "utf-8", errors="strict").strip() or "HEAD losgelöst"
    return repo, git_pfad, fremd, zweig


def _beispiele_test_ort(worktree, pfad):
    """Absolute Test-Pfade im eigenen Git-Arbeitsbaum verorten, nie erraten.

    SYS-FREMD-REPARATUR-01 W1 (Abschnitt A d): die Projekt-Form
    `<Projekt>:<relativer Pfad>` löst die EINE Stelle
    `gate_vorflug.beispiel_test_ort` auf; danach läuft der vorhandene
    Absolut-Zweig. Eine benannte Abweichung wirft ValueError und landet rot
    beim Aufrufer. Relative Formen bleiben unverändert hier."""
    import gate_vorflug as gv           # lazy wie in `_beispiel_vergleich`
    aufgeloest = gv.beispiel_test_ort(pfad, worktree)
    if aufgeloest != pfad:
        pfad = aufgeloest               # ab hier absolut
    if not os.path.isabs(pfad):
        return worktree, pfad.replace("\\", "/"), False, ""
    datei = os.path.realpath(pfad)
    ordner = os.path.dirname(datei)
    while not os.path.isdir(ordner):
        eltern = os.path.dirname(ordner)
        if eltern == ordner:
            raise ValueError("liegt in keinem Git-Repo: kein vorhandener Elternordner "
                             f"({ordner})")
        ordner = eltern
    try:
        repo = _beispiele_git(ordner, ["rev-parse", "--show-toplevel"]).decode(
            "utf-8", errors="strict").strip()
    except ValueError as exc:
        # Den Git-Grund einbetten, nicht als rohe fatal-Zeile ausgeben.
        grund = str(exc).replace("fatal: ", "")
        raise ValueError(f"liegt in keinem Git-Repo (rev-parse in {ordner}: "
                         f"{grund})") from exc
    if not repo:
        raise ValueError(f"liegt in keinem Git-Repo (kein Toplevel in {ordner})")
    repo = os.path.realpath(repo)
    git_pfad = os.path.relpath(datei, repo).replace("\\", "/")
    if git_pfad.startswith(".."):
        raise ValueError(f"Repo-Auflösung außerhalb des Toplevel {repo}: {git_pfad}")
    fremd = os.path.normcase(repo) != os.path.normcase(os.path.realpath(worktree))
    zweig = ""
    if fremd:
        zweig = _beispiele_git(repo, ["branch", "--show-current"]).decode(
            "utf-8", errors="strict").strip() or "HEAD losgelöst"
    return repo, git_pfad, fremd, zweig


def _beispiele_damalige_fassung(worktree, pfad, datum):
    """Genau der First-Parent-Stand von origin/main am Abnahmetag, kein Suchlimit.

    Rueckwaerts verfolgte Umbenennungen bestimmen den damaligen Pfad. Es wird
    niemals eine aeltere, zufaellig passende Ziffer als Ersatz ausprobiert.
    """
    if _beispiele_git(worktree, ["rev-parse", "--is-shallow-repository"]).strip() != b"false":
        raise ValueError("flacher Git-Verlauf: damalige Fassung nicht bestimmbar")
    # Commit-Datum wie im geprueften Vergleichslauf: Kalenderdatum des
    # Commits (%cI), nicht die lokale Zeitzone des aufrufenden Rechners.
    grenze = datum + "T23:59:59"
    verlauf = _beispiele_git(worktree, [
        "-c", "core.quotepath=false", "log", "--first-parent", "--follow",
        "--name-status", "--format=COMMIT %H %cI", "origin/main", "--", pfad
    ]).decode("utf-8", errors="strict")
    damaliger_pfad = pfad
    oid = None
    zeit = None
    for zeile in verlauf.splitlines():
        if zeile.startswith("COMMIT "):
            _, oid, stempel = zeile.split()
            zeit = stempel[:19]
            if zeit <= grenze:
                text = _beispiele_git_text(worktree, oid, damaliger_pfad)
                if text is None:
                    raise ValueError(f"Datei am Abnahmetag {datum} nicht vorhanden")
                return oid, damaliger_pfad, text
        elif zeile.startswith("R"):
            status, alt, neu = zeile.split("\t")
            if zeit is not None and zeit > grenze and neu == damaliger_pfad:
                damaliger_pfad = alt
    raise ValueError(f"keine Fassung auf origin/main am Abnahmetag {datum}")


def _beispiele_block_wortlaut(text, block, gv):
    """Vollstaendiger Leser-Block; nur Zeilenenden werden vereinheitlicht."""
    roh = gv._BEISPIEL_ZEILENENDE_RE.sub("\n", text)
    sauber = roh
    positionen = list(range(len(roh)))
    # Erkennung wie im Gate, aber jede verbleibende Position zeigt auf den
    # Rohtext: Entfernte Kommentare/Fences bleiben Teil des Vergleichs.
    for muster in (re.compile(r"```.*?```", re.DOTALL), gv._HTML_KOMMENTAR_RE):
        for treffer in reversed(list(muster.finditer(sauber))):
            a, b = treffer.span()
            sauber = sauber[:a] + sauber[b:]
            del positionen[a:b]
    zeilen = sauber.split("\n")
    start = block["start_zeile"]
    ende = start + 1
    while ende < len(zeilen):
        z = zeilen[ende]
        if gv._BEISPIEL_UEBERSCHRIFT_ANFANG_RE.match(z):
            break
        if block["art"] == "feld" and (
                gv._BEISPIEL_TRENNLINIE_RE.match(z)
                or (gv._BEISPIEL_FETTFELD_RE.match(z)
                    and gv._beispiel_zeilen_art(z) is None)):
            break
        ende += 1
    anfang = sum(len(z) + 1 for z in zeilen[:start])
    roh_start = roh.rfind("\n", 0, positionen[anfang]) + 1
    if ende == len(zeilen):
        roh_ende = len(roh)
    else:
        grenze = sum(len(z) + 1 for z in zeilen[:ende])
        roh_ende = roh.rfind("\n", 0, positionen[grenze]) + 1
    return roh[roh_start:roh_ende]


def _beispiele_historisch(worktree, papier, text, block, base, verschiebungen, gv,
                          test_wurzel=None):
    """Unveraenderter Block und Test-Netto-Staende, danach datierte Passung.

    Nicht lesbare Git-/Datei-Staende werfen einen benannten Befund; nie gruen
    bei unbestimmbarer Basis. Die Bauzeit-Klassen im Gate bleiben unveraendert.
    """
    if not base:
        raise ValueError("keine bestimmbare Abzweig-Basis")
    abnahme = block["abnahme"]
    if abnahme["datum"] is None or abnahme["eingetragen"] is None or "anzahl" in abnahme:
        raise ValueError("keine einzelne formal lesbare Abnahme-Zeile")
    test_wurzel = test_wurzel or worktree
    wortlaut = _beispiele_block_wortlaut(text, block, gv)
    quellen = [papier]
    if verschiebungen is not None:
        quellen.extend(alt for alt, neu in verschiebungen.items() if neu == papier)
    basis_texte = [_beispiele_git_text(worktree, base, p) for p in quellen]
    head = _beispiele_git_text(worktree, "HEAD", papier)
    index = _beispiele_git(worktree, ["show", f":0:{papier}"]).decode("utf-8", errors="strict")
    with open(os.path.join(worktree, papier), "rb") as fh:
        arbeit = fh.read().decode("utf-8", errors="strict")

    def enthaelt(stand):
        return stand is not None and any(
            _beispiele_block_wortlaut(stand, b, gv) == wortlaut
            for b in gv.beispiel_bloecke(stand, test_wurzel))

    if not any(enthaelt(t) for t in basis_texte) or not all(
            enthaelt(t) for t in (head, index, arbeit)):
        raise ValueError("Beispiel-Block/Abnahme-Zeile gegenueber Basis veraendert")
    basis = list(block["beispiele"])
    hinweise = []
    for test in block["test_zeilen"]:
        if test["pfad"] is None or test["eingetragen"] is None:
            raise ValueError("Test-Zeile formal nicht lesbar")
        repo, pfad, fremd, _ = _beispiele_test_ort_fremd(test_wurzel, worktree, test["pfad"])
        test_base = base
        if fremd:
            # Erst lokale Netto-Abweichungen melden; dazu braucht es keine
            # Hauptlinien-Revision des fremden Repos.
            if _beispiele_git_text(repo, "HEAD", pfad) is not None:
                befunde = _beispiele_teststaende(repo, test["pfad"], gv, None, False,
                                                git_pfad=pfad, fremd=True)
                if befunde:
                    raise ValueError("; ".join(befunde))
            test_base = _beispiele_git(repo, ["merge-base", "HEAD", "origin/main"]).decode(
                "utf-8", errors="strict").strip()
        alt = _beispiele_git_text(repo, test_base, pfad)
        jetzt = _beispiele_git_text(repo, "HEAD", pfad)
        if alt != jetzt:
            raise ValueError(f"Test-Datei {test['pfad']} gegenueber Basis veraendert")
        befunde = _beispiele_teststaende(repo, test["pfad"], gv, test_base, False,
                                        git_pfad=pfad, fremd=fremd)
        if befunde:
            raise ValueError("; ".join(befunde))
        # Netto-Gleichheit oben ist bytegenau; Index/Arbeitsstand ebenfalls.
        if jetzt is not None:
            idx = _beispiele_git(repo, ["show", f":0:{pfad}"]).decode("utf-8", errors="strict")
            with open(os.path.join(repo, pfad), "rb") as fh:
                arb = fh.read().decode("utf-8", errors="strict")
            if idx != alt or arb != alt:
                raise ValueError(f"Test-Datei {test['pfad']} im Index/Arbeitsstand veraendert")
        oid, damals_pfad, damals = _beispiele_damalige_fassung(repo, pfad, abnahme["datum"])
        if gv._beispiel_ziffer(damals) != test["eingetragen"]:
            raise ValueError(f"Test-Datei {test['pfad']}: Ziffer passt nicht zum Stand von main "
                             f"am {abnahme['datum']} ({oid[:12]}); neue Abnahme im Plan noetig")
        basis.extend((test["zeile"], test["eingetragen"]))
        heute = "gelöscht" if jetzt is None else (
            "gleich" if jetzt == damals else
            f"anders (`git diff {oid[:12]} HEAD -- {damals_pfad}`)")
        hinweise.append(f"[beispiel-vergleich] 🟡 historisch: Abnahme passt zum Stand von main "
                        f"am {abnahme['datum']} ({oid[:12]}): {papier} · Abnahme {abnahme['datum']} · "
                        f"Ziffer {abnahme['eingetragen']} (im Plan unverändert) · "
                        f"Test {test['pfad']}; heute: {heute}")
    if gv._beispiel_ziffer("\n".join(basis)) != abnahme["eingetragen"]:
        raise ValueError("historische Abnahme-Ziffer passt nicht zu Beispiel-/Test-Zeilen")
    return hinweise


def _beispiele_teststaende(worktree, pfad, gv, base_sha, abnahme_abweichung,
                          *, git_pfad=None, fremd=False, zweig=""):
    """HEAD, eindeutigen Index-Stage-0-Blob und Arbeitsdatei getrennt prüfen.

    Keine Stage-Auswahl, kein Reset, keine Reparatur. Die Ziffer normalisiert
    nur gemäß W3-1; auch der letzte Zeilenumbruch einer Test-Datei zählt.
    """
    if git_pfad is None:
        git_pfad = pfad.replace("\\", "/")
        if os.path.isabs(pfad):
            git_pfad = os.path.relpath(pfad, worktree).replace("\\", "/")
    # Frueher geloescht: nur Abwesenheit an ALLEN vier Staenden ist gleich.
    if base_sha and not abnahme_abweichung:
        if (_beispiele_git_text(worktree, base_sha, git_pfad) is None
                and _beispiele_git_text(worktree, "HEAD", git_pfad) is None
                and not _beispiele_git(worktree, ["ls-files", "--stage", "-z", "--", git_pfad])
                and not os.path.lexists(os.path.join(worktree, git_pfad))):
            return []
    befunde = []
    ziffern = {}
    for stand in ("HEAD", "Index", "Arbeitsstand"):
        try:
            if stand == "HEAD":
                text = _beispiele_git_text(worktree, "HEAD", git_pfad)
                if text is None:
                    raise ValueError("Test-Blob fehlt im HEAD")
            elif stand == "Index":
                roh = _beispiele_git(worktree, ["ls-files", "--stage", "-z",
                                                "--", git_pfad])
                eintraege = []
                for zeile in roh.decode("utf-8", errors="strict").split("\0"):
                    if zeile:
                        meta, name = zeile.split("\t", 1)
                        if name == git_pfad:
                            eintraege.append(meta.split())
                if not eintraege:
                    raise ValueError("Index-Test fehlt (auch Index-Delete)")
                if len(eintraege) != 1 or eintraege[0][2] != "0":
                    raise ValueError("Index-Konflikt/unmerged oder eindeutige Stage 0 fehlt")
                text = _beispiele_git(worktree, ["cat-file", "blob",
                                                eintraege[0][1]]).decode(
                                                    "utf-8", errors="strict")
            else:
                # SYS-FREMD-REPARATUR-01 W1 (Abschnitt A d): immer der
                # aufgeloeste Pfad, nie der Roh-Text der `**Test:**`-Zeile —
                # der traegt bei der Projekt-Form `<Projekt>:<pfad>` einen
                # ungültigen Dateipfad (Doppelpunkt).
                arbeits_pfad = git_pfad
                with open(os.path.join(worktree, arbeits_pfad), "rb") as fh:
                    text = fh.read().decode("utf-8", errors="strict")
            ziffern[stand] = gv._beispiel_ziffer(text)
        except (OSError, ValueError) as exc:
            befunde.append(f"Test-Datei {pfad} · {stand}: nicht lesbar/UTF-8 "
                           f"(strict) oder Git-/Index-Befund: {exc}")
    if "HEAD" in ziffern:
        for stand in ("Index", "Arbeitsstand"):
            if stand in ziffern and ziffern[stand] != ziffern["HEAD"]:
                befunde.append(f"Test-Datei {pfad} · {stand}: Ziffer "
                               f"{ziffern[stand]} ≠ HEAD {ziffern['HEAD']}; "
                               "auch der letzte Zeilenumbruch einer Test-Datei "
                               "zählt (Hans 2026-10-07).")
    if befunde or abnahme_abweichung:
        befunde.append(f"Test-Datei {pfad}: auch der letzte Zeilenumbruch einer "
                       "Test-Datei zählt (Hans 2026-10-07).")
        if fremd:
            befunde.append("Verlauf ab Claim-Basis nicht geprüft: Test-Datei liegt "
                           f"im fremden Repo {worktree}; die Claim-Basis gilt nur "
                           "im Set-Repo.")
        elif base_sha:
            try:
                commits = " · ".join(_beispiele_papier_commits(worktree, base_sha, git_pfad))
                befunde.append(f"Test-Datei {pfad} · Commits der Welle: {commits}")
            except (OSError, ValueError) as exc:
                befunde.append(f"Test-Datei {pfad} · git-Verlauf nicht lesbar: {exc}")
        befunde.append(f'Zeilenweiser Unterschied: git -C "{worktree}" diff '
                       f'HEAD -- "{git_pfad}"; Index: git -C "{worktree}" '
                       f'diff --cached HEAD -- "{git_pfad}"')
    if fremd:
        befunde = [f"{befund} · Repo {worktree} · Zweig {zweig}" for befund in befunde]
    return befunde


def _beispiel_vergleich(args, worktree, main_root, manifest, claim_base_sha, execute, *,
                        notiz=None, alte_notiz=None, verschiebungen=None, sitzung=None,
                        test_ordner=None):
    """F6: gemeinsamer lesender Beispiel-Vergleich vor Publish, Exit 0/2.

    `notiz` (nur Ticket-Weg, SYS-SCHLANK-01 L5): Schreiber `notiz(text) -> bool`; ersetzt bei
    "fehlt" mit Hans-Go die Board-Notice, unabhaengig von `execute`.
    `notiz=None`: alter Weg — mit `execute` schreibt `alte_notiz(papiere, text) -> bool`
    die Board-Notice; diesen Schreiber reicht `welle_abschluss_engine.py` herein (W-ABBAU-3 E7).
    Fehlt er dort, endet der Lauf laut (ValueError), nie mit stillem Durchlass.
    `main_root` bleibt in der Signatur, damit die Aufrufer unveraendert bleiben.

    `sitzung(ort_abnahmen) -> (ok, meldungen)` (optional, #3177): wird nur bei fehlenden Bloecken ohne
    Hans-Text gerufen; `ok` laesst mit Exit 0 ohne Notice durch, sonst Exit 2 mit je einer Zeile pro
    Meldung (leere Liste = Weg nicht anwendbar, keine zusaetzliche Zeile). `ort_abnahmen` ist je
    (Papier, Stand) mit fehlendem Block ein Tupel (papier, stand, [Abnahme-Dict je neuem gueltigem Block,
    zusaetzlich `test_pfade`], [(fehlende Ziffer, Test-Pfade des Alt-Blocks)]). "Neu" = Ziffer weder im
    Basis-Stand noch unter den fehlenden. Ein Block (alt wie neu) ohne `**Test:**`-Zeile traegt
    als Test-Pfade ersatzweise [Plan-Papier] (#2678). Dieses Modul kennt weder Tafel noch Ticket.

    Prüfung 1 bindet beide Papier-Endstände und Testreferenzen. Prüfung 2
    verfolgt eingetragene Abnahmen vom echten Claim bis HEAD; nur fehlende
    frühere Blöcke dürfen mit Hans-Text und quittierpflichtiger Notice durch.
    """
    import gate_vorflug as gv

    # L7 (B'4.3): die Plan-Texte kommen aus `worktree` (Papier-Ordner), die
    # Test-Dateien der `**Test:**`-Zeilen aus `test_ordner or worktree`.
    test_wurzel = str(test_ordner) if test_ordner is not None else worktree
    papiere = []
    if manifest is not None:
        papiere = [p for p in manifest if os.path.basename(p).startswith("BAUPLAN_")
                   and p.endswith(".md")]
    if not papiere:
        print("[beispiel-vergleich] Hinweis: kein Beispiel-Vergleich möglich "
              "(kein Plan-Papier im Manifest/kein Claim).")
        return 0
    fehler = []
    fehlend = []
    endstaende = {}
    tests = set()
    test_abweichungen = set()
    gueltige_ziffern = []
    gueltige_bloecke = {}
    basis_ziffern = {}
    fehlend_ort = {}
    historische_bloecke = set()
    historische_tests = set()
    historische_hinweise = set()
    base = None
    if claim_base_sha:
        try:
            base = _beispiele_git(worktree, ["rev-parse", "--verify",
                                            f"{claim_base_sha}^{{commit}}"]).decode(
                                                "utf-8", errors="strict").strip()
            _beispiele_git(worktree, ["merge-base", "--is-ancestor", base, "HEAD"])
        except (OSError, ValueError) as exc:
            fehler.append(f"git-Verlauf/claim_base_sha {claim_base_sha}: {exc}")
            base = None
    for papier in papiere:
        endstaende[papier] = {}
        for stand in ("HEAD", "Arbeitsstand"):
            try:
                if stand == "HEAD":
                    text = _beispiele_git_text(worktree, "HEAD", papier)
                else:
                    try:
                        with open(os.path.join(worktree, papier), "rb") as fh:
                            text = fh.read().decode("utf-8", errors="strict")
                    except FileNotFoundError:
                        text = None  # F6: fehlendes Papier trägt keine Blöcke.
                bloecke = [] if text is None else gv.beispiel_bloecke(text, test_wurzel)
                endstaende[papier][stand] = set()
                for block in bloecke:
                    klasse = gv.beispiel_block_klassifizieren(block)
                    if klasse == "entwurf":
                        continue
                    historisch = False
                    if klasse == "abweichung":
                        try:
                            hinweise = _beispiele_historisch(
                                worktree, papier, text, block, base, verschiebungen, gv,
                                test_wurzel=test_wurzel)
                            historisch = True
                            historische_bloecke.add((papier, block["abnahme"]["eingetragen"]))
                            historische_hinweise.update(hinweise)
                            historische_tests.update(t["pfad"] for t in block["test_zeilen"])
                        except (OSError, ValueError) as exc:
                            fehler.append(f"{papier} · {stand}: nicht historisch: {exc}")
                    for test in block["test_zeilen"]:
                        if test["pfad"] is not None:
                            tests.add(test["pfad"])
                            if test["abweichung"] is not None and not historisch:
                                test_abweichungen.add(test["pfad"])
                    if historisch:
                        endstaende[papier][stand].add(block["abnahme"]["eingetragen"])
                    elif klasse == "gueltig":
                        ziffer = block["abnahme"]["eingetragen"]
                        endstaende[papier][stand].add(ziffer)
                        gueltige_bloecke.setdefault((papier, stand), []).append(block)
                        gueltige_ziffern.append(ziffer)
                    else:
                        gruende = []
                        if block["abnahme"]["abweichung"] is not None:
                            gruende.append(block["abnahme"]["abweichung"])
                        gruende.extend(t["abweichung"] for t in block["test_zeilen"]
                                       if t["abweichung"] is not None)
                        fehler.append(f"{papier} · {stand}: Abnahme mit Abweichung; "
                                      f"eingetragen {block['abnahme']['eingetragen']}, "
                                      f"gerechnet {block['abnahme_ziffer']}: "
                                      + "; ".join(gruende))
            except (OSError, ValueError) as exc:
                fehler.append(f"{papier} · {stand}: Lese-/UTF-8-/git-Fehler: {exc}")
    for hinweis in sorted(historische_hinweise):
        print(hinweis)
    for pfad in sorted(tests):
        try:
            repo, git_pfad, fremd, zweig = _beispiele_test_ort_fremd(test_wurzel, worktree, pfad)
            if fremd:
                print(f"[beispiel-vergleich] Hinweis: Test-Datei {pfad} · "
                      f"fremdes Repo {repo} · Zweig {zweig}")
            test_base = claim_base_sha
            if fremd:
                # Die Set-Basis ist keine Revision des Fremd-Repos. Nur fuer
                # historische Tests wird dort eine eigene Basis benoetigt.
                test_base = None
                if pfad in historische_tests:
                    test_base = _beispiele_git(repo, ["merge-base", "HEAD", "origin/main"]).decode(
                        "utf-8", errors="strict").strip()
            fehler.extend(_beispiele_teststaende(
                repo, pfad, gv, test_base, pfad in test_abweichungen,
                git_pfad=git_pfad, fremd=fremd, zweig=zweig))
        except (OSError, ValueError) as exc:
            fehler.append(f"Test-Datei {pfad}: Repo-Auflösung nicht möglich: {exc}")

    if claim_base_sha:
        try:
            base = _beispiele_git(worktree, ["rev-parse", "--verify",
                                            f"{claim_base_sha}^{{commit}}"]).decode(
                                                "utf-8", errors="strict").strip()
            _beispiele_git(worktree, ["merge-base", "--is-ancestor", base, "HEAD"])
            for papier in papiere:
                # W2: nur Pruefung 2 folgt der Git-Zuordnung alt -> neu.
                # Pruefung 1 und die Test-Stand-Pruefung bleiben unveraendert.
                quellen = [papier]
                if verschiebungen is not None:
                    quellen.extend(alt for alt, neu in verschiebungen.items() if neu == papier)
                traeger = {}
                alt_tests = {}
                basis_ziffern[papier] = set()
                for quelle in quellen:
                    commits = _beispiele_papier_commits(worktree, base, quelle)
                    for oid in [base, *commits]:
                        text = _beispiele_git_text(worktree, oid, quelle)
                        if text is None:
                            continue
                        for block in gv.beispiel_bloecke(text, test_wurzel):
                            abnahme = block["abnahme"]
                            # Formal einzelne Abnahme, unabhängig von heutiger Testdatei.
                            if abnahme is not None and abnahme["eingetragen"] is not None:
                                traeger[abnahme["eingetragen"]] = oid
                                # Pannenhilfe #4194: Zeile ohne Prüfziffer (pfad None) -> Pfad aus dem Wortlaut.
                                pfade = [t["pfad"] or t["zeile"].split("**Test:**", 1)[-1].split(" · ")[0].strip()
                                         for t in block["test_zeilen"]]
                                alt_tests[abnahme["eingetragen"]] = [
                                    p for p in pfade if p] or [papier]  # Ersatzschluessel, #2678
                                if oid == base:
                                    basis_ziffern[papier].add(abnahme["eingetragen"])
                for ziffer, oid in traeger.items():
                    for stand in ("HEAD", "Arbeitsstand"):
                        if stand not in endstaende[papier]:
                            continue  # bereits harter Lesefehler, nie übersteuerbar.
                        if ziffer not in endstaende[papier][stand]:
                            fehlend.append(f"{papier} · {stand}: Block mit Ziffer "
                                           f"{ziffer} fehlt (zuletzt in Commit {oid}).")
                            fehlend_ort.setdefault((papier, stand), []).append(
                                (ziffer, alt_tests[ziffer]))
        except (OSError, ValueError) as exc:
            fehler.append(f"git-Verlauf/claim_base_sha {claim_base_sha}: {exc}")
    else:
        print("[beispiel-vergleich] Hinweis: kein claim_base_sha — "
              "Prüfung 2 entfällt; Prüfung 1 läuft.")

    for befund in [*fehler, *fehlend]:
        print(f"[beispiel-vergleich] 🔴 {befund}")
    if fehler:
        print("  → Änderung zurücknehmen bzw. Git-/Index-/Leseursache beheben; "
              "Hans-Schalter hebt Prüfung-1- und Testreferenzfehler nicht auf.")
        return 2
    hans_go = getattr(args, "beispiele_hans_go", None)
    sitzung_gruende = []
    if fehlend and hans_go is None and sitzung is not None:
        ort_abnahmen = []
        for (papier, stand), alte in fehlend_ort.items():
            weg = {ziffer for (p, _), eintraege in fehlend_ort.items() if p == papier
                   for ziffer, _ in eintraege}
            neue_abnahmen = [
                dict(block["abnahme"], test_pfade=[t["pfad"] for t in block["test_zeilen"]] or [papier])
                for block in gueltige_bloecke.get((papier, stand), [])
                if block["abnahme"]["eingetragen"] not in basis_ziffern[papier] | weg]
            ort_abnahmen.append((papier, stand, neue_abnahmen, alte))
        ok, meldungen = sitzung(ort_abnahmen)
        if ok:
            for meldung in meldungen:
                print(meldung)
            return 0
        sitzung_gruende = meldungen
    if fehlend:
        print("  → Block zurücknehmen oder Hans' neue Abnahme einholen, neue "
              "Ziffer eintragen, committen und mit --beispiele-hans-go abschließen.")
        for grund in sitzung_gruende:
            print(f"[beispiel-vergleich] Sitzungs-Weg griff nicht: {grund}")
        if hans_go is None:
            return 2
        if notiz is None and not execute:
            print(f"[beispiel-vergleich] WÜRDE mit Hans' neuer Abnahme "
                  f"durchlaufen: {hans_go} (keine Notice im Trockenlauf).")
            return 0
        if notiz is not None:
            geschrieben = notiz(hans_go + " · " + " · ".join(fehlend))
        else:
            if alte_notiz is None:
                raise ValueError("Beispiel-Vergleich: weder `notiz` noch `alte_notiz` "
                                 "gesetzt — kein Schreiber für die quittierpflichtige "
                                 "Notice (W-ABBAU-3 E7).")
            geschrieben = alte_notiz(papiere, hans_go + " · " + " · ".join(fehlend))
        if not geschrieben:
            print("[beispiel-vergleich] STOP: quittierpflichtige Notice nicht "
                  "geschrieben — Exit 2.")
            return 2
        print("[beispiel-vergleich] Hans' neue Abnahme: quittierpflichtige "
              "Notice geschrieben.")
        return 0
    if hans_go is not None:
        print("[beispiel-vergleich] Hinweis: --beispiele-hans-go nicht gebraucht.")
    print(f"[beispiel-vergleich] 🟢 {len(papiere)} Papier(e), "
          f"{len(gueltige_ziffern)} gültige Block-Endstände; Ziffern: "
          + ", ".join(gueltige_ziffern)
          + f"; {len(historische_bloecke)} historische Blöcke")
    return 0
