#!/usr/bin/env python3
"""W-KERNUMBAU-5 (SYS-KERNUMBAU-01) - Kern-Budget-Waechter fuer AGENTS.md.

E1: misst die GESTAGTE AGENTS.md - Byte, Zeilen, Zeilen > 400 Zeichen, Zeilen > 500 Zeichen.
E2: Sperrklinke (kein Stand ueber den kleinsten bisherigen Stand auf main seit der letzten
    Freigabe-Zeile) + feste Obergrenze 32 768 Byte, die auch eine Freigabe-Zeile nicht hebt.

E3: Freigabe-Zeile `Kern-Budget-Go: <JJJJ-MM-TT> <Wortlaut>` in der Commit-Nachricht hebt die
    Sperrklinke fuer diesen Commit, nie ueber 32 768 B. Lokal liest sie der Hook
    `scripts/githooks/commit-msg` (`--nachricht-datei`); in CI liest `ks_gate.py
    --msg-bereich <base>..<head>` die Nachrichten des PR-Bereichs.
E3b: lokal zaehlt die Groesse der globalen `~/.codex/AGENTS.md` mit (nur stat, kein Inhalt;
    fehlt sie -> 0 B); CI prueft sie nicht (GITHUB_ACTIONS gesetzt) und sagt das.

Aufruf: `scripts/ks_gate.py` ruft `pruefe()` - und zwar nur, wenn der Commit AGENTS.md
beruehrt (Vorfilter dort). Ein Handaufruf zur Probe geht auch direkt:
    python scripts/hooks/checks/kern_budget.py [--datei <pfad>] [--nachricht-datei <pfad>]
`--datei` misst eine beliebige Datei statt des Index-Stands (nur zur Probe/Sicht).

Werte + Quelle + Konsequenz (keine stillen Limits; Quelle: Wellen-Bauplan
SYS-KERNUMBAU-01 W5 (#493), Abschnitt "Pipeline-Werte"):
  - 32 768 Byte = feste Obergrenze. Quelle: Codex-Doku `project_doc_max_bytes` Standard
    32 KiB; Praxisbeleg P2a/P2b. Konsequenz: Codex laedt die Datei nur bis dahin, darueber
    schneidet es still ab -> der Waechter blockt vorher. Keine Freigabe-Zeile hebt sie.
  - 500 Zeichen je Zeile. Quelle: `tests/test_kernumbau_beispiele.py:56-66`
    (Hans-abgenommen W-KERNUMBAU-1). Konsequenz: eine NEUE oder VERLAENGERTE Zeile ueber
    500 Zeichen meldet als Hinweis, haelt nicht an (W13-C1c E3, Hans 2026-12-29).
  - 400 Zeichen = reine MESSGROESSE der Sperrklinke (Anzahl Zeilen > 400), kein fester
    Einzelwert. Quelle: Wellen-Bauplan W5, Abschnitt "Sperrklinke (K1)".
  - Startpunkt der Sperrklinke = erster main-Stand, in dem AGENTS.md den Marker
    `KS-KERNEL:BEGIN` traegt. Quelle: Wellen-Bauplan W5, "Sperrklinke (K1)": "Startpunkt:
    Lande-Commit von W-KERNUMBAU-4 (dessen Stand ist der erste Tiefststand; vor dem Umzug
    existiert die neue AGENTS.md nicht)". Der Marker ist die in W4 geprueffte Eigenschaft
    der neuen Datei (`tests/test_kernumbau_beispiele.py`, Beispiel 4); aeltere Staende auf
    main sind der alte Rollen-Index und zaehlen nicht.
  - Laufzeit: keine Zeitgrenze. Quelle: Pipeline-Werte "liest Datei + git log, kein Netz"
    (Lebenszeichen-Regel statt Stoppuhr).

Ist-Stand E3/E3b (gebaut in W-KERNUMBAU-5):
  - E3: Freigabe-Zeile `Kern-Budget-Go: <JJJJ-MM-TT> <Wortlaut>` im LAUFENDEN Commit. Lokal
    liest sie der Hook `scripts/githooks/commit-msg` (`--nachricht-datei`), in CI
    `ks_gate.py --msg-bereich <base>..<head>`. Sie hebt die Sperrklinke fuer diesen Commit,
    nie ueber 32 768 B; gelandete Freigaben in der main-Geschichte setzen sie neu an.
  - E3b: die globale `~/.codex/AGENTS.md` zaehlt nur lokal mit (nur Dateigroesse per stat,
    nie der Inhalt; fehlt sie -> 0 B): Projekt-Datei + globale Datei <= 32 768 B. CI hat die
    Datei nicht und prueft nur die Projekt-Datei gegen 32 768 B (sagt das in der Meldung).

Nachzug-Ausnahme + gelandete Staende (#3362): ist die gestagte AGENTS.md byte-gleich mit dem
Stand auf der Basis (origin/main, sonst main), ist der Commit ein reiner main-Nachzug (z. B.
`git merge origin/main` in einen Ticket-Zweig) und bringt keine Kern-Aenderung des Zweigs: der
Waechter prueft dann nichts und sagt "reiner Nachzug, nicht geprueft" (auch nicht die lokale
Kette); ohne lesbare Basis gilt die Fehler-Doktrin (warn, kein Block). Die Sperrklinke zaehlt
nur Staende, die auf main GELANDET sind (`rev-list --first-parent`: Merge-Commit eines PR),
nicht die Zwischen-Commits eines gemergten Zweigs: ein Zwischen-Tiefpunkt eines PR (Runde 2 kuerzt,
Runde 3 fuegt wieder ein) darf keinen Tiefststand setzen, den main nie hatte. Im Zweig-Merge
greift der Waechter ohnehin nur, wenn das Merge-Ergebnis AGENTS.md gegenueber HEAD aendert
(Vorfilter `diff --cached` in main() bzw. ks_gate).

W15-A (Hans 2026-12-31): Wachstum haelt an - die Sperrklinke blockt wie feste Obergrenze und
lokale Kette. Zwei Faelle heben nur lokal den Sperrklinken-Block auf: (1) gueltige Go-Zeile in
einem frueheren Commit des Zweigs (merge-base..HEAD); (2) Zweig hinter main ohne eigenes
Wachstum gegenueber dem Abzweigpunkt (dann hinweis). Scheitert die Abfrage, bleibt der Block.
W13-C1c: Zeilenlaenge meldet als hinweis, haelt nicht an. Ausfaelle (Basis, Historie, Index) melden als warn
mit kind kern_budget_ausfall; Direktaufruf: 3 bei Ausfall, 10 bei hartem Verstoss
(Vorrang), sonst 0. Die Huelle unterscheidet damit harte Funde von Python-Absturz (1). Geprueft wird ausschliesslich
der Index-Stand (das, was der Commit enthaelt), nicht der Arbeitsbaum.
"""
import os
import re
from collections import Counter
import subprocess
import sys

