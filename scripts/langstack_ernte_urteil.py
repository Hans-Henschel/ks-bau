#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""langstack_ernte_urteil -- SYS-LANGSTACK-01 / E2: reale Pruef-Urteile ernten.

WOFUER (Laien-Ebene):
  Jedes Mal, wenn der Waechter `gegencheck.py` ein Modell ueber einen Text
  urteilen laesst (Plan-Gegencheck, Bau-Audit, Kontra-Pruefung), entsteht ein
  Paar: der GEPRUEFTE TEXT und das URTEIL (GO oder NO-GO). Diese Datei legt
  genau dieses Paar bei Langfuse (umgehaengt vom frueheren Anbieter, Welle
  W-LANGFUSE-EXPERIMENTE-1) als Testfall ab -- je Pruef-Art ein eigener
  Datensatz. So wachsen aus dem echten Betrieb Testdaten, statt sie zu
  erfinden. Mit `--run` kann man den Datensatz spaeter gegen ein Modell laufen
  lassen und sehen, wie oft es dasselbe Urteil trifft (Test-Nutzbar-Beleg).

WOFUER (Tech-Ebene):
  * Haken `ernte_von_gegencheck(...)`: aus den Gegencheck-Befunden je sauberem
    GO/NO-GO ein Langfuse-Item im Datensatz `ks-pruefurteil-<art>` ablegen,
    idempotent ueber die Item-ID = `uuid5` ueber dem Tripel
    (`pruefung_id`, `pruef_platz`, `pruef_versuch`) -- Upsert, keine
    Vorab-Abfrage. Gerufen wird er fail-open aus `gegencheck.cmd_check` --
    ein Ernte-Fehler beruehrt NIE den Exit-Code des Waechters.
  * Unterbefehl `--run cli:modell --art <plan|audit|kontra>`: jedes abgelegte
    Item erneut durch ein Modell schicken, das Urteil mit DEMSELBEN Parser
    (`gegencheck.extract_verdict`) ziehen und `predicted == soll` zaehlen.
  * Datensatz-Wege laufen ausschliesslich ueber die gemeinsame Anbindung
    `scripts/experiment_backend.py` (W-LANGFUSE-EXPERIMENTE-1 E1):
    `datensatz_sichern` / `beispiel_ablegen` / `beispiele_lesen` /
    `hole_client`. Kein Rueckfall auf den frueheren Anbieter, kein Imports-Wechsel.

GRUNDSATZ "Nimm, was da ist" (`regeln/bei-konzept-und-planungsarbeit/regel_fremdloesung_vor_eigenbau_2026-11-15_ticket-1978.md` -> `WFB-FVE-01`):
  Die Datensatz-Weg ist 1:1 die gemeinsame Anbindung `experiment_backend`
  (E1, am installierten `langfuse`-SDK gemessen: `create_dataset`,
  `create_dataset_item`, `get_dataset(...).items` -- Datensatz und Item sind
  auf dem Server Upserts). Der Modell-Aufruf laeuft weiterhin ueber den EINEN
  vorhandenen Weg `langstack_probe.rufe_modell` (ueber `scripts/cli_adapter.py`).
  Der Verdikt-Parser ist der EINE `gegencheck.extract_verdict` -- kein zweiter.