# --- Schwellen (Wert + Quelle siehe Modul-Docstring; keine stillen Limits) ---
OBERGRENZE_BYTE = 32768          # Codex-Doku project_doc_max_bytes (32 KiB)
UEBERLANG_ZEICHEN = 400          # Messgroesse der Sperrklinke (Zeilen > 400)
ZEILEN_MAX_ZEICHEN = 500         # Hinweis-Zeilenlaenge (W13-C1c E3, Hans 2026-12-29)
FREIGABE_PRAEFIX = "Kern-Budget-Go:"   # Zeile, die die Sperrklinke neu ansetzt (E2 liest sie)
START_MARKER = "KS-KERNEL:BEGIN"       # Beginn der NEUEN AGENTS.md (Umzug W-KERNUMBAU-4)
DATEI = "AGENTS.md"
# E3b: globale Codex-Datei. Quelle: Codex rechnet globale + Projekt-AGENTS.md "combined"
# gegen 32 768 B (Wellen-Bauplan W5, "Globale Codex-Datei"). Nur die GROESSE wird per stat
# gelesen, nie der Inhalt (Secret-Regel). Ort: $KS_CODEX_GLOBAL_AGENTS (Test/Sonderfall),
# sonst $CODEX_HOME/AGENTS.md, sonst ~/.codex/AGENTS.md. Fehlt sie -> 0 B.
GLOBAL_ENV = "KS_CODEX_GLOBAL_AGENTS"
# Freigabe-Zeile: `Kern-Budget-Go: <JJJJ-MM-TT> <Wortlaut>` (Form aus dem Bauplan W5).
FREIGABE_FORM = re.compile(r"^Kern-Budget-Go:\s+\d{4}-\d{2}-\d{2}\s+\S")


def _git(repo, args, text=True):
    """git mit explizitem repo (kein getcwd-Raten; checks/-Konvention), ohne Netz."""
    return subprocess.run(
        ["git"] + args, cwd=repo, capture_output=True, text=text,
        encoding="utf-8" if text else None, errors="replace" if text else None,
    )


def global_pfad():
    """Ort der globalen Codex-Datei (nur fuer stat)."""
    ueberschrieben = os.environ.get(GLOBAL_ENV)
    if ueberschrieben:
        return ueberschrieben
    home = os.environ.get("CODEX_HOME") or os.path.join(os.path.expanduser("~"), ".codex")
    return os.path.join(home, "AGENTS.md")


def global_groesse():
    """Groesse der globalen Codex-Datei in Byte per stat: (byte, warnung|None).

    Fehlt die Datei -> (0, None). Ein anderer stat-Fehler -> (0, Warnung): laut statt still.
    Der Inhalt wird NIE gelesen.
    """
    pfad = global_pfad()
    try:
        return os.stat(pfad).st_size, None
    except FileNotFoundError:
        return 0, None
    except OSError as exc:
        return 0, ("globale Codex-Datei %s nicht messbar (%s) -> zaehlt als 0 B." % (pfad, exc))


def freigabe_aus_nachricht(nachricht):
    """Sucht die Freigabe-Zeile in einer Commit-Nachricht (oder mehreren, zusammengefuegt).

    Rueckgabe (zeile|None, fehler|None). Kommentarzeilen (#) und alles ab der
    Scissors-Zeile zaehlen nicht (Git-Vorlage der Nachrichten-Datei). Eine Zeile mit dem
    Praefix, aber ohne Form `<Datum> <Wortlaut>`, ist ein Fehler (kein stilles Ignorieren).
    """
    if not nachricht:
        return None, None
    fehler = None
    for z in nachricht.splitlines():
        if z.startswith("# ------------------------ >8"):
            break
        z = z.strip()
        if z.startswith("#") or not z.startswith(FREIGABE_PRAEFIX):
            continue
        if FREIGABE_FORM.match(z):
            return z, None
        fehler = ("Zeile '%s' hat nicht die Form 'Kern-Budget-Go: <JJJJ-MM-TT> <Hans-Wortlaut>' "
                  "-> sie hebt nichts an." % z[:80])
    return None, fehler


def nachrichten_bereich(repo, bereich):
    """Alle Commit-Nachrichten eines Bereichs `a..b` (CI: PR-Bereich), nur lesend."""
    r = _git(repo, ["log", "--format=%B%x1e", bereich])
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or "git log %s fehlgeschlagen" % bereich)
    return r.stdout.replace("\x1e", "\n")


def messung(blob):
    """E1-Messung eines AGENTS.md-Blobs: Byte, Zeilen, Zeilen > 400, Zeilen > 500."""
    text = blob.decode("utf-8", errors="replace")
    zeilen = text.splitlines()
    return {
        "byte": len(blob),
        "zeilen": len(zeilen),
        "ueber_400": sum(1 for z in zeilen if len(z) > UEBERLANG_ZEICHEN),
        "ueber_500": [(nr, len(z), z) for nr, z in enumerate(zeilen, 1)
                      if len(z) > ZEILEN_MAX_ZEICHEN],
        "zeilen_liste": zeilen,
    }


def _blob_at(repo, rev, pfad=DATEI):
    """Blob-Inhalt <rev>:<pfad> als Bytes; None, wenn es den Stand nicht gibt."""
    r = _git(repo, ["show", "%s:%s" % (rev, pfad)], text=False)
    return r.stdout if r.returncode == 0 else None


def _blob_im_index(repo, pfad=DATEI):
    """Gestagter Stand :<pfad> als Bytes; None, wenn er nicht im Index liegt."""
    r = _git(repo, ["show", ":%s" % pfad], text=False)
    return r.stdout if r.returncode == 0 else None


def basis_ref(repo):
    """Basis-Referenz fuer die Sperrklinke: origin/main, sonst main. None = keine."""
    for ref in ("origin/main", "main"):
        r = _git(repo, ["rev-parse", "--verify", "--quiet", ref + "^{commit}"])
        if r.returncode == 0 and r.stdout.strip():
            return ref
    return None


def freigabe_commit(repo, ref):
    """Neuester Commit auf <ref>, dessen Nachricht eine Zeile 'Kern-Budget-Go: ...' traegt.

    Nur eine formgueltige ZEILE zaehlt (nicht ein Vorkommen mitten im Satz, nicht eine Zeile
    ohne Datum/Wortlaut): dieselbe Funktion wie bei der laufenden Nachricht
    (`freigabe_aus_nachricht`), kein zweiter Parser. Der Commit muss AGENTS.md NICHT beruehren
    (Bauplan K1: "juengster Commit mit Zeile").
    """
    r = _git(repo, ["log", "--format=%H%x1f%B%x1e", "--grep=" + FREIGABE_PRAEFIX, ref])
    if r.returncode != 0:
        return None
    for satz in r.stdout.split("\x1e"):
        if "\x1f" not in satz:
            continue
        sha, nachricht = satz.split("\x1f", 1)
        sha = sha.strip()
        if not sha:
            continue
        if freigabe_aus_nachricht(nachricht)[0] is not None:
            return sha
    return None