"""

import argparse
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

# Pfade CWD-unabhaengig auf __file__ geankert; scripts/ auf den Pfad, damit die
# Schwester-Module treffen (gespiegelt zu langstack_probe.py:53).
_HIER = Path(__file__).resolve().parent
if str(_HIER) not in sys.path:
    sys.path.insert(0, str(_HIER))

# Konsolen-Ausgabe wie in den Schwester-Skripten (langstack_probe.py:46-48):
# die Windows-Konsole faehrt cp1252 und braeche an Sonderzeichen ab.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

# KEIN Import-Zyklus: gegencheck importiert DIESE Datei ausschliesslich
# funktions-lokal (im Ernte-Haken in cmd_check), nie auf Modulebene; und
# langstack_probe importiert gegencheck ueberhaupt nicht. experiment_backend
# haengt an keinem der beiden (nur an os). Der Top-Level-Import hier ist damit
# unproblematisch.
from start_hilfe import verborgen_kwargs  # noqa: E402  (Fenster-Verbot)
import gegencheck           # noqa: E402  (EXIT_VERDICT_LABEL + der EINE Verdikt-Parser)
import experiment_backend   # noqa: E402  (E1-Anbindung: Datensaetze bei Langfuse)
import langstack_probe      # noqa: E402  (rufe_modell / STANDARD_MODELL)


# --------------------------------------------------------------------------- #
# WERTE -- jeder Namens-/Zahlenwert mit Wert . Quelle . Konsequenz
# (P0 "keine stillen Limits").
# --------------------------------------------------------------------------- #

URTEIL_ARTEN = ("plan", "audit", "kontra", "beispiel")
# Wert: die vier urteil-tragenden Pruef-Arten . Quelle:
# `cli_adapter.TRACE_PRUEF_ARTEN` (cli_adapter.py:512 -> ("plan","audit",
# "kontra","smoke")) OHNE "smoke" . Konsequenz: ein smoke-Lauf traegt KEIN
# GO/NO-GO-Urteil und wird nie geerntet; ein neuer Pruef-Art-Wert muss zuerst
# dort und hier erscheinen, statt still durchzurutschen.
# "treue" (Treue-Pruefung, SYS-ZIELFADEN-01 W5) steht dort, hier bewusst NICHT:
# ein Treue-Lauf traegt kein GO/NO-GO-Urteil und wird nicht geerntet.

DATENSATZ_PRAEFIX = "ks-pruefurteil-"
# Wert: fester Praefix, je Pruef-Art ein Datensatz (ks-pruefurteil-plan /
# -audit / -kontra) . Quelle: Auftrag E2 "je Pruef-Art ein Testdatensatz" .
# Konsequenz: die drei Stationen mischen sich nie; `create_dataset` ist auf
# dem Server ein Upsert nach Name (Praxistest, experiment_backend Dokument),
# ein zweiter Lauf findet also den bestehenden Datensatz wieder.

STICHPROBE_RATE = 1.0
# Wert: 1.0 (100 %) . Quelle: Hans-Entscheid 2026-09-11 (Aufkommen klein, jedes
# Urteil wertvoll; verankert in config/langstack_ernte_urteil.md) . Konsequenz:
# JEDER urteil-tragende Gegencheck wird geerntet -- kein Wuerfeln, keine stille
# Teil-Ernte. Ein kleinerer Wert braeuchte eine ausdrueckliche Auswahl-Logik,
# die hier bewusst fehlt (siehe `_erntet_alle`).

# Wert: 044b434a-b71b-583d-b471-bccd674ca303 (feste UUID, abgeleitet 2026-10-29
# aus `uuid5(NAMESPACE_DNS, "bau-system.ks.urteils-ernte")`) . Quelle: Plan-Zeile
# E2 (W-LANGFUSE-EXPERIMENTE-1, Fassung 4): Item-ID = uuid5 ueber dem
# Dedup-Tripel mit fester Namensraum-Konstante . Konsequenz: Wer diese
# Konstante aendert, erzeugt fuer ALLE schon abgelegten Urteile neue Item-IDs
# -- dieselbe Pruefung wuerde noch einmal abgelegt und die alten Eintraege
# wuerden Duplikate, statt ueberschrieben zu werden. Niemals aendern.
ITEM_ID_NAMENSRAUM = uuid.UUID("044b434a-b71b-583d-b471-bccd674ca303")

TICKET = "SYS-LANGSTACK-01"
ETAPPE = "E2"


# --------------------------------------------------------------------------- #
# Kleine reine Bausteine (netzlos, testbar)
# --------------------------------------------------------------------------- #

def _tracing_an():
    """Dieselbe Weiche wie der Feedback-Haken (gegencheck._urteil_anhaengen).

    E6a (W-LANGFUSE-UMSTIEG-1): das neutrale Tor `KS_SPUREN_AN` — ein einziges
    An/Aus fuer alles, was nach Langfuse geht. Ohne das Tor schrieben Tests und
    Sitzungen ohne Schalter Urteils-Paare nach Langfuse."""
    return os.environ.get("KS_SPUREN_AN", "").strip().lower() in (
        "1", "true", "yes", "on")


def _erntet_alle():
    """100 %-Ernte (STICHPROBE_RATE). Ein kleinerer Wert verlangt eine
    ausdrueckliche Auswahl-Logik -- die es bewusst nicht gibt, damit keine
    STILLE Teil-Ernte entsteht (P0 keine stillen Limits)."""
    if STICHPROBE_RATE != 1.0:
        raise NotImplementedError(
            "STICHPROBE_RATE=%r != 1.0 verlangt eine Auswahl-Logik, die hier "
            "bewusst nicht existiert (P0 keine stillen Limits)."
            % (STICHPROBE_RATE,))
    return True


def datensatz_name(pruef_art):
    """Der Datensatz-Name je Pruef-Art. Zugleich der Upsert-Schluessel des
    Datensatzes (`create_dataset` = Upsert nach Name)."""
    return DATENSATZ_PRAEFIX + str(pruef_art)


def _sauberes_verdikt(finding):
    """Nur ein FERTIG bestimmtes GO/NO-GO steht im Verdikt-TEXT -- sonst None.

    KEIN zweiter Parser: `finding["verdict"]` ist bereits das Ergebnis von
    `gegencheck.extract_verdict` (gesetzt in `gegencheck._finding_bauen`).

    ACHTUNG -- der Verdikt-Text ALLEIN belegt KEINEN sauberen Lauf: ein "GO"
    impliziert in `gegencheck._finding_bauen` zwar adapter_exit==0, returncode==0
    und keinen Abbruch (ein unsauberes GO wird dort auf None verworfen), aber ein
    "NO-GO" wird KONSERVATIV auch bei returncode!=0 oder bei einem Abbruch
    honoriert (gegencheck.py:1926 + :1941 -- nur GO faellt, NO-GO bleibt). Ein
    NO-GO aus einem FEHLGESCHLAGENEN Lauf traegt also weiter `verdict=="NO-GO"`.
    Darum filtert die Ernte den Lauf-Status SELBST -- siehe `_sauberer_lauf`;
    diese Funktion prueft nur den Text. LAUF-FEHLER / SECRET / UNPARSBAR tragen
    `verdict is None` und fallen schon hier raus (kein Urteil). Die
    Werte-Zeichenketten stammen aus `gegencheck.EXIT_VERDICT_LABEL`, nicht aus
    einem hier gehaltenen String.
    """
    v = finding.get("verdict")
    if v in (gegencheck.EXIT_VERDICT_LABEL[gegencheck.EX_GO],
             gegencheck.EXIT_VERDICT_LABEL[gegencheck.EX_NO_GO]):
        return v
    return None


def _lauf_sauber_aus_feldern(adapter_exit, returncode, abbruch_grund,
                             run_status):
    """DER EINE Sauber-Test -- eine Quelle fuer Ernte-Gate UND B3-Vergleich.

    Genau dieselbe Bedingung an beiden Stellen (`_sauberer_lauf` auf den
    finding-Feldern, `vergleiche` auf `huelle["meta"]`), damit die Definition
    von "sauberer Lauf" nicht divergiert. Sauber =

      adapter_exit == 0            (cli_adapter-Prozess-Exit; von rufe_modell
                                    aus cp.returncode gesetzt, cli_adapter/
                                    langstack_probe.py:428)
      AND returncode == 0          (INNERER Modell-Exit; cli_adapter-Envelope
                                    cli_adapter.py:2371)
      AND NOT abbruch_grund        (kontingent/notbremse/... cli_adapter.py:2375)
      AND run_status NICHT in      ("abgebrochen" = gegenchecks Befund-Status;
        ("abgebrochen","run_error") "run_error" = cli_adapter.py:2359 innerer
                                    returncode!=0). Beide Schichten abgedeckt.

    Spiegelt gegenchecks LAUF-FEHLER-Definition (gegencheck.exit_verdict,
    gegencheck.py:1980: `adapter_exit != 0 or returncode != 0 -> EX_RUN_ERROR`;
    plus Abbruch-Grenze gegencheck.py:1941). Strenge Gleichheit (== 0) ist
    korrekt: ein echter cli_adapter-Envelope traegt returncode IMMER; ein
    fehlender Wert ist anomal und faellt bewusst als unsauber (fail-closed,
    kein stiller Default).
    """
    return (adapter_exit == 0
            and returncode == 0
            and not abbruch_grund
            and run_status not in ("abgebrochen", "run_error"))


def _sauberer_lauf(finding):
    """True nur, wenn der Pruef-Lauf hinter dem Befund SAUBER war.

    Noetig, weil ein NO-GO den unsauberen Lauf ueberlebt (siehe
    `_sauberes_verdikt`) -- ohne diesen Filter landete ein NO-GO aus einem
    gescheiterten Lauf als gueltiges Soll im Datensatz und verletzte Plan
    §5/§207 ("LAUF-FEHLER/UNPARSBAR werden NICHT als Soll abgelegt"). Delegiert
    an `_lauf_sauber_aus_feldern` -- die EINE Quelle. Feldnamen exakt aus den
    finding-Feldern, die jeder gegencheck-Befund traegt
    (`gegencheck._finding_bauen`).
    """
    return _lauf_sauber_aus_feldern(
        finding.get("adapter_exit"),
        finding.get("returncode"),
        finding.get("abbruch_grund"),
        finding.get("run_status"))


def _dedup_schluessel(meta):
    """Der Dedup-Schlussel (pruefung_id, pruef_platz, pruef_versuch).

    pruefung_id ist BEWUSST Teil des Schluessels: `pruef_platz`/`pruef_versuch`
    beginnen je Pruefung wieder bei 0/1 und kollidierten sonst zwischen zwei
    Pruefungen -- ein neues Urteil wuerde faelschlich als Duplikat verworfen.
    Besteht auch nach dem Umzug auf die Item-ID: sie ist die EINE Quelle des
    Tripels, das in die uuid5-Item-ID eingemischt wird (`_item_id`).
    """
    m = meta or {}
    return (str(m.get("pruefung_id")), str(m.get("pruef_platz")),
            str(m.get("pruef_versuch")))


def _item_id(tripel):
    """Die FESTE Item-ID eines Urteils: uuid5 ueber dem Dedup-Tripel.

    Tripel-Teile werden als JSON-Liste verbunden (`json.dumps`), damit keine
    Kollision ueber unterschiedliche Trennzeichen entstehen kann. Dieselbe
    Pruefung zweimal ausgewertet -> dieselbe ID -> beim `create_dataset_item`
    des Servers ein Upsert (Praxistest b): KEIN zweiter Eintrag, ohne dass
    vorher gelesen werden muesste.
    """
    return str(uuid.uuid5(ITEM_ID_NAMENSRAUM,
                          json.dumps(list(tripel), ensure_ascii=False)))


# --------------------------------------------------------------------------- #
# W1e -- geprueften Stand sichern (Commit + sauber/unsauber)
# --------------------------------------------------------------------------- #

MERKMAL_VOLL = "voll"
MERKMAL_TEILWEISE = "Stand nur teilweise rekonstruierbar"

# Wert: 60 Sekunden je git-Aufruf. Quelle: Bauch (git rev-parse/status laufen
# im Normalfall unter 1 s; ein Hang am Dateisystem ist der einzige Fall, der
# darueber liegt). Konsequenz: nach 60 s gilt der Stand als "unbekannt" mit
# lauter stderr-Zeile -- die Ernte laeuft weiter, der Exit-Code bleibt
# unberuehrt (fail-open beim Aufrufer).
GIT_TIMEOUT_S = 60


def _git_standard(args, verzeichnis):
    """Standard-Runner: git im `verzeichnis`; Rueckgabe (returncode, stdout, stderr)."""
    import git_lesen
    proc = subprocess.run(
        ["git"] + list(args), cwd=str(verzeichnis), capture_output=True,
        text=True, encoding="utf-8", errors="replace", timeout=GIT_TIMEOUT_S,
        env=git_lesen.lese_umgebung(), **verborgen_kwargs())
    return proc.returncode, proc.stdout, proc.stderr


KEIN_REPO_MELDUNG = "not a git repository"


def _lauf(run, args, ort):
    """Runner-Aufruf; akzeptiert (rc, out) und (rc, out, err)."""
    erg = tuple(run(args, ort))
    return erg if len(erg) == 3 else (erg[0], erg[1], "")


def _wurzel_norm(pfad):
    return os.path.normcase(os.path.realpath(str(pfad).strip()))


def stand_ermitteln(verzeichnis=None, runner=None, papier_pfade=None):
    """Commit und Sauberkeit des Geprueften -- einmal je Pruefung.

    `runner(args, verzeichnis) -> (returncode, stdout)` ist fuer Tests
    injizierbar. Rueckgabe: {"commit", "stand", "rekonstruierbar"}.
    sauber = `git status --porcelain --untracked-files=all` leer (unversionierte
    Dateien zaehlen unabhaengig von `status.showUntrackedFiles`, ignorierte
    nicht); sonst unsauber; git fehlt/kein Repo/Timeout -> stand "unbekannt",
    commit None. Das Repo des Geprueften ist die git-Wurzel von `verzeichnis`
    (CWD des Gegenchecks). Liegt eine Papier-Datei (`papier_pfade`, Originale)
    in einem ANDEREN Repo, ist der Stand "unbekannt"; Papier ausserhalb jedes
    Repos ist kein Konflikt. Jeder Rueckfall schreibt eine stderr-Zeile mit
    Ursache; Unsauber/Unbekannt tragen das Merkmal "Stand nur teilweise
    rekonstruierbar".
    """
    run = runner or _git_standard
    ort = Path(verzeichnis) if verzeichnis else Path.cwd()
    try:
        rc, wurzel, _err = _lauf(run, ["rev-parse", "--show-toplevel"], ort)
        if rc != 0 or not wurzel.strip():
            raise RuntimeError("git rev-parse --show-toplevel rc=%r" % (rc,))
        for pfad in papier_pfade or []:
            pdir = Path(pfad).parent
            prc, pwurzel, perr = _lauf(run, ["rev-parse", "--show-toplevel"], pdir)
            if prc != 0:
                if KEIN_REPO_MELDUNG in perr.lower():
                    continue  # eindeutig ausserhalb jedes Repos: kein Konflikt
                # Jeder andere Fehler (Rechte, safe.directory, ...) ist KEIN
                # "ausserhalb" -- Stand bleibt unbekannt (laut).
                raise RuntimeError(
                    "git rev-parse im Papier-Verzeichnis %s schlug fehl "
                    "(rc=%r: %s)" % (pdir, prc, perr.strip()))
            if not pwurzel.strip():
                raise RuntimeError("git rev-parse im Papier-Verzeichnis %s "
                                   "ohne Wurzel" % (pdir,))
            if _wurzel_norm(pwurzel) != _wurzel_norm(wurzel):
                raise RuntimeError(
                    "Papier %s liegt in anderem Repo (Papier-Wurzel %s, "
                    "CWD-Wurzel %s)" % (pfad, pwurzel.strip(), wurzel.strip()))
        rc, out, _err = _lauf(run, ["rev-parse", "HEAD"], ort)
        if rc != 0 or not out.strip():
            raise RuntimeError("git rev-parse HEAD rc=%r" % (rc,))
        commit = out.strip()
        rc, out, _err = _lauf(run, ["status", "--porcelain", "--untracked-files=all"], ort)
        if rc != 0:
            raise RuntimeError("git status --porcelain rc=%r" % (rc,))
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        sys.stderr.write(
            "[ernte-urteil] Stand unbekannt (%s: %s) in %s -- "
            "Merkmal '%s'.\n" % (type(exc).__name__, exc, ort,
                                  MERKMAL_TEILWEISE))
        return {"commit": None, "stand": "unbekannt",
                "rekonstruierbar": MERKMAL_TEILWEISE}
    if out.strip():
        sys.stderr.write(
            "[ernte-urteil] Stand unsauber (uncommittierte Aenderungen in %s) "
            "-- Merkmal '%s'.\n" % (ort, MERKMAL_TEILWEISE))
        return {"commit": commit, "stand": "unsauber",
                "rekonstruierbar": MERKMAL_TEILWEISE}
    return {"commit": commit, "stand": "sauber",
            "rekonstruierbar": MERKMAL_VOLL}


def beispiel_bauen(finding, prompt_text, pruef_art, pruefung_id,
                   papier=None, stand=None):
    """Ein Langfuse-Item (Form der Anbindung `experiment_backend`:
    **id**/**input**/**expected**/**metadata**) aus EINEM Befund.

    Rueckgabe None, wenn der Befund kein sauberes GO/NO-GO im Text traegt ODER
    aus einem UNSAUBEREN Lauf stammt (rc!=0 / Abbruch) -- ein NO-GO ueberlebt
    solch einen Lauf in gegencheck konservativ, darf aber NICHT als Soll ins
    Testset (Plan §5/§207). Beide Grenzen sind explizit, keine still verworfen.
    Die Item-ID traegt das Dedup-Tripel und macht das Ablegen idempotent.

    W1e: `papier` (Liste {"name","sha256","text"}, ungekuerzt) wandert nach
    `input["papier"]`; `stand` (Rueckgabe von `stand_ermitteln`) nach
    `metadata["commit"/"stand"/"rekonstruierbar"]`. Beide optional (None =
    altes Verhalten). Die Item-ID haengt von beiden NICHT ab.
    """
    verdikt = _sauberes_verdikt(finding)
    if verdikt is None:
        return None
    if not _sauberer_lauf(finding):
        return None
    metadata = {
        "pruefung_id": str(pruefung_id),
        "pruef_art": str(pruef_art),
        "pruef_platz": str(finding.get("pruef_platz")),
        "pruef_versuch": str(finding.get("pruef_versuch")),
        "cli": finding.get("cli"),
        "model": finding.get("model"),
        "ticket": TICKET,
        "etappe": ETAPPE,
    }
    if stand is not None:
        if papier is not None and any(p.get("text") is None for p in papier):
            # Fehlt bei irgendeiner Fassung der Text, ist die Rekonstruktion
            # nie "voll" -- auch nicht bei sauberem git-Stand.
            stand = dict(stand, rekonstruierbar=MERKMAL_TEILWEISE)
        metadata["commit"] = stand.get("commit")
        metadata["stand"] = stand.get("stand")
        metadata["rekonstruierbar"] = stand.get("rekonstruierbar")
    expected = {"verdict": verdikt}
    # Wert: maximal 20.000 Zeichen vom Antwort-ENDE (plus Kuerzungs-Marker).
    # Quelle: gegencheck.RAW_OUTPUT_MAX / _keep_raw; Konsequenz: bei laengeren
    # Antworten fehlt der Anfang. Nur den bereits gescannten Finding-Text
    # uebernehmen, niemals stderr oder Fehlertexte hochladen.
    if finding["raw_output"]:
        expected["begruendung"] = finding["raw_output"]
        expected["begruendung_gekuerzt"] = finding["raw_output_truncated"]
    eingabe = {"prompt": prompt_text}
    if papier is not None:
        # Kein Kuerzen (Plan W1e "Groesse: kein Kuerzen").
        eingabe["papier"] = list(papier)
    return {
        "id": _item_id(_dedup_schluessel(metadata)),
        "input": eingabe,
        "expected": expected,
        "metadata": metadata,
    }


# --------------------------------------------------------------------------- #
# B1/B2 -- der Ernte-Haken (gerufen aus gegencheck.cmd_check, fail-open dort)
# --------------------------------------------------------------------------- #

def ernte_von_gegencheck(befunde, prompt_text, pruef_art, pruefung_id,
                         client=None, tracing_an=None, papier=None,
                         stand_verzeichnis=None, git_runner=None, stand=None):
    """Aus den Gegencheck-Befunden je sauberem GO/NO-GO ein Item ablegen.

    Fail-open ist SACHE DES AUFRUFERS: `gegencheck.cmd_check` faengt jede
    Ausnahme (Muster gegencheck.py:3216-3217). Diese Funktion darf werfen; sie
    aendert NIE einen Exit-Code. Rueckgabe: Zahl der in DIESEM Aufruf
    geschriebenen Items (keine Vorab-Abfrage mehr -- ein zweiter identischer
    Aufruf legt erneut dieselben Items an, aber als Upsert nach fester
    Item-ID, sodass die Item-ZAHL im Datensatz gleich bleibt und 0 nur bei
    Tracing aus, nicht urteil-tragender Pruef-Art oder ohne sauberes Urteil
    zurueckkommt).

    KEIN pruef_art-Filter im Sinne von "nur eine Art" -- plan/audit/kontra gehen
    ALLE mit; nur "smoke" (und ein fehlender Wert) fallen raus, weil sie kein
    Urteil tragen.

    `client=None` bedeutet `experiment_backend.hole_client()`; fehlt eine der
    drei LANGFUSE_*-Variablen, wirft das `VoraussetzungFehlt` mit einer Meldung,
    die nur die NAMEN der Variablen nennt (nie Werte) -- sie laeuft unverändert
    zum Aufrufer durch.

    W1e: `papier` (Papier-Fassungen mit Text) schaltet die Sicherung von
    Papier-Text + Stand ein; `stand_verzeichnis`/`git_runner` steuern die
    einmalige Stand-Ermittlung (Default: CWD, echtes git); ein fertiges
    `stand` (vom Aufrufer beim Festhalten ermittelt) hat Vorrang.
    """
    an = _tracing_an() if tracing_an is None else tracing_an
    if not an:
        # E6a (W-LANGFUSE-UMSTIEG-1, Router-Urteil K2): Tor aus ist KEIN
        # stilles Nichts — genau eine Zeile, damit ein fehlender Schalter nicht
        # als leere Ernte durchgeht. Rueckgabe bleibt 0, der Client wird nie
        # angefasst, der Exit-Code des Gegenchecks bleibt unberuehrt (fail-open
        # beim Aufrufer gegencheck.cmd_check).
        sys.stderr.write(
            "[ernte-urteil] Urteils-Ernte aus: KS_SPUREN_AN nicht gesetzt — "
            "kein Urteil nach Langfuse.\n")
        return 0
    if pruef_art not in URTEIL_ARTEN:
        return 0
    _erntet_alle()

    # Stand einmal je Pruefung, nicht je Befund (nur wenn Papier mitkommt).
    if stand is None and papier is not None:
        stand = stand_ermitteln(stand_verzeichnis, runner=git_runner)

    kandidaten = []
    for f in befunde:
        bsp = beispiel_bauen(f, prompt_text, pruef_art, pruefung_id,
                             papier=papier, stand=stand)
        if bsp is not None:
            kandidaten.append(bsp)
        elif _sauberes_verdikt(f) is not None and not _sauberer_lauf(f):
            # Ein GO/NO-GO aus einem UNSAUBEREN Lauf (rc!=0 / Abbruch) -- in
            # gegencheck ueberlebt ein NO-GO das, hier faellt es. Sichtbar
            # machen statt still verwerfen (P0 keine stillen Limits).
            sys.stderr.write(
                "[ernte-urteil] %s: Urteil %r aus unsauberem Lauf verworfen "
                "(adapter_exit=%r returncode=%r abbruch_grund=%r run_status=%r).\n"
                % (datensatz_name(pruef_art), f.get("verdict"),
                   f.get("adapter_exit"), f.get("returncode"),
                   f.get("abbruch_grund"), f.get("run_status")))
    if not kandidaten:
        sys.stderr.write(
            "[ernte-urteil] %s: kein sauberes GO/NO-GO -- nichts geerntet.\n"
            % datensatz_name(pruef_art))
        return 0

    if client is None:
        client = experiment_backend.hole_client()

    name = datensatz_name(pruef_art)
    experiment_backend.datensatz_sichern(
        name,
        ("SYS-LANGSTACK-01 / E2 -- reale Pruef-Urteile (%s). "
         "input.prompt = der gepruefte Text mit Rollen-/Format-Block "
         "(gegencheck.prompt_mit_format); expected.verdict = GO|NO-GO; "
         "metadata traegt pruefung_id/pruef_art/pruef_platz/pruef_versuch/"
         "cli/model. W1e: input.papier = [{name, sha256, text}] (voller "
         "Papier-Text, ungekuerzt); metadata.commit/stand "
         "(sauber|unsauber|unbekannt)/rekonstruierbar (voll | 'Stand nur "
         "teilweise rekonstruierbar')." % name),
        client=client)
    for bsp in kandidaten:
        experiment_backend.beispiel_ablegen(
            name, bsp["id"], bsp["input"], bsp["expected"], bsp["metadata"],
            client=client)
    sys.stderr.write("[ernte-urteil] %s: %d Urteil(e) geschrieben (Upsert je "
                     "fester Item-ID).\n" % (name, len(kandidaten)))
    return len(kandidaten)


# --------------------------------------------------------------------------- #
# B3 -- Test-Nutzbar-Beleg: Datensatz gegen ein Modell laufen lassen
# --------------------------------------------------------------------------- #

def _verdikt_aus_modell(antwort):
    """Verdikt aus dem Modell-Text -- mit DEMSELBEN Parser wie der Gegencheck
    (`gegencheck.extract_verdict`). KEIN zweiter Parser."""
    verdict, _blockers = gegencheck.extract_verdict(antwort or "")
    return verdict


def vergleiche(pruef_art, cli, modell, client=None, rufe_fn=None):
    """Jedes abgelegte Item erneut einstufen und predicted==soll zaehlen.

    100 % der Items (STICHPROBE_RATE). `rufe_fn(cli, modell, prompt)` ist
    der Modell-Aufruf -- Default `langstack_probe.rufe_modell` (ueber
    cli_adapter.py), Rueckgabe `(antwort, huelle)` mit
    `huelle["meta"]["adapter_exit"]` = Prozess-returncode
    (langstack_probe.py:426-431). Gelesen wird ueber DIESELBE Anbindung wie
    beim Schreiben: `experiment_backend.beispiele_lesen(datensatz_name(...))`;
    `client=None` bedeutet `experiment_backend.hole_client()`.

    Ein FEHLGESCHLAGENER Modell-Lauf liefert bestenfalls ein Torso-Fragment --
    der zaehlt NICHT als Treffer oder Fehltreffer und geht NICHT in `gesamt` ein
    (`gesamt` = nur saubere Laeufe). "Sauber" ist DIESELBE Bedingung wie im
    Ernte-Gate: `_lauf_sauber_aus_feldern` auf `meta` (adapter_exit UND innerer
    returncode UND abbruch_grund UND run_status). Der Torso wird sichtbar als
    eigene Kategorie `lauf_fehler` gefuehrt, kein stiller Default. Rueckgabe:
    dict {gesamt, treffer, unparsbar, lauf_fehler, quote}.
    """
    _erntet_alle()
    if client is None:
        client = experiment_backend.hole_client()
    if rufe_fn is None:
        rufe_fn = langstack_probe.rufe_modell

    name = datensatz_name(pruef_art)
    beispiele = experiment_backend.beispiele_lesen(name, client=client)
    gesamt = 0
    treffer = 0
    unparsbar = 0
    lauf_fehler = 0
    for bsp in beispiele:
        prompt = (bsp.get("input") or {}).get("prompt")
        soll = (bsp.get("expected") or {}).get("verdict")
        if not prompt or soll is None:
            continue
        antwort, huelle = rufe_fn(cli, modell, prompt)
        # Nur ein SAUBERER Modell-Lauf zaehlt -- DIESELBE Bedingung wie das
        # Ernte-Gate (`_sauberer_lauf`) ueber die eine Quelle
        # `_lauf_sauber_aus_feldern`. Frueher pruefte diese Stelle NUR den
        # cli_adapter-Prozess-Exit (adapter_exit); ein Lauf mit adapter_exit==0
        # aber innerem returncode!=0 / run_status=="run_error" / gesetztem
        # abbruch_grund rutschte faelschlich als sauberer Treffer durch
        # (W-LANGSTACK-E2-URTEIL Re-Audit-NO-GO). Ein unsauberer Lauf gilt als
        # Torso -- eigene Kategorie `lauf_fehler`, kein stiller Default, NICHT in
        # gesamt/treffer.
        meta = (huelle or {}).get("meta", {})
        if not _lauf_sauber_aus_feldern(
                meta.get("adapter_exit"),
                meta.get("returncode"),
                meta.get("abbruch_grund"),
                meta.get("run_status")):
            lauf_fehler += 1
            continue
        gesamt += 1
        predicted = _verdikt_aus_modell(antwort)
        if predicted is None:
            unparsbar += 1
        elif predicted == soll:
            treffer += 1
    quote = (treffer / gesamt) if gesamt else 0.0
    return {"gesamt": gesamt, "treffer": treffer, "unparsbar": unparsbar,
            "lauf_fehler": lauf_fehler, "quote": quote}


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def cmd_run(args):
    aus = sys.stdout.write
    cli, _sep, modell = args.run.partition(":")
    if not cli or not modell:
        sys.stderr.write("FEHLER: --run erwartet 'cli:modell' (z. B. %s).\n"
                         % langstack_probe.STANDARD_MODELL)
        return 2
    try:
        erg = vergleiche(args.art, cli, modell)
    except (experiment_backend.VoraussetzungFehlt,
            langstack_probe.VoraussetzungFehlt) as exc:
        # Nur die Namen der fehlenden Variablen stehen in der Meldung, nie
        # Werte (Vertrag experiment_backend.VoraussetzungFehlt).
        sys.stderr.write("FEHLER: %s\n" % exc)
        return 2
    aus("Datensatz : %s\n" % datensatz_name(args.art))
    aus("Modell    : cli=%s model=%s\n" % (cli, modell))
    aus("Beispiele : %d\n" % erg["gesamt"])
    aus("Treffer   : %d\n" % erg["treffer"])
    aus("Unparsbar : %d\n" % erg["unparsbar"])
    aus("Lauf-Fehl.: %d\n" % erg["lauf_fehler"])
    aus("Quote     : %.3f\n" % erg["quote"])
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(
        prog="langstack_ernte_urteil",
        description=("SYS-LANGSTACK-01 / E2 -- reale Pruef-Urteile aus "
                     "gegencheck.py ernten und den Datensatz auf "
                     "Test-Nutzbarkeit pruefen (--run)."))
    p.add_argument("--run", metavar="cli:modell",
                   help="Test-Nutzbar-Beleg: jedes Beispiel erneut einstufen.")
    p.add_argument("--art", choices=URTEIL_ARTEN,
                   help="Pruef-Art / Datensatz fuer --run.")
    args = p.parse_args(argv)
    if args.run:
        if not args.art:
            p.error("--run verlangt --art")
        return cmd_run(args)
    p.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