def _zustaende(repo, ref):
    """Alle GELANDETEN main-Staende von AGENTS.md seit dem Umzug (Traeger des START_MARKERS).

    `--first-parent`: nur was auf main selbst landete (Merge-Commit eines PR bzw. Direkt-
    Commit), nicht die Zwischen-Commits innerhalb eines gemergten Zweigs. Sonst setzt der
    tiefste Zwischenstand eines PR (z. B. #3187 Runde 2: 25 023 B, Runde 3 wieder +24 B) einen
    Tiefststand, den kein gelandeter main-Stand je hatte (#3362).
    """
    r = _git(repo, ["rev-list", "--first-parent", ref, "--", DATEI])
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or "git rev-list fehlgeschlagen")
    zustaende = []
    for rev in r.stdout.split():
        blob = _blob_at(repo, rev)
        if blob is None:
            continue
        if START_MARKER not in blob.decode("utf-8", errors="replace"):
            continue  # vor dem Umzug: das ist der alte Rollen-Index, nicht die neue Datei
        zustaende.append((rev, blob))
    return zustaende


def _landung(repo, ref, freigabe):
    """First-parent-Weg auf <ref> vom Tip (neueste zuerst) bis einschliesslich des
    LANDUNGS-Commits der Freigabe (= aeltester first-parent-Commit, der den Freigabe-Commit
    enthaelt). Liegt die Freigabe selbst auf first-parent, ist sie ihr eigener Landungs-Commit;
    kommt sie aus einem gemergten Zweig, ist es dessen Merge-Commit (#3362)."""
    r = _git(repo, ["rev-list", "--first-parent", ref])
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or "git rev-list --first-parent fehlgeschlagen")
    fp = r.stdout.split()
    lo, hi = 0, len(fp) - 1   # fp[0] = Tip enthaelt die Freigabe; "enthaelt" ist monoton
    while lo < hi:
        mitte = (lo + hi + 1) // 2
        a = _git(repo, ["merge-base", "--is-ancestor", freigabe, fp[mitte]])
        if a.returncode == 0:
            lo = mitte
        elif a.returncode == 1:
            hi = mitte - 1
        else:
            raise RuntimeError(a.stderr.strip() or "git merge-base --is-ancestor fehlgeschlagen")
    return fp[:lo + 1]


def _grenze(repo, ref):
    """Sperrklinke = Minimum je Messgroesse seit der letzten Freigabe-Zeile.

    Rueckgabe: {"byte"|"zeilen"|"ueber_400": {"wert", "commit"}} oder None ohne Basis-Stand.
    Der Byte-Wert ist bei 32 768 gedeckelt ("hoechstens 32 768 B"). Mit Freigabe zaehlen nur die
    gelandeten Staende ab dem Landungs-Commit der Freigabe (nicht der Blob des Freigabe-Commits
    selbst, der in einem gemergten Zweig nie als Stand auf main lag).
    """
    zustaende = _zustaende(repo, ref)
    freigabe = freigabe_commit(repo, ref)
    if freigabe is not None:
        weg = _landung(repo, ref, freigabe)
        erlaubt = set(weg)
        gefiltert = [(rev, blob) for rev, blob in zustaende if rev in erlaubt]
        landung = weg[-1]
        landung_blob = _blob_at(repo, landung)
        gelandet = {rev for rev, _ in gefiltert}
        if landung_blob is not None and landung not in gelandet and \
                START_MARKER in landung_blob.decode("utf-8", errors="replace"):
            gefiltert.append((landung, landung_blob))
        zustaende = gefiltert
    if not zustaende:
        return None
    grenze = {}
    for rev, blob in zustaende:
        stand = messung(blob)
        for key in ("byte", "zeilen", "ueber_400"):
            if key not in grenze or stand[key] < grenze[key]["wert"]:
                grenze[key] = {"wert": stand[key], "commit": rev}
    grenze["byte"]["wert"] = min(grenze["byte"]["wert"], OBERGRENZE_BYTE)
    return grenze


def _herkunft(repo, rev):
    """ASCII-sichere Herkunftsangabe: Kurz-Hash + Commit-Datum (kein Betreff = keine Encoding-Falle)."""
    r = _git(repo, ["log", "-1", "--format=%h %cI", rev])
    return r.stdout.strip() if r.returncode == 0 else rev[:9]


def _meldung_block(ist, herkunft, verstoesse, zusatz=()):
    """Eine Block-Meldung nach dem Vertrag: Ist - Grenze - Herkunfts-Commit - Ablage-Reihenfolge - Auswege."""
    ist_text = "%d B / %d Zeilen / %d Zeilen > %d Zeichen" % (
        ist["byte"], ist["zeilen"], ist["ueber_400"], UEBERLANG_ZEICHEN)
    if ist["ueber_500"]:
        ist_text += " / %d Zeile(n) > %d Zeichen" % (
            len(ist["ueber_500"]), ZEILEN_MAX_ZEICHEN)
    zeilen = [
        "Kern-Budget verletzt -> Commit blockiert.",
        "  Ist: %s" % ist_text,
        "  Grenze: %s" % ("; ".join(verstoesse)),
        "  Herkunfts-Commit: %s" % herkunft,
        "  Ablage-Reihenfolge (Kern-Aufnahme): (0) Graph-Knoten/-Kante/-Zustand "
        "(1) Mechanik (Hook/Skript/Waechter) (2) Detail-Doc (3) Kern nur Grundsatz + Zeiger "
        "-> neuer Inhalt gehoert zuerst dorthin.",
        "  Auswege: (a) im selben Commit an anderer Stelle in AGENTS.md mindestens so viel "
        "kuerzen, wie hinzukommt; "
        "(b) Zeile 'Kern-Budget-Go: <JJJJ-MM-TT> <Hans-Wortlaut>' in der Commit-Nachricht - "
        "hebt die Grenze nur bis %d B (lokal: minus Groesse der globalen Codex-Datei)."
        % OBERGRENZE_BYTE,
    ]
    zeilen.extend(zusatz)
    return "\n".join(zeilen)


def pruefe(repo, pfad=DATEI, blob=None, nachricht=None, ci=None):
    """Prueft den gestagten Stand von <pfad> gegen Sperrklinke + feste Obergrenze.

    `blob` (Bytes) ersetzt den Index-Stand - nur fuer die Handprobe (--datei).
    `nachricht`: Commit-Nachricht(en) fuer die Freigabe-Zeile `Kern-Budget-Go:` (lokal: die
    Nachrichten-Datei des commit-msg-Hooks; CI: alle Nachrichten des PR-Bereichs). Eine
    gueltige Zeile hebt die Sperrklinke fuer diesen Commit - nie ueber 32 768 B (lokal:
    abzueglich der Groesse der globalen Codex-Datei). `ci`: None = aus $GITHUB_ACTIONS;
    in CI wird die globale Codex-Datei nicht geprueft (liegt nicht im Repo).
    Rueckgabe (findings, hinweise): findings in der ks_gate-Form
    ((severity, kind, path, reason), severity in {'block','warn','hinweis'}); hinweise sind
    Vorab-Zeilen fuer den Aufrufer (z. B. der git-fetch-Stand der Basis).
    """
    findings = []
    hinweise = []
    ci = bool(os.environ.get("GITHUB_ACTIONS")) if ci is None else ci
    go, go_fehler = freigabe_aus_nachricht(nachricht)
    if go_fehler:
        findings.append(("warn", "kern_budget", pfad, go_fehler))
    if ci:
        gbyte = 0
        hinweise.append("CI: die globale Codex-Datei (~/.codex/AGENTS.md) liegt nicht im Repo - "
                        "CI kann sie nicht pruefen und prueft nur AGENTS.md <= %d B; der lokale "
                        "Hook ist fuer die Kette massgeblich." % OBERGRENZE_BYTE)
    else:
        gbyte, gwarn = global_groesse()
        if gwarn:
            findings.append(("warn", "kern_budget", pfad, gwarn))
    zusatz = []

    if blob is None:
        blob = _blob_im_index(repo, pfad)
    if blob is None:
        findings.append(("warn", "kern_budget_ausfall", pfad,
                         "%s liegt nicht im Index (Loeschung/Umbenennung?) -> "
                         "Budget-Pruefung uebersprungen." % pfad))
        return findings, hinweise

    # Reiner main-Nachzug: ist der gestagte Stand byte-gleich mit dem Stand auf der Basis
    # (origin/main), bringt der Commit keine Kern-Aenderung des Zweigs - typisch `git merge
    # origin/main`, dessen Ergebnis AGENTS.md von main uebernimmt. Das ist kein Wachstum dieses
    # Zweigs (auch wenn main ueber der Sperrklinke steht) -> nicht pruefen, laut sagen. Der
    # Byte-Vergleich ist die einzige Bedingung: kein Merge-Sonderfall, kein Schalter.
    ref = basis_ref(repo)
    basis_blob = None if ref is None else _blob_at(repo, ref)
    if basis_blob is not None and blob == basis_blob:
        hinweise.append("reiner Nachzug, nicht geprueft: %s ist byte-gleich mit %s (kein "
                        "Kern-Eingriff dieses Zweigs)." % (pfad, ref))
        return findings, hinweise

    ist = messung(blob)
    verstoesse = []
    herkunft_zeilen = []
    weiche_verstoesse = []
    weiche_herkunft = []

    if ist["byte"] > OBERGRENZE_BYTE:
        verstoesse.append("feste Obergrenze %d B ueberschritten (Ist %d B; "
                          "Quelle Codex-Doku project_doc_max_bytes)"
                          % (OBERGRENZE_BYTE, ist["byte"]))
        herkunft_zeilen.append("Codex-Doku project_doc_max_bytes (32 KiB) - keine Datei, "
                               "kein Commit; keine Freigabe-Zeile hebt sie")

    if ist["byte"] <= OBERGRENZE_BYTE and ist["byte"] + gbyte > OBERGRENZE_BYTE:
        verstoesse.append("Kette lokal: AGENTS.md %d B + globale Codex-Datei %d B = %d B > %d B "
                          "(Codex rechnet beide zusammen)"
                          % (ist["byte"], gbyte, ist["byte"] + gbyte, OBERGRENZE_BYTE))
        herkunft_zeilen.append("Codex-Doku 'combined size' - globale Datei %s" % global_pfad())
        zusatz = [
            "  Ausweg Kette: globale Datei leeren oder AGENTS.md kuerzen (die Freigabe-Zeile "
            "wirkt nur bis %d - %d = %d B)." % (OBERGRENZE_BYTE, gbyte, OBERGRENZE_BYTE - gbyte),
            "  Hinweis: CI kann diese Pruefung nicht leisten (die globale Datei liegt nicht im "
            "Repo, CI prueft nur AGENTS.md <= %d B); der lokale Hook ist fuer die Kette "
            "massgeblich." % OBERGRENZE_BYTE,
        ]

    if ref is None:
        hinweise.append("Basis: keine main-Referenz gefunden (origin/main, main) -> "
                        "Sperrklinke nicht pruefbar.")
        findings.append(("warn", "kern_budget_ausfall", pfad,
                         "Sperrklinke nicht pruefbar: keine main-Referenz (origin/main, main) "
                         "-> nur die feste Obergrenze %d B wurde geprueft." % OBERGRENZE_BYTE))
        grenze = None
        basis_liste = None  # kein Basis-Stand lesbar -> 500-Zeichen-Regel nicht pruefbar
    else:
        r = _git(repo, ["log", "-1", "--format=%h %cI", ref])
        hinweise.append("Basis %s @ %s (Stand des letzten git fetch; der Waechter holt "
                        "nicht selbst)." % (ref, r.stdout.strip() if r.returncode == 0 else "?"))
        # Ein Git-Fehler in der Historienabfrage warnt laut, darf aber die schon gemessenen
        # Verstoesse (feste Obergrenze, Kette) NICHT verlieren: nur die Sperrklinke entfaellt;
        # die 500-Zeichen-Regel haengt nur am Basis-Stand (basis_blob), nicht an der Sperrklinke.
        try:
            grenze = _grenze(repo, ref)
        except Exception as exc:  # noqa: BLE001
            grenze = None
            findings.append(("warn", "kern_budget_ausfall", pfad,
                             "Sperrklinke nicht pruefbar: Historienabfrage fehlgeschlagen (%s) "
                             "-> Vergleich mit dem Tiefststand entfaellt; feste Obergrenze %d B und Kette "
                             "gelten unabhaengig davon."
                             % (str(exc).replace("\n", " "), OBERGRENZE_BYTE)))
        basis_liste = None if basis_blob is None else messung(basis_blob)["zeilen_liste"]
        if grenze is None and not any("Historienabfrage" in f[3] for f in findings):
            findings.append(("warn", "kern_budget_ausfall", pfad,
                             "Sperrklinke ohne Basis-Stand: kein main-Stand von %s traegt den "
                             "Marker %s -> nur die feste Obergrenze %d B wurde geprueft."
                             % (pfad, START_MARKER, OBERGRENZE_BYTE)))

    if go is not None:
        hinweise.append("Freigabe-Zeile gefunden (%s) -> Sperrklinke fuer diesen Commit "
                        "angehoben, hoechstens bis %d B (lokal minus globale Datei %d B)."
                        % (go[:60], OBERGRENZE_BYTE, gbyte))

    # Freigabe-Zeile: Sperrklinke angehoben (Obergrenze/Kette oben bleiben).
    gesperrt = []
    if grenze is not None and go is None:
        gesperrt = [(key, name) for key, name in (
            ("byte", "Byte"), ("zeilen", "Zeilen"),
            ("ueber_400", "Zeilen > %d Zeichen" % UEBERLANG_ZEICHEN))
            if ist[key] > grenze[key]["wert"]]

    # Nur lokal und nur vor einem Sperrklinken-Block (W15-A): zwei Fehlalarme ausschliessen.
    if gesperrt and not ci:
        schritt = "git merge-base"
        try:
            r = _git(repo, ["merge-base", ref, "HEAD"])
            abzweig = r.stdout.strip()
            if r.returncode != 0 or not abzweig:
                raise RuntimeError(r.stderr.strip() or "kein gemeinsamer Vorfahr")
            schritt = "Nachrichten des Zweigs lesen (git log)"
            zweig_go = freigabe_aus_nachricht(
                nachrichten_bereich(repo, "%s..HEAD" % abzweig))[0]
            if zweig_go is not None:
                hinweise.append("Freigabe-Zeile aus einem frueheren Commit des Zweigs (%s..HEAD: "
                                "%s) -> Sperrklinke angehoben." % (abzweig[:9], zweig_go[:60]))
                gesperrt = []
            else:
                schritt = "Stand am Abzweigpunkt lesen (git show)"
                alt_blob = _blob_at(repo, abzweig)
                if alt_blob is None:
                    raise RuntimeError("%s:%s nicht lesbar" % (abzweig[:9], pfad))
                alt = messung(alt_blob)
                if alt_blob != basis_blob and all(
                        ist[key] <= alt[key] for key in ("byte", "zeilen", "ueber_400")):
                    findings.append((
                        "hinweis", "kern_budget", pfad,
                        "Kern-Budget Hinweis -> haelt nicht an. Der Zweig ist hinter %s, kein "
                        "eigenes Wachstum gegenueber dem Abzweigpunkt %s; vor dem Landen "
                        "rebasen, der Antrag prueft den neuen Stand." % (ref, abzweig[:9])))
                    gesperrt = []
        except Exception as exc:  # noqa: BLE001  (kein Freibrief: der Block bleibt)
            zusatz.append("  Entlastung nicht pruefbar: Schritt '%s' gescheitert (%s) -> der "
                          "gemessene Fund bleibt Block." % (schritt, str(exc).replace("\n", " ")))

    for key, name in gesperrt:
        verstoesse.append("Sperrklinke %s: Ist %d > Grenze %d"
                          % (name, ist[key], grenze[key]["wert"]))
        herkunft_zeilen.append("%s: %s" % (name, _herkunft(repo, grenze[key]["commit"])))

    # Unabhaengig von der Sperrklinke: wo ein Basis-Stand lesbar ist, gilt die Regel immer
    # (auch bei Historienfehler, ohne Marker im Basis-Stand, mit Freigabe-Zeile). Ohne lesbaren
    # Basis-Stand ist der Bestand unbekannt: laute Warnung statt stillem Entfallen/Fehl-Block.
    if basis_liste is None:
        findings.append(("warn", "kern_budget_ausfall", pfad,
                         "500-Zeichen-Regel nicht pruefbar: kein Basis-Stand von %s lesbar "
                         "(Bestand unbekannt) -> neue/verlaengerte Zeilen > %d Zeichen wurden "
                         "NICHT geprueft." % (pfad, ZEILEN_MAX_ZEICHEN)))
    else:
        # Neue oder verlaengerte Zeile > 500 Zeichen. Bestehende Ueberlaengen auf main
        # bleiben erlaubt (Abloesung des Tiefststands); alles andere ist "neu/verlaengert".
        # Gezaehlter Bestand (Counter): eine vorhandene Ueberlaenge ein zweites Mal einzufuegen
        # verbraucht den Bestand und gilt als neu.
        bestand = Counter(z for z in basis_liste if len(z) > ZEILEN_MAX_ZEICHEN)
        neu_ueberlang = []
        for nr, ln, text in ist["ueber_500"]:
            if bestand[text] > 0:
                bestand[text] -= 1
            else:
                neu_ueberlang.append((nr, ln))
        if neu_ueberlang:
            stellen = ", ".join("Zeile %d (%d Zeichen)" % (nr, ln)
                                for nr, ln in neu_ueberlang[:5])
            if len(neu_ueberlang) > 5:
                stellen += ", ..."
            weiche_verstoesse.append("neue/verlaengerte Zeile(n) > %d Zeichen: %s"
                                     % (ZEILEN_MAX_ZEICHEN, stellen))
            weiche_herkunft.append("Zeilenlaenge: W13-C1c E3, C5, Hans 2026-12-29")

    if weiche_verstoesse:
        meldung = _meldung_block(ist, " | ".join(weiche_herkunft), weiche_verstoesse)
        meldung = meldung.replace("Kern-Budget verletzt -> Commit blockiert.",
                                 "Kern-Budget Hinweis -> haelt nicht an.")
        findings.append(("hinweis", "kern_budget", pfad, meldung))
    if verstoesse:
        findings.append(("block", "kern_budget", pfad,
                         _meldung_block(ist, " | ".join(herkunft_zeilen), verstoesse, zusatz)))
    return findings, hinweise


def main(argv=None):
    """Handaufruf/Probe: prueft den Index-Stand (oder --datei <pfad>) und zeigt den Ausgang."""
    argv = list(sys.argv[1:] if argv is None else argv)
    datei = None
    if "--datei" in argv:
        i = argv.index("--datei")
        if i + 1 >= len(argv):
            sys.stderr.write("kern_budget: --datei braucht einen Pfad.\n")
            return 2
        datei = argv[i + 1]
    nachricht = None
    nachricht_datei = None
    if "--nachricht-datei" in argv:
        i = argv.index("--nachricht-datei")
        if i + 1 >= len(argv):
            sys.stderr.write("kern_budget: --nachricht-datei braucht einen Pfad.\n")
            return 2
        nachricht_datei = argv[i + 1]
    r = _git(".", ["rev-parse", "--show-toplevel"])
    if r.returncode != 0 or not r.stdout.strip():
        sys.stderr.write("kern_budget WARN: Repo-Wurzel nicht ermittelbar; haelt nicht an.\n")
        return 3
    repo = r.stdout.strip()
    if nachricht_datei:
        # commit-msg-Hook: Nachricht lesen (Freigabe-Zeile); nur pruefen, wenn der Commit
        # AGENTS.md beruehrt (sonst kein git-log-Aufwand, kein Laerm).
        try:
            with open(nachricht_datei, "r", encoding="utf-8", errors="replace") as fh:
                nachricht = fh.read()
        except OSError as exc:
            sys.stderr.write("kern_budget: Nachrichten-Datei nicht lesbar: %s\n" % exc)
            return 2
        r = _git(repo, ["diff", "--cached", "--name-only", "-z"])
        if r.returncode != 0:
            sys.stderr.write("kern_budget: git diff --cached fehlgeschlagen: %s\n"
                             % r.stderr.strip())
            return 2
        if DATEI not in r.stdout.split("\0"):
            return 0
    if datei:
        try:
            with open(datei, "rb") as fh:
                blob = fh.read()
        except OSError as exc:
            sys.stderr.write("kern_budget: Datei nicht lesbar: %s\n" % exc)
            return 2
    else:
        blob = _blob_im_index(repo)
        if blob is None:
            sys.stderr.write("kern_budget: %s nicht im Index -> nichts zu pruefen.\n" % DATEI)
            return 2
    ist = messung(blob)
    sys.stderr.write("kern_budget Messung: %d B / %d Zeilen / %d Zeilen > %d / "
                     "%d Zeile(n) > %d\n" % (ist["byte"], ist["zeilen"], ist["ueber_400"],
                                             UEBERLANG_ZEICHEN, len(ist["ueber_500"]),
                                             ZEILEN_MAX_ZEICHEN))
    ref = basis_ref(repo)
    if ref is not None:
        try:
            grenze = _grenze(repo, ref)
        except Exception as exc:  # noqa: BLE001
            grenze = None
            sys.stderr.write("kern_budget WARN: Grenze nicht berechenbar (%s)\n"
                             % str(exc).replace("\n", " "))
        if grenze is not None:
            sys.stderr.write("kern_budget Grenze (%s): %d B / %d Zeilen / %d Zeilen > %d\n"
                             % (ref, grenze["byte"]["wert"], grenze["zeilen"]["wert"],
                                grenze["ueber_400"]["wert"], UEBERLANG_ZEICHEN))
    findings, hinweise = pruefe(repo, pfad=datei or DATEI,
                                blob=blob if datei else None, nachricht=nachricht)
    for h in hinweise:
        sys.stderr.write("kern_budget INFO: %s\n" % h)
    blocks = [f for f in findings if f[0] == "block"]
    warns = [f for f in findings if f[0] in ("warn", "hinweis")]
    for _, _, path, reason in warns:
        sys.stderr.write("kern_budget WARN %s: %s\n" % (path, reason))
    for _, _, _, reason in blocks:
        sys.stderr.write("%s\n" % reason)
    return 10 if blocks else 3 if any(f[1] == "kern_budget_ausfall" for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main())
