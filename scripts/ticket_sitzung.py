#!/usr/bin/env python3
"""Ticket-Sitzung (SYS-SCHLANK-01 W3, E3.2): Wegwerf-Ordner je Ticket.

  Ticket starten und raeumen: `scripts/orca_ticket.py auf|ende` (nutzt dieses Modul als Bibliothek). Die
  frueheren Unterbefehle `auf` (samt `--oeffnen`) und `weg` sind seit E7.11d (#2678) abgehaengt; Auszug:
  `ticket_sitzung_auf_weg_auszug.py` im Skript-Archiv.
  wieder [--kurz]          nur lesend, Exit immer 0: Rolle, Stand-Notiz, Kommentare seit der Notiz, Ordner-Stand des
                           Ticket-Ordners (erste Marke `Wieder:`); `--kurz` fuer Ausloeser (eine gh-Abfrage, 8 s).
                           Bei einem Werkstueck mit `"spiel": true` dazu eine Zeile „Spiele-Wissen“ (ohne gh).
  start <issue-nr> <kurz>  legt <worktrees>/<nr> mit Zweig ticket/<nr>-<kurz> ab origin/main an
  pruefung <nr>            Pruef-Kommentar am Ticket (#3187 W5, Handweg; in Plan-Dokumente wird nicht geschrieben):
                           `--nur-fingerabdruck --plan-doc …` (vor der Pruefung); schreiben mit --station,
                           --pruef-kennung, --plan-doc, --urteil "<pruefer>=<Urteil>", --fundstelle,
                           --einwaende-datei, --fingerabdruck (weicht die Datei ab, wird nichts gesendet), optional
                           --lauf/--antwort-datei/--fuellstand; Nachtrag `--kommentar <id>` mit --fuellstand oder
                           --antwort-datei (aendert nur diese Teile). Doppel-Schutz: Station, Fingerabdruck,
                           Pruef-Kennung. Exit 2 bei Mangel.
  einordnung <nr> --pr <n> [--ordner <pfad>] [--worktrees-dir <pfad>]
                           Pruef-Funde im ks-bau-Antrag gegen alle Audit-Kommentare pruefen;
                           nur bei sauberem Ordner am Antrags-Kopf Status ks-einordnung setzen.
                           Exit 0 gesetzt, sonst 2; schaltet keine Warteschlangen-Sperre ein.
  werkstueck <nr>          Fremd-Weg (W-FREMDKOPIE-1): Grundkopie <Ablage>/<projekt>/_haupt (gh repo clone), einmal
                           fetch + merge --ff-only origin/main, dann `start` dort mit --worktrees-dir <Ablage>/<projekt>.
                           Wiederholbar: Vorhandenes wird uebersprungen, ein unbrauchbarer Rest endet laut mit Pfad.
                           Ablage: Umgebung KS_FREMD_ABLAGE > Fremd-Ordner aus wurzeln.systemorte().
   landen <nr>              Werkzeug-Dateien in kalter-stern halten vor dem Einreihen an; Ausweg: --werkzeug-in-kalter-stern GRUND.
                            Der Grund steht im Antragstext, nicht im Lande-Kommentar (nicht im Fremd-Weg).
                            Ticket, Uebergabe.md und alle Formmaengel pruefen, dann fetch + rebase
                            auf origin/main (zaehlt Rebases), EINE Landung ueber welle_merge.pr_landen:
                             ein PR aus der Uebergabe immer mit "Refs #<nr>". `landen` liest den
                             Schalter `abschluss` nicht, schliesst nie, bietet das Schliessen nicht an
                             und schreibt keine Abschluss-Protokoll-Zeile (E7.10e).
                             Marke wartet-auf-hans mit genau grund:aktivierung als
                            einzigem Grund: nach der Landung nimmt landen beide Marken ab (#1077), das
                             Ticket bleibt offen; Schliessen liegt beim Delegator per `ende`,
                            Labels weg:schlank / rebase:<n>; bei Halt wartet-auf-hans + grund:<wert>
                            Uebergabe (W1b-E1): die zwei Pflicht-Abschnitte `NO-GO-Vermerke` und
                            `Folge von` werden gelesen; je NO-GO-Vermerk schreibt `landen`
                            `fund_bestaetigt` (stimmte 1, stimmte-nicht 0, beobachtung kein Wert)
                            nach Langfuse, fehlende Vermerke meldet es laut, ohne anzuhalten.
                            W2-E2: je Zeile `PR #N uebersehen` / `Ticket #N uebersehen` in `Folge von`
                            schreibt `landen` `fehler_uebersehen` (BOOLEAN, 1) an die Pruefer-Plaetze, die
                            GO sagten (`PR #N`: letztes Audit vor der Landung von PR #N; `Ticket #N`:
                            letztes Audit des Tickets); `umfeld` schreibt nichts;
                            Fehler an Langfuse/gh sind laute Zeilen ohne Halt; im Probelauf nichts.
                            Nach dem Pflicht-Testlauf, vor dem PR: W1a ruft den Abschluss-Baustein
                            (`ticket-<nr>`) und schreibt `landen_tests_gruen` (Tor `KS_SPUREN_AN`,
                            fail-open); nach LANDED/NACHZUG_OFFEN eine LANDE-TELEMETRIE-Zeile am Ticket.
                            W2-E1: danach liest `landen` fail-soft das Merge-Ergebnis frueherer Tickets
                            nach (`langfuse_bewertung.py nachlese`, `merge_tests_gruen`; nur echte
                            Landung, nie `--nur-pruefen`).
  landen <nr> --nur-pruefen
                           faehrt DIESELBE Sitzungs-Pruefreihe (Ticket, Uebergabe,
                           Beispiele, Marken, NO-GO) wie die Landung, aber KEINEN Pflicht-Testlauf;
                           Schrumpf, Grossdatei, gitleaks, Testlisten-Waechter, ruff, Fenster und die
                           Papier-Pruefer laufen als GitHub-Pruefung `ks-vortest` (Abbau-Waechter und
                           Befund-Tests in `ks-papier`) und von Hand ueber die Liste (GL-5 Landung 3 E8,
                           `.pre-commit-config.yaml`, Stufe manual); sammelt alle Maengel und
                           schreibt nichts: kein fetch, kein Rebase, kein PR, keine Marken, kein
                           Kommentar. Fehlende NO-GO-Vermerke zeigt er fertig zum Einfuegen
                           (`fund_bestaetigt` schreibt er im Probelauf nie). Exit 2 bei Maengeln, 0 ohne
                           Maengel ("keine Landungszusage, der Rebase fehlt"). Mit --beispiele-hans-go
                           oder --tests zusammen: Exit 2. Eine gueltige Sitzungs-Abnahme (siehe unten)
                           wertet der Probelauf wie die Landung, ohne etwas zu schreiben.
                           Fehlende Werkzeuge: laut "nicht geprueft", kein Mangel, auch im Endsatz.
                           --ohne-projekt uebergeht die Projekt-Marke mit sichtbarer Probe-Zeile;
                           nur mit --nur-pruefen im Probe-Klon unter _runtime/praxis_lauf/ erlaubt.
  landen <nr> mit Marke projekt:<name>
                           landet das Werkstueck <Ablage>/<projekt>/<nr> (ein mitgegebenes --worktrees-dir gewinnt),
                           Uebergabe.md aus dem Steuer-Ordner, Fremd-Pruefreihe: Ticket, Uebergabe, Beispiele,
                           gitleaks (fehlt es, ist das ein Mangel), Rebase, Testbefehl aus ks-projekt.json
                           (pruefung: gehostet ersetzt den lokalen Lauf durch die GitHub-Pruefung am PR). PR-Text
                            immer `Refs <owner>/kalter-stern#<nr>`; auch im Fremd-Weg kein Schliessen.
                           B10-E4b: M1 gilt fuer alle Projekte unter Bau_System.fremd ausser kalter-stern;
                           Raeumen, Umbenennen und Wiederanlauf nur im M1-Umfang; ohne M1 lesende Obergrenze.
                           Nachlauf nur mit gueltigem Objekt-Feld nach_landen_raeumen; false schaltet ab.
                           Freigabe vom 2026-12-29: https://github.com/Hans-Henschel/kalter-stern/issues/5401#issuecomment-8200766901;
                           landen <nr> --messdaten-liste [PFAD ...] liest dieselbe Auswahl ohne Landung,
                           ohne Dateiablage, fetch oder Pruefreihe; MB/GB sind dezimal.
                           Optionales Feld `nach_landen` (Liste): laeuft nur bei LANDED im Hauptordner des
                           Projekts; Exit != 0, nicht startbar oder ungueltig -> Zeile, Exit 4. Ohne Feld: nichts.
  landen <nr> --papier     Bau-System-Reihe im Steuer-Ordner, wie jeder Landeweg immer Refs (Commits des Steuer-Ordners eines Tickets
                           mit Marke).
  start setzt am Ticket die Marke `laeuft` (gh-Fehler: WARNUNG, kein Abbruch).
  Am Ende erfolgreicher Laeufe von start und landen (gelandet) zieht zuerst `wartet_marke` die Marke
  wartet-auf-hans aus der juengsten Zeile nach (#1083), dann `board_abgleich` das Status-Feld
  von Project 5 aus den Marken (#970); Fehler dort: WARNUNG auf stderr, Exit-Code unveraendert. lage und
  landen --nur-pruefen rufen es nie.
  lage [nr]                nur lesend (SYS-ORCHESTRATOR-01 U1): ohne Nummer eine Zeile je offenes Wurzel-Ticket;
                           mit Nummer der Baum bis zum Blatt (Zustand, PR, Wartet-Marke mit juengster Zeile, Marken, Vorschlag
                           weiter|schließen|öffnen|geparkt|zu) und die Tiefe; je Zeile "Blockiert von" (offene Blocker). Nur `gh issue list|view`, `gh repo view`, `gh api graphql` (PRs der Tickets);
                           Fehler: ABBRUCH auf stderr, Exit 2, keine Teil-Ausgabe

Exit-Codes von landen: 0 gelandet (mit --nur-pruefen: keine Maengel) · 2 blockiert/Konflikt/Test rot/
Maengel · 3 sonstiger Halt · 4 gelandet, aber Nachzug des Hauptordners offen (NACHZUG_OFFEN) oder
Nachlauf `nach_landen` rot/ungueltig (Hauptordner dann aktuell).
Vor JEDER Landung laeuft zuerst der gemeinsame Formblock: Beispiele; Integritaet und Papier (Docwacht,
`papier_check --gate`, Befund-Schutz, Abbau-Waechter), Schrumpf, Grossdatei, gitleaks, Testlisten-Waechter,
ruff und Fenster prueft `landen` nicht mehr (GitHub-Pruefung `ks-vortest` am PR und `ks-papier` in der
Warteschlange, GL-5 Landung 3); der Testlisten-Vergleich laeuft in `ks-tests` der Warteschlange
(`ks-tests-pc.yml:567-640`), nicht in `ks-vortest`. Alle Formmaengel werden gesammelt: Exit 2 vor fetch/Rebase und ohne
Landungs-Antrag. Nach dem Rebase wiederholt sich der Formblock nur bei gesetzter ks-konflikt-Marke UND
erneutem Rebase in diesem Lauf. Der Vortest laeuft danach als GitHub-Pruefung am PR (kein lokaler Testlauf).
Ab dem Rebase erster Mangel = Halt.
`landen --beispiele-hans-go "<Wortlaut>"` prueft Beispiele zunaechst ohne Schreiben und schreibt den
Hans-Go-Kommentar einmal nach gruenem Testlauf vor den PR-Schritten. Kein Kommentar im Probelauf.
Ohne `--beispiele-hans-go` uebergeht `landen` einen ersetzten Beispiel-Block (ohne Kommentar, auch im
Fremd-Weg), wenn die Halte-Tafel `beispiele` auf `semi` oder `aus` steht (CLAUDECODE oder `--tafel-gilt`),
der Nachfolger-Block (gemeinsame Test-Datei) eine Sitzungs-Abnahme mit derselben Stellung traegt und am
Ticket die genannte, nicht zurueckgeholte Protokoll-Zeile mit der Pruefziffer im Grund-Feld steht.
Sonst (Tafel `an` oder unlesbar, Hans-Form, fehlende Zeile) bleibt `--beispiele-hans-go` der Weg.

Keine Sperrtafel, kein Claim. Netz ueber `git fetch` (start, werkstueck, landen), `gh`
(Ticket lesen, Marken) und die Landungs-Funktion (landen).
Basisordner: --worktrees-dir > Umgebung KS_TICKET_WORKTREES > Arbeitsordner-Dach
(Quelle: wurzeln.systemorte(): KS_SYSTEM_ORT, sonst Lage des Hauptordners). KS_WORKTREES_ROOT wirkt hier bewusst
nicht: systemorte() verlangt dort ein vorhandenes Verzeichnis, das Dach darf aber noch fehlen; die Vorgabe wird
darum nur mit KS_SYSTEM_ORT aufgeloest. `basis` liefert die Wurzel immer
ABSOLUT (aufgeloest gegen das Arbeitsverzeichnis beim Aufruf), damit genannte Befehle auch nach
einem spaeteren Ordnerwechsel noch zum Ziel fuehren. Das Repo ist das des Arbeitsverzeichnisses.
"""
import argparse
import codecs
import contextlib
import datetime
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
from collections import Counter
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath

SKRIPTE = Path(__file__).resolve().parent
if str(SKRIPTE) not in sys.path:
    sys.path.insert(0, str(SKRIPTE))
from welle_merge import TICKET_REPO
import git_lesen
import board_abgleich
import absender_vormerkung
import halte_tafel
import lastsicht
import messdaten_raeumen
import pruef_zeilen
import schliessen_gegenprobe
import testgate_klassen
import startkoordination
import wartet_marke
import wurzeln
from sitzung_rolle import (ANFAENGE, VERALTET_ANFAENGE,
                           ROLLE_MANAGER, ROLLE_PLANER, ROLLE_TICKET, ROLLEN, ROLLEN_DELEGATOR,
                           rolle_aus_auftragstext, rolle_veraltet_aus_auftragstext, veraltet_zeile)
from start_hilfe import verborgen_kwargs

# STANDARD_BASIS (Arbeitsordner-Dach) und STANDARD_ABLAGE (Ablage der Fremd-Projekte, ausserhalb jedes
# Git-Baums) werden erst beim Gebrauch aufgeloest (_standard_ort; von aussen ueber __getattr__ lesbar).
_STANDARD_ORTE = {"STANDARD_BASIS": "arbeitsordner_dach", "STANDARD_ABLAGE": "fremd_ordner"}
ARCHIV_VORHABEN_REL = wurzeln.ARCHIV_ORDNER + "/" + wurzeln.REL_VORHABEN.rsplit("/", 1)[-1]   # repo-relativ (git)
GRUNDKOPIE = "_haupt"              # beginnt nicht mit Ziffer: kollidiert nie mit einer Ticket-Nummer
PROJEKT_DATEI = "ks-projekt.json"  # Projekt-Wurzel: `pruefung` (lokal/gehostet), lokal braucht `test`
# SPIELE-BASIS-01 W2 (#5711): Verweise in Auftrag und `wieder`, Wortlaut aus dem Wellen-Plan.
SPIELE_SAMMLUNG = "https://github.com/Hans-Henschel/ks-bau/blob/main/docs/referenz/REFERENZ_Spiele-Wissen.md"
SPIELE_REGEL = ("regeln/bei-spiele-arbeit-spiel-spielidee-prototyp-engine/"
                "regel_spiele_wissen_abruf_2026-12-26_ticket-5711.md")
MARKE_PROJEKT = "projekt:"         # Marke am Ticket: projekt:<name>; <name> wird Repo-Name und Ordner
# W-KSBAU-6 B'1.1 (Plan Festlegung a/c): Papier-Rolle `<Ablage>/kalter-stern/<nr>`; Name ist als projekt:-Marke gesperrt.
# Eigenwert, der Konstanten-Name ist Festlegung des Plans (Quelle der Pfadform: Hauptplan B'2); ein Ordnername, kein Pfad.
PAPIER_PROJEKT = wurzeln.PAPIER_ORDNERNAME
# Werkzeug und Werkstueck sind bei `ks-bau`-Tickets derselbe Ordner (Plan Festlegung c, Quelle der Marke: Hauptplan B'6).
WERKZEUG_PROJEKT = "ks-bau"
# Plan B'2 E1, B'7.3 (a): Vorgabe ist `ks-bau` (Ticket-Ordner aus dem ks-bau-Klon plus Papier-Ordner); leerer oder
# fehlender Schalter KS_TICKET_WEG nutzt diese Vorgabe, `alt` bleibt ausdruecklich waehlbar (Rueckweg je Aufruf).
TICKET_WEG_VORGABE = "ks-bau"
ROLLE_PAPIER = "papier"
ROLLE_WERKSTUECK = "werkstueck"
ZWEIG_PRAEFIX = "ticket/"         # Zweige der Ticket-Sitzung: ticket/<nr>-<kurz> (auch von der Abschluss-Sperre L1 genutzt)
LABEL_WEG = "weg:schlank"          # Ticket-Ordner = schlanker Weg (E3.3)
LABEL_HALT = "wartet-auf-hans"
LABEL_GEPARKT = "geparkt"
LABEL_LAEUFT = "laeuft"            # Ticket-Ordner steht (setzen: start, orca_ticket auf; entfernen: orca_ticket ende)
# Quelle der Testauswahl (W-TESTGATE-KLASSEN-1): testgate_klassen.bau_auswahl(<Ticket-Ordner>) =
# alle Testdateien unter tests/ ausser Datei-Zeilen der Ausnahme-Liste und Infra.
TESTAUSWAHL = "testgate_klassen.bau_auswahl: alle Testdateien ausser Ausnahmen"
EXIT_NACHZUG_OFFEN = 4             # gelandet, Hauptordner-Nachzug offen oder Nachlauf rot (3 = Halt ausserhalb BLOCKED)


def _standard_ort(name):
    """Vorgabe allein aus der Ort-Einstellung bzw. der Lage des Hauptordners; KS_TICKET_WORKTREES und
    KS_FREMD_ABLAGE liest diese Datei selbst (basis/_ablage): ein noch nicht angelegter Ordner ist dort
    erlaubt. Ein unbrauchbares KS_SYSTEM_ORT wirft WurzelFehler (main: Exit 2)."""
    env = {k: v for k, v in os.environ.items() if k in wurzeln.ENV_SYSTEM_ORT}
    return getattr(wurzeln.systemorte(env=env), _STANDARD_ORTE[name])


def __getattr__(name):
    if name in _STANDARD_ORTE:
        return _standard_ort(name)
    raise AttributeError("module %r has no attribute %r" % (__name__, name))


def git(*args, cwd=None, check=True, env=None, errors="strict", roh=False):
    if roh:
        p = subprocess.run(["git", *args], cwd=cwd, capture_output=True,
                           stdin=subprocess.DEVNULL, check=False,
                           env=git_lesen.lese_umgebung(env), **verborgen_kwargs())
        p.stdout = p.stdout.decode("utf-8", errors)
        p.stderr = p.stderr.decode("utf-8", errors)
    else:
        p = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True,
                           encoding="utf-8", errors=errors, stdin=subprocess.DEVNULL, check=False,
                           env=git_lesen.lese_umgebung(env), **verborgen_kwargs())
    if check and p.returncode != 0:
        sys.exit("git %s fehlgeschlagen: %s" % (" ".join(args), (p.stderr or p.stdout).strip()))
    return p


def basis(args):
    """ALTER Ort der Ticket-Ordner (Ordner eines Tickets: `_code_ordner`), IMMER absolut. Quelle in dieser Ordnung: --worktrees-dir >
    Umgebung KS_TICKET_WORKTREES > STANDARD_BASIS. Ein relativer Wert (aus Option oder Umgebung)
    loest sich HIER einmal auf - gegen das Arbeitsverzeichnis beim Aufruf - und der genannte
    Befehl in der Meldung/Auftragsdatei traegt ihn absolut: funktioniert auch dann noch, wenn
    der Nutzer dem Rat folgt, in den Ticket-Ordner zu wechseln."""
    wert = args.worktrees_dir or os.environ.get("KS_TICKET_WORKTREES") or _standard_ort("STANDARD_BASIS")
    return Path(wert).resolve()


def _ablage():
    """Wurzel der Fremd-Projekte, IMMER absolut: Umgebung KS_FREMD_ABLAGE > STANDARD_ABLAGE."""
    return Path(os.environ.get("KS_FREMD_ABLAGE") or _standard_ort("STANDARD_ABLAGE")).resolve()


def _code_ordner(args, nr):
    """Ordner des Tickets an altem oder neuem Ort (`wurzeln.ticket_ordner`); ein ausdrueckliches
    `--worktrees-dir` gilt allein, ohne zweite Suche."""
    alt = basis(args)
    if args.worktrees_dir:
        return alt / str(nr)
    ordner = Path(wurzeln.ticket_ordner(WERKZEUG_PROJEKT, nr, str(alt)))
    return ordner.parent.resolve() / ordner.name


def ticket_weg():
    """Externer Schalter (Plan B'2 E1): ohne Wert oder bei leerem Wert gilt TICKET_WEG_VORGABE (`ks-bau`);
    unbekannt ist ein Fehler, nie ein Ersatzweg. Einziger Leser von KS_TICKET_WEG."""
    wert = os.environ.get("KS_TICKET_WEG") or TICKET_WEG_VORGABE
    if wert not in ("alt", "ks-bau"):
        sys.exit("ABBRUCH: KS_TICKET_WEG=%r; erlaubt sind alt und ks-bau." % wert)
    return wert


def ticket_projekt_pruefen(projekt, weg):
    """E6: Werkzeug und Werkstueck sind nur im ks-bau-Weg dasselbe Repo. `weg` ist der erkannte Weg des
    Tickets (`weg_von()`), bei einem neuen oder wegloses Ticket der Schalter (`ticket_weg()`)."""
    if projekt is not None and _ist_reserviert(projekt, WERKZEUG_PROJEKT) and weg == "alt":
        sys.exit("ABBRUCH: projekt:ks-bau braucht den Weg ks-bau (Ticket-Ordner oder Zweig aus ks-bau, "
                 "bei einem neuen Ticket KS_TICKET_WEG=ks-bau); nichts angelegt.")


_RUHE_KOPF = re.compile(r"<!-- ks-ruht #(\d+) (.+) -->")


_URL_FORM = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*://")
_LAUFWERK = re.compile(r"^[A-Za-z]:(?![^/])")


def _weg_herkunft(adresse):
    """`ks-bau` oder `alt`, wenn der Pfad der origin-Adresse auf `<eigentuemer>/ks-bau[.git]` (auch unter dem
    zweiten Namen aus `wurzeln.CODE_REPO_NAMEN`) oder `<eigentuemer>/kalter-stern[.git]` endet (ohne Gross-/Kleinschreibung); Host und Port zaehlen nicht als
    Eigentuemer-Segment (Runde 7, gc-s1-v0-3). Sonst None."""
    text = adresse.strip().replace("\\", "/")
    if _URL_FORM.match(text):
        pfad = text.split("://", 1)[1].partition("/")[2]
    elif _LAUFWERK.match(text):
        pfad = text[2:]
    elif ":" in text:                                  # scp-Form `git@host:eigentuemer/repo.git`
        pfad = text.split(":", 1)[1]
    else:
        pfad = text
    teile = [t for t in pfad.split("/") if t]
    if len(teile) < 2:
        return None
    name = teile[-1].lower()
    if name.endswith(".git"):
        name = name[:-4]
    if name in wurzeln.CODE_REPO_NAMEN:
        return "ks-bau"
    return "alt" if name == "kalter-stern" else None


class WegGemischt(SystemExit):
    """`weg_von()`: Zweig `ticket/<nr>-*` in beiden Repos, Ruhe-Vermerk ohne ks-bau-Paar. Kennzeichen fuer den
    Hinweis auf `auf --weg ks-bau`; Exit-Vertrag wie jeder andere Abbruch."""

    def __init__(self, text, nr):
        super().__init__(text)
        self.nr = nr


def weg_von(nr, ordner=None, *, git_fn=None, gh_fn=None, klon=None, papier_repo=None,
             papier_ordner=None):
    """Weg eines BESTEHENDEN Tickets: `"ks-bau"`, `"alt"` oder `None` (kein Ordner, kein Zweig: Ticket ohne
    Weg; nur dann darf der Aufrufer auf den Schalter `ticket_weg()` zurueckfallen). Liest die Umgebung nie
    selbst (T7-5). Jeder unklare Fall endet laut vor jeder Wirkung, nie still als `alt` (Plan B'7.3b (b)).

    Mit `ordner`: die eigene Herkunft des Ordners (`git remote get-url origin`) entscheidet, nicht der
    Vergleich mit dem Klon; ein fehlender Klon macht keinen Ordner zu `alt`.
    Ohne `ordner`: (2a) Zweig `ticket/<nr>-*` im ks-bau-Klon (lokal oder auf origin; fehlt der Klon-Ordner, entfaellt
    (2a), ist er nicht lesbar, endet es laut), (2b) Papier-Ordner, (2c) Zweig nur im Papier-Repo: Ruhe-Vermerk
    und Marke `projekt:ks-bau` entscheiden, (2d) jede andere Lage endet laut, (2e) nichts da: `None`.
    `git_fn` und `gh_fn` ersetzen nur die Prozess-Naht, `klon`, `papier_repo` und `papier_ordner` nur die Orte
    der beiden Grundkopien und des Papier-Ordners (Aufrufer mit eigener Naht, Tests); ohne sie gelten
    `grundkopie_von(...)` und `papier_bestand(nr)`. Ohne Ordner zuerst Papier-Ordner und lokale Zweige, origin (Netz) nur,
    wenn lokal nichts steht."""
    nr = str(nr)
    g = git_fn or git
    h = gh_fn or _gh

    def lesen(*args, cwd):
        try:
            p = g(*args, cwd=str(cwd), check=False)
        except OSError as exc:
            return None, str(exc)
        if p.returncode != 0:
            return None, (p.stderr or p.stdout or "Exit %s" % p.returncode).strip()
        return p.stdout, ""

    if ordner is not None:
        ordner = Path(ordner)
        aus, grund = lesen("remote", "get-url", "origin", cwd=ordner)
        adresse = (aus or "").strip()
        weg = _weg_herkunft(adresse) if adresse else None
        if weg is None:
            sys.exit("ABBRUCH: Weg von #%s nicht bestimmbar: %s, Herkunft %s; nichts geaendert"
                     % (nr, ordner, adresse or "unlesbar (%s)" % (grund or "keine origin-Adresse")))
        return weg

    muster = "ticket/%s-*" % nr

    def lokal(repo, wo):
        """True, wenn lokal ein Zweig `ticket/<nr>-*` steht; unlesbar endet laut."""
        aus, grund = lesen("branch", "--list", muster, "--format=%(refname:short)", cwd=repo)
        if aus is None:
            sys.exit("ABBRUCH: Weg von #%s nicht bestimmbar: %s (%s) nicht lesbar: %s; nichts geaendert"
                     % (nr, wo, repo, grund))
        return bool(aus.split())

    def fern(repo, wo):
        """True, wenn origin einen Zweig `ticket/<nr>-*` fuehrt (Netz); unlesbar endet laut."""
        aus, grund = lesen("ls-remote", "--heads", "origin", muster, cwd=repo)
        if aus is None:
            sys.exit("ABBRUCH: Weg von #%s nicht bestimmbar: origin von %s (%s) nicht lesbar: %s; nichts geaendert"
                     % (nr, wo, repo, grund))
        return bool(aus.split())

    # Reihenfolge (cr-6): erst die lokalen Belege (Papier-Ordner, lokale Zweige), origin (Netz) nur, wenn lokal nichts steht
    papier = (Path(papier_ordner) if papier_ordner is not None
              else papier_bestand(nr, papier_repo=papier_repo, git_fn=git_fn))
    if papier.is_dir():                                                # (2b)
        zweig, grund = lesen("rev-parse", "--abbrev-ref", "HEAD", cwd=papier)
        if zweig is not None and re.fullmatch(r"ticket/%s-.+" % re.escape(nr), zweig.strip()):
            return "ks-bau"
        sys.exit("ABBRUCH: Weg von #%s nicht eindeutig: Papier-Ordner %s traegt keinen Ticket-Zweig; nichts geaendert"
                 % (nr, papier))
    klon = Path(klon) if klon is not None else grundkopie_von(WERKZEUG_PROJEKT)
    papier_repo = Path(papier_repo) if papier_repo is not None else grundkopie_von(PAPIER_PROJEKT)
    klon_da = klon.is_dir()
    # Ohne Papier-Ordner werden beide Repos vollstaendig gelesen (lokal und origin), erst dann entscheidet die Lage:
    # ein lokaler Klon-Zweig darf die origin-Abfrage des Papier-Repos nie unterdruecken (Runde 7, gc-s1-v0-1).
    klon_lokal = lokal(klon, "ks-bau-Klon") if klon_da else False
    klon_hat = klon_lokal or (klon_da and fern(klon, "ks-bau-Klon"))
    papier_hat = lokal(papier_repo, "Papier-Repo") or fern(papier_repo, "Papier-Repo")
    if not klon_hat and not papier_hat:
        return None                                                    # (2e)

    def vermerke():
        try:
            daten = json.loads(h("issue", "view", nr, "--json", "labels,comments"))
            namen = {m["name"] for m in daten["labels"]}
            ruhe = []                                     # (Zeitpunkt, Paare) je Ruhe-Vermerk
            for k in daten["comments"]:
                treffer = _RUHE_KOPF.fullmatch(k["body"].split("\n", 1)[0].rstrip("\r"))
                if treffer is not None and treffer.group(1) == nr:
                    zeit = datetime.datetime.fromisoformat(k["createdAt"].replace("Z", "+00:00"))
                    ruhe.append((zeit, treffer.group(2).split()))
            juengst = max((zeit for zeit, _ in ruhe), default=None)
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            sys.exit("ABBRUCH: Weg von #%s nicht bestimmbar: Ticket-Daten unlesbar (%s); nichts geaendert" % (nr, exc))
        sicht = set()
        if MARKE_PROJEKT + WERKZEUG_PROJEKT in namen:
            sicht.add("ks-bau")
        for zeit, paare in ruhe:
            if zeit == juengst:                           # aeltere Vermerke sind ueberholt
                sicht.add("ks-bau" if any(p.startswith(WERKZEUG_PROJEKT + ":") for p in paare) else "alt")
        return sicht

    fundorte = "Zweig im ks-bau-Klon: %s, Zweig im Papier-Repo: %s" % (
        "ja" if klon_hat else "nein", "ja" if papier_hat else "nein")
    if klon_hat and not papier_hat:
        return "ks-bau"                                                # (2a)
    sicht = vermerke()
    if klon_hat:
        if sicht - {"ks-bau"}:                                         # (2d) beide Repos, Vermerk widerspricht (jede gemischte Lage)
            raise WegGemischt("ABBRUCH: Weg von #%s nicht eindeutig: %s, Ruhe-Vermerk ohne ks-bau-Paar; nichts geaendert"
                              % (nr, fundorte), nr)
        return "ks-bau"
    if sicht == {"alt"}:
        return "alt"                                                   # (2c)
    if sicht == {"ks-bau"}:
        return "ks-bau"
    sys.exit("ABBRUCH: Weg von #%s nicht eindeutig: %s, %s; nichts geaendert. Handgriff: Zweige und Ticket pruefen; "
             "steht der Weg fest, den Ruhe-Vermerk `<!-- ks-ruht #%s <Paar> -->` oder die Marke `projekt:ks-bau` "
             "am Ticket nachtragen (Hans' Wort)"
             % (nr, fundorte, "Vermerk und Marke widersprechen sich" if sicht else "kein Ruhe-Vermerk und keine Marke projekt:ks-bau", nr))


def grundkopie_von(projekt):
    """Eine Quelle fuer Grundkopien; Papier nutzt die vorhandene Kopie (E4). Die Regel fuer `ks-bau`
    (alt oder umbenannt) steht in `wurzeln.code_grundkopie`."""
    if _ist_reserviert(projekt, PAPIER_PROJEKT):
        return Path(wurzeln.hauptordner_ort())
    if not _ist_reserviert(projekt, WERKZEUG_PROJEKT):
        return _ablage() / projekt / GRUNDKOPIE          # Fremd-Projekte bleiben beim Alten
    return Path(wurzeln.code_grundkopie(str(_ablage())))


def ks_bau_klon():
    """Vor jeder Anlage: kein Auto-Klon, kein Rueckfall auf das Papier-Repo (E3)."""
    haupt = grundkopie_von(WERKZEUG_PROJEKT)
    if haupt.is_dir() and (haupt / ".git").exists():
        kopf = git("rev-parse", "--abbrev-ref", "HEAD", cwd=str(haupt), check=False)
        if kopf.returncode == 0 and kopf.stdout.strip() == "main":
            return haupt
    sys.exit("ABBRUCH: ks-bau-Klon fehlt oder ist unbrauchbar (kein Git-Ordner auf main): %s; "
             "Handgriff: gh repo clone %s \"%s\"" % (haupt, wurzeln.CODE_REPO, haupt))


def nr_pruefen(nr):
    if not nr.isdigit():
        sys.exit("Issue-Nummer muss eine Zahl sein: %r" % nr)
    return nr


def _ticket_zweige(nr):
    """Lokale und auf origin vorhandene Zweige `ticket/<nr>-*` (leere Liste, wenn keine)."""
    return git("for-each-ref", "--format=%(refname:short)",
               "refs/heads/ticket/%s-*" % nr,
               "refs/remotes/origin/ticket/%s-*" % nr).stdout.split()


def anlegen(args, nr, kurz, ticket_laden=None):
    """Anlage-Kern von `start`: Ordner + Zweig ab origin/main.
    Fetch und nummernunabhaengige Pruefungen vor dem optionalen Ticket-Aufruf.
    Nummernabhaengige Pruefungen vor worktree add; keine automatische Ruecknahme."""
    # --prune: auf dem Remote geloeschte Zweige (z. B. ueber die GitHub-Oberflaeche) sollen nicht als
    # `origin/ticket/<nr>-*` stehen bleiben und den Neustart derselben Nummer blockieren.
    git("fetch", "--prune", "origin")
    git("rev-parse", "--verify", "origin/main^{commit}")
    # Der neue Ort gilt nur aus dem ks-bau-Repo und ohne --worktrees-dir; `alt` bleibt am alten Ort.
    neu_moeglich = not args.worktrees_dir and _ist_ks_bau_ordner(Path.cwd())
    wurzel = basis(args)
    if neu_moeglich:
        _alt, neu = wurzeln.ticket_orte(WERKZEUG_PROJEKT, "0", str(wurzel))
        if neu is not None and wurzeln.umzug_aktiv(WERKZEUG_PROJEKT):
            wurzel = Path(neu).parent
    while not (wurzeln.pfad_steht(wurzel) and wurzel.exists()):
        wurzel = wurzel.parent
    try:
        # Reale Schreibprobe im naechsten existierenden Vorfahren; kein Ticket-Ordner entsteht.
        with tempfile.TemporaryFile(dir=str(wurzel)):
            pass
    except OSError as exc:
        sys.exit("ABBRUCH: Ordner-Wurzel nicht beschreibbar (%s): %s" % (wurzel, exc))
    if ticket_laden is not None:
        issue = ticket_laden()
        nr, kurz = issue["number"], kurzname(issue["title"])
    ordner = _code_ordner(args, nr) if neu_moeglich else basis(args) / nr
    # Auch auf dem Weg `alt` kein zweiter Ordner derselben Nummer am anderen Ort; --worktrees-dir gilt allein.
    andere = [] if args.worktrees_dir else [
        Path(p) for p in wurzeln.ticket_orte(WERKZEUG_PROJEKT, nr, str(basis(args))) if p]
    for pfad in (ordner, *andere):
        if wurzeln.pfad_steht(pfad):
            sys.exit("Ordner existiert schon: %s" % pfad)
    zweig = "%s%s-%s" % (ZWEIG_PRAEFIX, nr, kurz)
    vorhanden = _ticket_zweige(nr)
    if vorhanden:
        sys.exit("Zweig fuer Ticket %s existiert schon: %s - nichts angelegt." % (nr, " ".join(vorhanden)))
    ordner.parent.mkdir(parents=True, exist_ok=True)
    git("worktree", "add", str(ordner), "-b", zweig, "origin/main")
    # Sitzungspapier ab Anlage ausgeschlossen: auch eine vor dem ersten `landen` von Hand geschriebene
    # Uebergabe zaehlt nicht als uncommittete Arbeit.
    _datei_ausschliessen(ordner, UEBERGABE)
    return ordner, zweig


def cmd_start(args):
    nr = nr_pruefen(args.nr)
    kurz = args.kurz or args.kurz_pos
    if not kurz:
        sys.exit("Kurztitel fehlt: start <nr> <kurz> (oder --kurz).")
    ordner, zweig = anlegen(args, nr, kurz)
    print("Ticket-Ordner: %s\nZweig: %s (ab origin/main)" % (ordner, zweig))
    _laeuft_marke(nr, True)
    _board_abgleich()
    return 0


# --- Ticket-Anlage-Kern (E7.11d: Aufrufer ist `orca_ticket.py auf`; der Legacy-`auf` liegt im Archiv) ---

# Zeitlimit je gh-Aufruf: 60 s. Quelle: Netz-Aufruf an GitHub, normal unter 5 s; 60 s deckt einen
# langsamen Link ab, ohne den Aufrufer minutenlang haengen zu lassen. Folge: Abbruch laut, keine Wiederholung.
GH_ZEITLIMIT = 60
# Kurzname maximal 30 Zeichen. Quelle: Eigenwert; haelt Zweig- und Windows-Ordnerpfade lesbar und kurz,
# die Nummer ist der eigentliche Schluessel. Folge: laengere Titel werden an einer Wortgrenze gekuerzt.
KURZ_MAX = 30
AUFTRAG = "Auftrag.md"             # Auftragsdatei im Ticket-Ordner, nie im Commit (siehe _auftrag_schreiben)
STARTER_TICKET_PRAEFIX = "Starter-Ticket:"   # E7.11k: schreibt orca_ticket.py `auf`, liest `wieder`
STARTER_ABFRAGE_ZEIT = 1.3         # s; E7.11k, Quelle und Folge: Docstring `_starter_nummer_abfragen`
SPERR_SATZ = "Auf dem Ticket-Weg gelten keine Dateisperren; Konflikte löst, wer später landet."
# Bausteine der Auftragsdatei ab #758 (Hans 2026-10-31 freigegeben); %s = Ticket-Nummer
LANDEN_SATZ = ("Vor dem Landen `Uebergabe.md` füllen; `landen` prüft die Form selbst zuerst und zeigt alle "
               "Mängel auf einmal. Für eine Prüfung zwischendurch ohne Landung gibt es `%s --nur-pruefen`. "
               "Einen Rebase-Konflikt löst die Sitzung selbst; Status steht nur am Issue.")
FORM_SATZ = ("Schreibweise, Formbefunde der Prüfungen und ähnliche Formsachen löst die Sitzung selbst, ohne "
             "zu fragen; gefragt wird nur bei einem Halt der Halte-Liste in `AGENTS.md`.")
ERSTER_SCHRITT = ("Überblick lesen. Bei einer Initiative, neuen Fähigkeit oder grob formulierten Idee zuerst "
                  "Richtung und offene Fragen mit Hans klären, erst dann planen. Das entfällt bei Reparatur "
                  "mit klarem Ziel, bei einem Unter-Ticket eines geprüften Plans und bei einem Plan-Ticket "
                  "mit abgenommener Ziel-Karte im Ticket-Text (Hans oder Review-Bot mit Beleg und "
                  "vertretung=an zur Entstehungszeit; die geschuetzte Datei ist massgeblich).")
# Pruef-Stufe (SYS-PRUEF-MASS-01, W1): Abschnitt `## Pruef-Stufe` in Auftrag.md; reiner Text, kein gh-Aufruf.
# %s = Anlass-Teil, dann Ticket-Nummer (zweimal). Werkzeug: scripts/pruef_stufe.py (allein pruefbar).
# W6: gemessene Titel-Marke; kein neuer gh-Aufruf und keine Ableitung aus Labels/Body.
PRUEF_ANLASS_TITEL = re.compile(r"(?:^|[\s-])(?:PLAN|Plan):")
PRUEF_STUFE_SATZ = (
    "Stufe beim Start vorschlagen (schreibt nichts): `python scripts/pruef_stufe.py vorschlagen "
    "--rueckholbar ja|nein --reichweite kaum|initiative|uebergreifend%s --dateien-aus Auftrag.md`; "
    "festhalten mit `python scripts/pruef_stufe.py setzen %s --stufe <stufe> --grund \"<Grund>\"`. "
    "Die Start-Meldung nennt Stufe und Grund. Hochstufen jederzeit mit Grund-Zeile; herabsetzen nur "
    "Hans im eigenen Terminal (`python scripts/pruef_stufe.py herabsetzen %s --stufe <stufe> "
    "--grund \"<Grund>\"`) — dafür legt die Sitzung eine Handgriff-Zeile ab "
    "(`python scripts/halte_tafel.py handgriff … --fester-halt urteil`). Feste Halte lesen die Stufe nie; sie gelten in "
    "jeder Stufe gleich. Den Anlass (`--anlass ziel-karte|initiative|neue-faehigkeit|reparatur`) "
    "ergänzt die Sitzung selbst, wenn das Ticket eine Initiative, Ziel-Karte oder neue Fähigkeit ist."
)
# Ziel und Weg (SYS-REGELN-RICHTUNG-01, W3, #4848): Abschnitt `## Ziel und Weg` in Auftrag.md; reiner Text,
# kein gh-Aufruf, kein Platzhalter. Hinweis statt Pruefung: `landen` liest ihn nicht.
ZIEL_WEG_SATZ = (
    "Das Ziel im Ticket-Text gilt; ein dort genannter Weg oder ein Beispiel ist eine Option unter mehreren. "
    "Die Sitzung nennt in ihrer ersten Antwort an Hans `Ziel:` und `Weg/Beispiel (Option):` und trägt beide "
    "direkt unter diesem Abschnitt in ihre `Auftrag.md` ein; `Alternative von außen:` reicht sie nach der "
    "Recherche nach, spätestens vor dem Bau (ohne Warten, ohne Frage). Nennt der Ticket-Text keinen Weg, "
    "entfallen die zweite und die dritte Zeile. Quelle: `AGENTS.md` §„Hans' Wort ist Hypothese, nicht "
    "automatisch Direktive“."
)
# Rolle des Ordners (W-WIEDEREINSTIEG-1 E1, Plan B6/Anhang): Abschnitt `## Rolle` in Auftrag.md, gesetzt von
# `orca_ticket.py auf <nr> --rolle manager|planer|ticket`; Vorgabe
# `ticket`. `wieder` liest ihn, raet nie. Werte und Anfang-Tabelle: scripts/sitzung_rolle.py (E1d, #4834).
ROLLE_ANFANG = {
    ROLLE_MANAGER: "Manager: Du führst dein Projekt als Delegator, delegierst nur und baust und planst nie selbst. "
            "Lies `.opencode/agent/ks-steuer.md` und `gh issue view %s --comments`.",
    ROLLE_PLANER: "Planer: Du führst dieses Ticket als Delegator, delegierst nur und baust und planst nie selbst. "
            "Lies `.opencode/agent/ks-steuer.md` und `gh issue view %s --comments`.",
    ROLLE_TICKET: "Ticket-Sitzung: Du arbeitest dieses Ticket ab. Lies `.opencode/agent/ks-ticket.md` und "
              "`gh issue view %s --comments`.",
}
ROLLE_ANFANG_NAME = (("Manager:", "Manager"), ("Planer:", "Planer"), ("Ticket-Sitzung:", "Ticket-Sitzung"))
LESEPFLICHT = "Lesepflicht vor der ersten Antwort: .opencode/agent/ks-steuer.md"
LESEPFLICHT_TICKET = "Lesepflicht vor der ersten Antwort: .opencode/agent/ks-ticket.md"
LESEPFLICHT_WIEDER = ", dann python scripts/ticket_sitzung.py wieder"
ROLLE_SCHLUSS = " Das gilt für die Haupt-Sitzung dieses Ordners; als Helfer gilt dein Auftrag."
ZUSATZ_UMLAUTE = {"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"}


def kurzname(titel):
    """Kurzname aus dem Ticket-Titel: klein, ASCII, Bindestriche, hoechstens KURZ_MAX Zeichen."""
    t = titel.lower()
    for k, v in ZUSATZ_UMLAUTE.items():
        t = t.replace(k, v)
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode("ascii")
    t = re.sub(r"[^a-z0-9]+", "-", t).strip("-")
    if len(t) > KURZ_MAX:
        gekuerzt = t[:KURZ_MAX]
        t = (gekuerzt.rsplit("-", 1)[0] if "-" in gekuerzt and t[KURZ_MAX] != "-" else gekuerzt).strip("-")
    return t or "ticket"


class GitHubAbfrageFehler(SystemExit):
    """gh-Fehler mit optionalen HTTP-Headern fuer den Audit-Limitweg."""

    def __init__(self, text, header):
        super().__init__(text)
        self.header = header


class GitHubZeitueberschreitung(SystemExit):
    """gh-Zeitablauf; Exit-Vertrag bleibt fuer alle bisherigen Nutzer unveraendert."""


def _gh(*args, zeit=None):
    """gh-Aufruf an der Systemgrenze (Netz): jeder Fehler endet laut, ohne Wiederholung oder Ersatzweg.
    `zeit` = Zeitgrenze in Sekunden; ohne Angabe gilt GH_ZEITLIMIT (nur `wieder --kurz` setzt sie, W-WIEDEREINSTIEG-1)."""
    zeit = GH_ZEITLIMIT if zeit is None else zeit
    edit = args[:2] == ("issue", "edit")
    folge = ("Ticket-Anlage auf GitHub ungewiss; dort pruefen. Kein Ordner angelegt."
             if args[:2] == ("issue", "create") else
             "Ticket unveraendert." if edit else
             "Werkstueck nicht angelegt." if args[0] == "repo" else "Nichts angelegt.")
    import welle_merge as wm                 # EINE gh-Naht (KS_GH_BIN), auch fuer Unterprozesse in Tests
    antwort_header = {}
    # gh api --include liefert Header auch bei HTTP-Fehlern. Nur der
    # Audit-Leser fordert sie an; keine Aenderung anderer gh-Verbraucher.
    try:
        # Tickets fest an TICKET_REPO; PR/CI/repo folgen weiter dem Skript-Ordner.
        p = subprocess.run([*wm._gh_befehl(), *args], capture_output=True, text=True, encoding="utf-8",
                           timeout=zeit, cwd=wm.gh_ordner(SKRIPTE), env=wm.gh_umgebung(args), **verborgen_kwargs())
    except FileNotFoundError:
        sys.exit("ABBRUCH: `gh` nicht gefunden - Ticket-Verwaltung nicht erreichbar. %s"
                 % (folge if edit else "Nichts angelegt."))
    except subprocess.TimeoutExpired:
        raise GitHubZeitueberschreitung(
            "ABBRUCH: `gh %s` ohne Antwort nach %d s (Netz?). %s" % (" ".join(args[:2]), zeit, folge))
    if "--include" in args:
        def header_entnehmen(treffer):
            antwort_header.clear()
            for zeile in treffer.group(0).splitlines()[1:]:
                if ":" in zeile:
                    name, wert = zeile.split(":", 1)
                    antwort_header[name.lower()] = wert.strip()
            return ""
        # Bei --slurp steht '[' vor dem ersten und Zeilenumbruch+Komma vor jedem
        # weiteren HTTP-Kopf (echte Form: _runtime/b6_probe_inc.txt); nur die
        # Koepfe entfernen, die JSON-Seitenliste unveraendert lassen.
        # antwort_header behaelt die Koepfe der letzten Seite.
        p.stdout = re.sub(r"(?m)(?:^|(?<=\A\[)|(?<=\n,))HTTP/\d[^\r\n]*\r?\n(?:[^\r\n]+\r?\n)*\r?\n",
                          header_entnehmen, p.stdout)
    if p.returncode != 0:
        raise GitHubAbfrageFehler(
            "ABBRUCH: `gh %s` fehlgeschlagen: %s %s"
            % (" ".join(args[:2]), (p.stderr or p.stdout).strip(), folge),
            antwort_header)
    return p.stdout


class LaeuftNachleseFehler(ValueError):
    """Edit gelang, aber seine Gegenlesung ist unbekannt (nicht: belegter falscher Stand)."""


def _laeuft_aendern_geprueft(nr, setzen, gh):
    """Ein Edit und eine echte Marken-Gegenlesung; Fehler bleiben fuer den Aufrufer sichtbar."""
    nr = str(nr)
    gh("issue", "edit", nr, "--add-label" if setzen else "--remove-label", LABEL_LAEUFT)
    try:
        marken = json.loads(gh("issue", "view", nr, "--json", "labels"))["labels"]
        if not isinstance(marken, list) or not all(
                isinstance(m, dict) and isinstance(m.get("name"), str) for m in marken):
            raise ValueError("Marken-Gegenlesung unlesbar")
    except (Exception, SystemExit) as exc:  # gh-/JSON-Systemgrenze nach erfolgreichem Edit
        raise LaeuftNachleseFehler(str(exc)) from exc
    if any(m["name"] == LABEL_LAEUFT for m in marken) != setzen:
        raise ValueError("Marke laeuft nicht " + ("gesetzt" if setzen else "abgenommen"))


def laeuft_setzen_geprueft(nr, gh=None):
    """Ein Setzpfad fuer auf/start/ruhen und Nachzug. False: inzwischen geschlossen, wieder ab."""
    gh = _gh if gh is None else gh
    _laeuft_aendern_geprueft(nr, True, gh)
    try:
        zustand = json.loads(gh("issue", "view", str(nr), "--json", "state"))["state"]
        if zustand not in ("OPEN", "CLOSED"):
            raise ValueError("Ticket-Zustand nach Setzen unlesbar")
    except (Exception, SystemExit) as exc:
        raise LaeuftNachleseFehler(str(exc)) from exc
    if zustand == "CLOSED":
        try:
            _laeuft_aendern_geprueft(nr, False, gh)
        except LaeuftNachleseFehler as exc:
            # CLOSED ist belegt: diese Nachlese-Luecke darf auf nicht weiterstarten lassen.
            raise ValueError("inzwischen geschlossen; Abnahme-Gegenlesung unlesbar: " + str(exc)) from exc
        print("WARNUNG: #%s inzwischen geschlossen; laeuft wieder abgenommen" % nr, file=sys.stderr)
        return False
    return True


def _laeuft_marke(nr, setzen):
    """Marke `laeuft` am Ticket setzen/entfernen. Der Ordner steht bzw. ist geraeumt: ein gh-Fehler
    wird laut als WARNUNG gemeldet, bricht aber nicht ab (Exit-Code bleibt 0)."""
    try:
        if setzen:
            return laeuft_setzen_geprueft(nr)
        _gh("issue", "edit", str(nr), "--remove-label", LABEL_LAEUFT)
    except (SystemExit, OSError, ValueError, KeyError, TypeError) as exc:
        ursache = exc.code if isinstance(exc, SystemExit) else str(exc)
        print("WARNUNG: Marke %s an Ticket #%s nicht %s: %s - %s" % (
            LABEL_LAEUFT, nr, "gesetzt" if setzen else "entfernt", ursache,
            "der Ordner steht trotzdem." if setzen else "der Ordner ist trotzdem geraeumt."),
            file=sys.stderr)


def _wartet_abgleich():
    """Marke wartet-auf-hans aus der juengsten Zeile "Wartet auf Hans" nachziehen (#1083, scripts/wartet_marke.py).
    Ein Fehler (gh, JSON, Netz, Obergrenze) wird laut als WARNUNG gemeldet, bricht aber nie ab."""
    # B'7.3 (e): beide Abfragen ausdruecklich am TICKET_REPO, nie am ks-bau-cwd.
    # E1: nach dem Offen-Abgleich das Netz fuer geschlossene Nachzuegler ab NETZ_AB.
    # Beide Wege melden Fehler nur laut; ein ausgefallener Offen-Abruf legt das Netz nicht still.
    for abgleich in (wartet_marke.abgleichen, wartet_marke.geschlossene_abgleichen):
        try:
            erg = abgleich(_gh, repo=TICKET_REPO)
        except (SystemExit, OSError, ValueError) as exc:
            ursache = exc.code if isinstance(exc, SystemExit) else str(exc)
            print("WARNUNG: Wartet-Marken-Abgleich nicht gelaufen: %s - die Arbeit ist davon unberuehrt." % ursache,
                  file=sys.stderr)
            continue
        for zeile in wartet_marke.meldungen(erg):
            if zeile.startswith("WARNUNG: "):
                print("WARNUNG: Wartet-Marke: %s" % zeile[len("WARNUNG: "):], file=sys.stderr)
            else:
                print("Wartet-Marke: %s" % zeile)


def _zu_hans_abgleich():
    """Zaehlung "durchgewinkt / geaendert / offen", hoechstens einmal je 24 h (#1348, W-RG-3b,
    scripts/zu_hans.py `taeglich`). Nur lesen und das Protokoll anhaengen: ein Fehler wird laut als WARNUNG gemeldet,
    bricht aber nie ab und aendert den Exit-Code nicht. Testsperre: Umgebungsvariable KS_ZU_HANS_GESPERRT."""
    import zu_hans
    if os.environ.get(zu_hans.SPERR_VARIABLE):
        return                                       # Testlauf: kein gh-Aufruf (tests/conftest.py setzt die Sperre)
    try:
        protokoll = str(Path(wurzeln.hauptordner_ort()) / zu_hans.PROTOKOLL_NAME)
        zeilen = zu_hans.taeglich(protokoll, repo=TICKET_REPO)     # B'7.3 (e): Zaehlung am Ticket-Repo, nie am cwd
    except (Exception, SystemExit) as exc:          # Systemgrenze (gh, JSON, Datei): nie die Arbeit abbrechen
        print("WARNUNG: Zu-Hans-Lauf nicht gelaufen: %s: %s - die Arbeit ist davon unberuehrt."
              % (type(exc).__name__, exc.code if isinstance(exc, SystemExit) else exc), file=sys.stderr)
        return
    for text, warnung in zeilen:
        print(text, file=sys.stderr if warnung else sys.stdout)


def _board_abgleich():
    """Zuerst die Marke wartet-auf-hans aus der Zeile nachziehen (#1083), dann das Status-Feld von Project 5 aus
    den Marken (#970, scripts/board_abgleich.py), danach die Zu-Hans-Zaehlung (#1348). Nur Anzeige: ein Fehler
    (gh, JSON, Netz) wird laut als WARNUNG gemeldet, bricht aber nie ab und aendert den Exit-Code nicht."""
    _wartet_abgleich()
    _board_status_abgleich()
    _zu_hans_abgleich()


def _board_status_abgleich():
    try:
        erg = board_abgleich.abgleichen(_gh)
    except (SystemExit, OSError, ValueError) as exc:     # ValueError deckt JSON-Fehler und unerwartete Antworten
        ursache = exc.code if isinstance(exc, SystemExit) else str(exc)
        print("WARNUNG: Board-Abgleich (Status-Feld Project 5) nicht gelaufen: %s - die Arbeit ist davon "
              "unberuehrt." % ursache, file=sys.stderr)
        return
    for zeile in board_abgleich.meldungen(erg):
        print("WARNUNG: Board-Abgleich: %s" % zeile, file=sys.stderr)
    if erg.gesetzt:
        print("Board-Abgleich: %d Status-Felder nachgezogen." % erg.gesetzt)


def _issue_finden(nr):
    try:
        daten = json.loads(_gh("issue", "view", nr, "--json", "number,title,body,state,url,labels"))
    except json.JSONDecodeError as exc:
        sys.exit("ABBRUCH: gh lieferte ungueltiges JSON fuer Ticket #%s: %s. Nichts angelegt." % (nr, exc))
    if not isinstance(daten, dict):
        sys.exit("ABBRUCH: gh lieferte kein Ticket-Objekt fuer #%s. Nichts angelegt." % nr)
    if str(daten.get("number")) != nr:
        sys.exit("ABBRUCH: gh lieferte kein Ticket #%s. Nichts angelegt." % nr)
    if str(daten.get("state", "")).upper() != "OPEN":
        sys.exit("ABBRUCH: Ticket #%s ist nicht offen (%s). Nichts angelegt." % (nr, daten.get("state")))
    daten["number"] = nr
    return daten


DRINGLICHKEIT_WERTE = ("d1", "d2", "d3")             # Skala: regel_ticket_start_auftrag_mini, „Dringlichkeit“
NOTWENDIGKEIT_WERTE = ("muss", "soll", "kann")       # Wert der Unter-Tickets (SYS-TRIAGE-01)


def _issue_anlegen(titel, ziel, dringlichkeit=None, projekt=None, eltern=None):
    marke = ["--label", "dringlichkeit:" + dringlichkeit] if dringlichkeit else []
    if projekt:
        marke += ["--label", MARKE_PROJEKT + projekt]
    # SYS-TICKET-DOPPEL-01: `eltern` haengt das neue Ticket in EINEM Schritt als Unter-Ticket an
    # (`gh issue create --parent <nr>`, gh 2.95, im Repo ueber `worker_ideen.py` im Einsatz); ohne
    # `eltern` bleibt die Argumentliste unveraendert.
    # Scheitert die Anlage, reicht diese Stelle den gh-Fehler nur durch: den Reparaturweg fuer die
    # Verknuepfung traegt EINE Stelle im echten Weg, `Naht.ticket_holen()` in scripts/orca_ticket.py
    # (Befund 1 - hier fing ein `except SystemExit` den `Abbruch` aus `gebunden()` nie ab).
    eltern_teil = ["--parent", str(eltern)] if eltern is not None else []
    roh = _gh("issue", "create", "--title", titel, "--body", ziel or "", *marke, *eltern_teil)
    url = roh.strip().splitlines()
    treffer = re.search(r"/issues/(\d+)\s*$", url[-1]) if url else None
    if not treffer:
        sys.exit("ABBRUCH: Ticket-Nummer aus der gh-Antwort nicht lesbar (%r). Pruefen, ob das Ticket "
                 "trotzdem entstanden ist; kein Ordner angelegt." % "\n".join(url))
    return {"number": treffer.group(1), "title": titel, "body": ziel or "", "state": "OPEN",
            "url": url[-1].strip(), "labels": [{"name": MARKE_PROJEKT + projekt}] if projekt else []}


def _ist_reserviert(projekt, name):
    """Kanonischer Namensvergleich fuer die reservierten Namen (`PAPIER_PROJEKT`, `WERKZEUG_PROJEKT`): ohne
    Gross-/Kleinschreibung und ohne Punkt/Leerzeichen am Ende (Windows ignoriert beides; `<Ablage>/KS-Bau/<nr>` und
    `<Ablage>/ks-bau/<nr>` sind derselbe Ordner)."""
    return projekt.rstrip(". ").casefold() == name.rstrip(". ").casefold()


def _projekt_aus_marken(namen, nr):
    """Projekt-Name aus den Marken-Namen eines Tickets, None ohne Marke. Zwei `projekt:`-Marken oder ein
    Name, der kein Repo- und Ordnername sein kann: ValueError."""
    treffer = [n[len(MARKE_PROJEKT):] for n in namen if n.startswith(MARKE_PROJEKT)]
    if len(treffer) > 1:
        raise ValueError("Ticket #%s traegt mehrere projekt:-Marken (%s)" % (nr, ", ".join(treffer)))
    # Letztes Zeichen nie `.`: ein Punkt am Ende ist unter Windows kein Ordnername (`ks-bau.` = `ks-bau`).
    if treffer and not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9_-])?", treffer[0]):
        raise ValueError("Marke an Ticket #%s nennt keinen gueltigen Projekt-Namen: %r" % (nr, treffer[0]))
    if treffer and _ist_reserviert(treffer[0], PAPIER_PROJEKT):
        raise ValueError("Marke an Ticket #%s: %r ist der Papier-Name und kann kein Fremd-Projekt sein"
                         % (nr, treffer[0]))
    return treffer[0] if treffer else None


def _issue_projekt(issue):
    """Projekt eines gelesenen Tickets; ein Marken-Mangel endet laut."""
    namen = [l.get("name") if isinstance(l, dict) else str(l) for l in issue.get("labels") or []]
    try:
        return _projekt_aus_marken(namen, issue["number"])
    except ValueError as exc:
        sys.exit("ABBRUCH: %s." % exc)


def _ticket_projekt(nr):
    """Marke `projekt:<name>` des Tickets <nr> lesen: Name oder None. gh-Fehler und Marken-Mangel enden laut."""
    try:
        daten = json.loads(_gh("issue", "view", nr, "--json", "labels"))
    except json.JSONDecodeError as exc:
        sys.exit("ABBRUCH: gh lieferte ungueltiges JSON fuer Ticket #%s: %s." % (nr, exc))
    if not isinstance(daten, dict):
        sys.exit("ABBRUCH: gh lieferte kein Ticket-Objekt fuer #%s." % nr)
    return _issue_projekt(dict(daten, number=nr))


def _bau_repo():
    """Ticket-Repo, unabhaengig vom Repo des Skript-Ordners (B′3 E15)."""
    return TICKET_REPO


def _projekt_repo(projekt):
    """`<owner>/<projekt>`: Eigentuemer wie das Bau-System-Repo, kein Register im Bau-System."""
    return _repo_von(_bau_repo(), projekt)


def _repo_von(bau_repo, projekt):
    """Reine Namensbildung aus schon bekanntem Bau-System-Repo - kein Netzaufruf."""
    return "%s/%s" % (bau_repo.split("/")[0], projekt)


def _projekt_repo_erreichbar(projekt):
    """Repo-Name des Projekts; ein nicht erreichbares Repo endet laut (`_gh`)."""
    repo = _projekt_repo(projekt)
    _gh("repo", "view", repo, "--json", "name")
    return repo


def _werkstueck_pfad(projekt, nr):
    """`<Ablage>/<projekt>/<nr>`; nur der Papier-Name kennt zusaetzlich `<Ort>/kalter-stern/<nr>`."""
    if projekt != PAPIER_PROJEKT:
        return _ablage() / projekt / nr
    return Path(wurzeln.ticket_ordner(PAPIER_PROJEKT, nr, str(_ablage())))


def _papier_orte(nr):
    """Alle Papier-Orte des Tickets (alt, ggf. neu), ohne Auswahl und ohne Abbruch."""
    return [Path(p) for p in wurzeln.ticket_orte(PAPIER_PROJEKT, nr, str(_ablage())) if p]


def papier_pfad(nr):
    """Papier-Ordner des Tickets (alter oder neuer Ort); Delegation, damit es nur EINE Pfadform gibt.
    Fehlt er, nennt der Umzugs-Schalter den Anlage-Ort; wer nichts anlegt, nimmt `papier_bestand()`."""
    return _werkstueck_pfad(PAPIER_PROJEKT, nr)


def papier_bestand(nr, *, papier_repo=None, git_fn=None):
    """Such-, Ruhe- und Raeum-Wege, ohne Umzugs-Schalter: der vorhandene Papier-Ordner, sonst der bei Git
    registrierte Ort, sonst der alte. Zwei vorhandene Ordner sind ein WurzelFehler."""
    orte = _papier_orte(nr)
    vorhanden = [p for p in orte if wurzeln.pfad_steht(p)]
    if len(vorhanden) > 1:
        raise wurzeln.WurzelFehler("Papier-Ordner zu #%s steht an beiden Orten: %s UND %s - von Hand klaeren, "
                                   "nichts wird geraten." % (nr, vorhanden[0], vorhanden[1]))
    if vorhanden:
        return vorhanden[0]
    if len(orte) > 1:
        repo = Path(papier_repo) if papier_repo is not None else grundkopie_von(PAPIER_PROJEKT)
        if wurzeln.pfad_steht(repo / ".git"):
            p = (git_fn or git)("worktree", "list", "--porcelain", "-z", cwd=str(repo), check=False)
            if p.returncode != 0:
                raise wurzeln.WurzelFehler("Git-Registrierung im Papier-Repo %s nicht lesbar: %s"
                                           % (repo, (p.stderr or "").strip()))
            registriert = {_norm_ort(z[9:]) for z in p.stdout.split("\0") if z.startswith("worktree ")}
            for ort in orte:
                if _norm_ort(ort) in registriert:
                    return ort
    return orte[0]


def papier_ordner_von(ordner):
    """L6 (B'4.2): Papier-Ordner eines Ticket-Ordners — die EINE Aufloesungsstelle.

    Ordner aus `kalter-stern`: unveraendert der Ordner selbst. Fuer `ks-bau`
    gilt `wurzeln.papier_basis` einschliesslich `KS_PAPIER_ROOT` (B'6.8).
    Auch ein Umgebungswert muss ein eigener Arbeitsbaum des Papier-Repos
    auf demselben Ticket-Zweig sein; Fehler enden laut, ohne Rueckfall."""
    ordner = Path(ordner)
    if not _ist_ks_bau_ordner(ordner):
        return ordner
    zweig = git("rev-parse", "--abbrev-ref", "HEAD", cwd=str(ordner), check=False)
    name = zweig.stdout.strip() if zweig.returncode == 0 else ""
    treffer = re.fullmatch(re.escape(ZWEIG_PRAEFIX) + r"(\d+)-.+", name)
    nr = treffer.group(1) if treffer is not None else None
    if nr is None or _ticket_ordner_zweig(ordner, nr) is None:
        sys.exit("ABBRUCH: ks-bau-Ordner %s traegt keinen Ticket-Zweig %s<nr>-...; "
                 "Papier-Ordner nicht bestimmbar." % (ordner, ZWEIG_PRAEFIX))
    # Meldungstexte nennen die Orte ohne Auswahl: `papier_pfad()` wuerfe bei doppeltem Papier selbst.
    erwartet = lambda: " oder ".join(map(str, _papier_orte(nr)))
    try:
        pfad = Path(wurzeln.papier_basis(workspace_root=str(ordner.resolve())))
        haupt = wurzeln.systemorte().hauptordner
    except wurzeln.WurzelFehler as exc:
        sys.exit("ABBRUCH: Papier-Ordner zu Ticket #%s (KS_PAPIER_ROOT/papier_root): %s "
                 "(erwarteter Papier-Ordner %s)" % (nr, exc, erwartet()))
    # E11 prueft die Auto-Erkennung. Umgebungswerte haben dort Vorrang und
    # brauchen hier zusaetzlich denselben Repo-/Zweig-Vertrag fuer die Landung.
    if _ticket_ordner_zweig(pfad, nr) != name:
        befund = git("rev-parse", "--abbrev-ref", "HEAD", cwd=str(pfad), check=False)
        zweig_name = befund.stdout.strip() if befund.returncode == 0 else ""
        sys.exit("ABBRUCH: KS_PAPIER_ROOT/papier_root: Papier-Ordner %s zu %s (Ticket #%s) "
                 "steht auf Zweig %s statt %s; erwarteter Papier-Ordner %s; "
                 "fremde Papiere werden nicht geprueft." % (
                      pfad, ordner, nr, zweig_name or "(kein Git-Arbeitsordner)", name,
                      erwartet()))
    befund = git("rev-parse", "--path-format=absolute", "--git-common-dir", "--show-toplevel",
                 cwd=str(pfad), check=False)
    daten = befund.stdout.strip().splitlines() if befund.returncode == 0 else []
    repo = git("rev-parse", "--path-format=absolute", "--git-common-dir",
               cwd=str(haupt), check=False)
    if (len(daten) != 2 or repo.returncode != 0 or not repo.stdout.strip()
            or _norm_ort(daten[0]) != _norm_ort(repo.stdout.strip())
            or _norm_ort(daten[1]) != _norm_ort(pfad)
            or _norm_ort(pfad) == _norm_ort(ordner)):
        sys.exit("ABBRUCH: KS_PAPIER_ROOT/papier_root: Papier-Ordner %s zu %s gehoert "
                 "nicht zum erwarteten Papier-Repo %s (erwarteter Papier-Ordner %s); nichts gelandet." % (
                     pfad, ordner, haupt, erwartet()))
    return pfad


def _norm_ort(pfad):
    return os.path.normcase(os.path.realpath(str(pfad)))


def rolle_von_pfad(nr, pfad):
    """Aufgabe eines Fundes zu Ticket `nr`, allein aus dem normierten Pfad: einer der Papier-Orte heisst
    `papier`, jeder andere Fund `werkstueck` (Plan Festlegung b). Beide Orte zugleich ist hier kein Abbruch."""
    papiere = {_norm_ort(p) for p in _papier_orte(nr)}
    return ROLLE_PAPIER if _norm_ort(pfad) in papiere else ROLLE_WERKSTUECK


def _exclude_pfad(ordner):
    """Gemeinsame Ausschlussliste des Worktree-Satzes (`info/exclude` des gemeinsamen Git-Ordners)."""
    pfad = Path(git("rev-parse", "--git-path", "info/exclude", cwd=str(ordner)).stdout.strip())
    return pfad if pfad.is_absolute() else Path(ordner) / pfad


def _datei_ausschliessen(ordner, name):
    """Lokales Sitzungspapier wie Auftrag.md aus normalen Commits heraushalten."""
    pfad = _exclude_pfad(ordner)
    zeile = "/" + name
    alt = pfad.read_text(encoding="utf-8") if pfad.is_file() else ""
    if zeile not in alt.splitlines():
        pfad.parent.mkdir(parents=True, exist_ok=True)
        pfad.write_text(alt + ("" if alt.endswith("\n") or not alt else "\n") + zeile + "\n", encoding="utf-8")


def _ziel_text(body):
    """Issue-Text als Ziel: außen Leerraum weg; eine Überschrift „## Ziel“ nur an erster Stelle
    entfernt (das Webformular-Template beginnt selbst damit). Eine Zeile, die der Rollen-Leser als
    Überschrift nähme („## Rolle“), wird zu „### Rolle“ (#6243); sonst bleibt der Text unverändert."""
    from nachzug import planer_steuerzeilen_entfernen
    text = planer_steuerzeilen_entfernen(body.replace("\r\n", "\n"), leerzeile_danach=True).strip()
    text = re.sub(r"\A##[ \t]+Ziel[ \t]*(?:\n|\Z)", "", text).strip()
    return re.sub(r"^## Rolle$", "### Rolle", text, flags=re.MULTILINE)


def _werkstueck_abschnitt(projekt, nr, verweis):
    """Abschnitt „Werkstück“ der Auftragsdatei eines Tickets mit Marke: Pfad, Repo, Graph-Aufruf."""
    pfad = _werkstueck_pfad(projekt, nr)
    return ("## Werkstück\nGebaut wird im Werkstück `%s`, Repo `%s`; dieser Ordner bleibt Steuer-Ordner für Plan, "
            "Uebergabe.md und Ticket. Der Graph läuft mit `python scripts/graph_starter.py … --workspace-root \"%s\" "
            "--build-out-dir \"%s\" --test-path \"%s\" "
            "--plan-modell \"<PLAN-AUTOR-MODELL>\"`. "
            "Den Platzhalter durch das Modell ersetzen, das den Plan geschrieben hat; "
            "ohne Plan-Schreibauftrag ist diese Angabe bei Kontra, Treue oder Plan-Gegencheck Pflicht. "
            "Nur wenn kein Plan-Autor-Modell angegeben werden kann: "
            "`--plan-modell keins --plan-modell-grund \"<Grund im Wortlaut>\"`; "
            "der Grund steht dann in der Lauf-Zeile am Ticket. "
            "Mit `--plan-auftrag` entfällt `--plan-modell`; stattdessen wird das Schreib-Modell verwendet.\n(%s)\n\n"
            % (pfad, _projekt_repo(projekt), pfad, pfad, pfad / "tests", verweis))


def _papier_abschnitt(nr, zweig, pfad):
    """Plan B'2.2, B'4: Papier-Ort und Zwei-Schritt-Landung im Auftrag."""
    return ("## Papier\nPapier zu Ticket #%s: `%s`, Repo `Hans-Henschel/kalter-stern`, "
            "Zweig `%s`.\nLanden in zwei Schritten: zuerst "
            "`python scripts/ticket_sitzung.py landen %s` (Code), danach "
            "`python scripts/ticket_sitzung.py landen %s --papier` (dieses Papier).\n\n"
            % (nr, pfad, zweig, nr, nr))


def _spiel_warnung(werkstueck):
    return "Spiele-Wissen: %s in %s nicht lesbar" % (PROJEKT_DATEI, werkstueck)


def _spiel_feld(roh):
    """Feld `spiel` aus dem Text einer Projekt-Datei: True/False, None bei kaputtem Inhalt. Fehlendes Feld ist False."""
    try:
        daten = json.loads(roh)
    except ValueError:                                  # kaputtes JSON
        return None
    if not isinstance(daten, dict):
        return None
    spiel = daten.get("spiel", False)                   # schema-optionales Feld
    return spiel if isinstance(spiel, bool) else None


def _spiel_marke(werkstueck):
    """(spiel, warnung): Feld `spiel` aus `ks-projekt.json` auf `origin/main` des Werkstuecks ODER in dessen
    Arbeitsordner (neues Spiel, Marke noch nicht gelandet), rein lesend und ohne Netz. `true` in einer Quelle
    genuegt: (True, None). Warnzeile nur, wenn keine Quelle gueltig lesbar ist oder eine vorhandene kaputt ist;
    sonst (False, None)."""
    quellen = []                                        # je vorhandene Quelle True/False, None = kaputt
    try:
        roh = _wieder_git(werkstueck, "show", "origin/main:" + PROJEKT_DATEI)
        if roh is not None:
            quellen.append(_spiel_feld(roh))
    except UnicodeDecodeError:
        quellen.append(None)
    try:
        quellen.append(_spiel_feld((werkstueck / PROJEKT_DATEI).read_text(encoding="utf-8")))
    except FileNotFoundError:
        pass
    except (OSError, ValueError):                       # nicht lesbar oder keine UTF-8-Datei
        quellen.append(None)
    if True in quellen:
        return True, None
    return False, _spiel_warnung(werkstueck) if not quellen or None in quellen else None


def _hat_spiel_werkstueck(projekt, werkstueck):
    """Nur ein vorhandenes Fremd-Werkstueck traegt eine Projekt-Datei: nicht der Papier-Ordner, nicht `ks-bau`."""
    return (not _ist_reserviert(projekt, PAPIER_PROJEKT) and not _ist_reserviert(projekt, WERKZEUG_PROJEKT)
            and werkstueck.is_dir())


def _spiele_abschnitt(projekt, nr, verweis):
    """Abschnitt „Spiele-Wissen“ der Auftragsdatei, leer ohne Spiel-Marke (Plan SPIELE-BASIS-01 W2-1).
    Warnungen gehen auf stderr: `auf` verspricht genau eine Zeile auf stdout."""
    if projekt is None:
        return ""
    werkstueck = _werkstueck_pfad(projekt, nr)
    if not _hat_spiel_werkstueck(projekt, werkstueck):
        if not (_ist_reserviert(projekt, PAPIER_PROJEKT) or _ist_reserviert(projekt, WERKZEUG_PROJEKT)):
            print("Spiele-Wissen: Werkstück %s nicht gefunden, Marke nicht geprüft" % werkstueck, file=sys.stderr)
        return ""
    spiel, warnung = _spiel_marke(werkstueck)
    if warnung:
        print(warnung, file=sys.stderr)
    if not spiel:
        return ""
    return ("## Spiele-Wissen\n"
            "Dieses Projekt ist ein Spiel. Wissens-Sammlung (Einstieg): %s\n"
            "Lesen aus jedem Ordner: `gh api repos/%s/contents/docs/referenz/"
            "REFERENZ_Spiele-Wissen.md -H \"Accept: application/vnd.github.raw\"`\n"
            "Schritt vor dem Plan: Basis-Abgleich mit dem Vorhaben (dem Plan, falls einer da ist, sonst Ziel und "
            "Rahmen aus diesem Auftrag bzw. dem Ticket-Text), nach `%s`. Legt ein späterer Plan wesentlich mehr "
            "fest, darf der Lauf wiederholt werden.\n"
            "Danach als Ticket-Kommentar: `Spiele-Wissen-Abruf: <JJJJ-MM-TT> · übernommen: <Kennungen|keine> · "
            "ergänzt: <Kennungen|keine> · verworfen: <Kennung mit Grund|keine> · Showcase zuerst: "
            "<Vorschlag|keiner, weil …>`\n"
            "Die Einträge sind Angebot, keine Sperre.\n"
            "(%s)\n\n" % (SPIELE_SAMMLUNG, wurzeln.CODE_REPO, SPIELE_REGEL, verweis))


def _wieder_spiele_zeilen(nr):
    """Hoechstens eine Spiel-Zeile fuer `wieder`, dazu je unlesbarer Projekt-Datei eine Warnzeile; ohne gh.
    Ein Fehler wird zur Warnzeile: die uebrige `wieder`-Ausgabe bleibt."""
    spiel_da, warnungen = False, []
    try:
        for werkstueck in _werkstuecke(nr):
            if not _hat_spiel_werkstueck(werkstueck.parent.name, werkstueck):
                continue
            try:
                spiel, warnung = _spiel_marke(werkstueck)
            except Exception:                           # Systemgrenze: nie ein Abbruch von `wieder`
                spiel, warnung = False, _spiel_warnung(werkstueck)
            spiel_da = spiel_da or spiel
            if warnung:
                warnungen.append(warnung)
    except Exception as exc:                            # Systemgrenze Platte (Ablage-Suche)
        warnungen.append("Spiele-Wissen: Werkstücke nicht lesbar (%s: %s)" % (type(exc).__name__, exc))
    zeile = ["Spiele-Wissen: Dieses Projekt ist ein Spiel. Vor dem Plan Basis-Abgleich nach %s; "
             "Angebot, keine Sperre." % SPIELE_REGEL] if spiel_da else []
    return zeile + warnungen


def _rolle_block(rolle, nr):
    """Abschnitt `## Rolle` samt Leerzeile danach (Wortlaut Plan W-WIEDEREINSTIEG-1, Anhang)."""
    return "## Rolle\n%s%s\n\n" % (ROLLE_ANFANG[rolle] % nr, ROLLE_SCHLUSS)


def _rolle_setzen(ordner, nr, rolle):
    """Bestandsordner: ersetzt nur die Rollen-Zeile, fehlt der Abschnitt, kommt er vor
    `## Erster Schritt`. Nur eindeutige Stellen; Rollen-Pruefung vor atomarem Tausch, kein gh."""
    datei = ordner / AUFTRAG
    # Kein Universal-Newline-Textmodus: auch gemischte Zeilenenden bleiben ausserhalb der Rolle stehen.
    vorher = datei.read_bytes()
    text = vorher.decode("utf-8")
    block = _rolle_block(rolle, nr)
    rollen = list(re.finditer(r"^## Rolle(\r?\n|\Z)", text, re.MULTILINE))
    if len(rollen) > 1:
        sys.exit("ABBRUCH: %s hat mehrere Abschnitte `## Rolle` - Stelle mehrdeutig." % datei)
    if rollen:
        kopf = rollen[0]
        folge = text[kopf.end():].split("\n", 1)[0]
        anfaenge = tuple(anfang for anfang, _ in (*ANFAENGE, *VERALTET_ANFAENGE))
        if not folge.startswith(anfaenge) or "gh issue view %s --comments" % nr not in folge:
            sys.exit("ABBRUCH: %s hat unter `## Rolle` keine bekannte Rollen-Zeile - fremder Abschnitt." % datei)
        zeilenende = kopf.end() + len(folge.rstrip("\r"))
        neu = text[:kopf.end()] + block.split("\n")[1] + text[zeilenende:]
    else:
        stellen = list(re.finditer(r"^## Erster Schritt(\r?\n|\Z)", text, re.MULTILINE))
        if not stellen:
            sys.exit("ABBRUCH: %s hat keinen Abschnitt `## Erster Schritt` - Rolle nicht eingetragen." % datei)
        if len(stellen) > 1:
            sys.exit("ABBRUCH: %s hat mehrere Abschnitte `## Erster Schritt` - Stelle mehrdeutig." % datei)
        stelle = stellen[0]
        if stelle.group(1):
            block = block.replace("\n", stelle.group(1))
        neu = text[:stelle.start()] + block + text[stelle.start():]
    gelesen = rolle_aus_auftragstext(neu)
    if gelesen != rolle:
        sys.exit("ABBRUCH: %s belegt vor dem Tausch Rolle %r statt %r." % (datei, gelesen, rolle))
    griff, pfad = tempfile.mkstemp(prefix=datei.name + ".", suffix=".tmp", dir=str(ordner))
    tmp = Path(pfad)
    getauscht = False
    try:
        os.close(griff)
        tmp.write_bytes(neu.encode("utf-8"))
        shutil.copymode(datei, tmp)
        # Windows-Leser koennen den Tausch kurz sperren; gleiche Werte wie _atomar().
        beginn = time.monotonic()
        erster_fehler = None
        while True:
            try:
                if datei.read_bytes() != vorher:
                    sys.exit("ABBRUCH: %s während des Rollenwechsels geändert - Befehl wiederholen." % datei)
                os.replace(str(tmp), str(datei))
                break
            except PermissionError as exc:
                if erster_fehler is None:
                    erster_fehler = exc
                rest = startkoordination._ERSETZ_KAPPE_S - (time.monotonic() - beginn)
                if rest > 0:
                    time.sleep(min(startkoordination._ERSETZ_PAUSE_S, rest))
                if time.monotonic() - beginn >= startkoordination._ERSETZ_KAPPE_S:
                    raise erster_fehler
        getauscht = True
    finally:
        if not getauscht:
            tmp.unlink(missing_ok=True)


def _pruef_anlass(issue):
    """Optionale Titel-Marke PLAN:/Plan: ergibt initiative, sonst keinen Anlass (W6)."""
    titel = issue.get("title")
    if titel is None:
        return None
    return "initiative" if PRUEF_ANLASS_TITEL.search(titel) else None


def _auftrag_schreiben(ordner, issue, args):
    """Acht Felder (Ziel, Ziel und Weg, Kontext, Landen, Form-Routine, Pruef-Stufe, Rolle, erster Schritt), je mit
    Verweis aufs Ticket; der genannte `landen`-Befehl kommt aus `_befehl` (traegt die gewaehlte
    Wurzel mit); das Feld „Selbstlauf“ ist mit W-RG-9 gefallen. Der Ordnername
    steht in der worktree-gemeinsamen Ausschlussliste `info/exclude`: die Datei bleibt untracked
    und landet in keinem Commit (kein Eintrag in .gitignore, das waere selbst ein Commit-Inhalt)."""
    nr, url = issue["number"], issue["url"]
    verweis = "Ticket #%s · %s" % (nr, url)
    ziel = _ziel_text(issue.get("body") or "") or "(Ticket ohne Beschreibung - Ziel dem Ticket-Titel entnehmen)"
    projekt = _issue_projekt(issue)
    werkstueck = "" if projekt is None else _werkstueck_abschnitt(projekt, nr, verweis)
    spiele = _spiele_abschnitt(projekt, nr, verweis)
    gewaehlt = getattr(args, "rolle", None)        # ohne Angabe (Nachhol-Weg): kein Abschnitt, keine geratene Rolle
    rolle = "" if gewaehlt is None else _rolle_block(gewaehlt, nr)
    # Statischer Text (kein gh): die Stufe wird beim Start vorgeschlagen und am Ticket festgehalten.
    anlass = _pruef_anlass(issue)
    anlass_teil = "" if anlass is None else " --anlass " + anlass
    pruef_stufe = "## Prüf-Stufe\n%s\n(%s)\n\n" % (PRUEF_STUFE_SATZ % (anlass_teil, nr, nr), verweis)
    text = ("# Auftrag zu Ticket #%s: %s\n\n## Ziel\n%s\n\n(%s)\n\n## Ziel und Weg\n%s\n(%s)\n\n"
            "## Kontext\nTicket-Titel: %s\n"
            "Arbeitsordner ist ein Wegwerf-Ordner; gelandet wird per `%s`.\n%s\n(%s)\n\n"
            "## Landen\n%s\n(%s)\n\n## Form-Routine\n%s\n(%s)\n\n%s%s%s%s"
            "## Erster Schritt\n%s\n(%s)\n"
            % (nr, issue["title"], ziel, verweis, ZIEL_WEG_SATZ, verweis,
               issue["title"], _befehl(args, "landen", nr),
               SPERR_SATZ, verweis,
               LANDEN_SATZ % _befehl(args, "landen", nr), verweis,
               FORM_SATZ, verweis, werkstueck, spiele, pruef_stufe, rolle, ERSTER_SCHRITT, verweis))
    if gewaehlt is not None and rolle_aus_auftragstext(text) != gewaehlt:
        sys.exit("ABBRUCH: die Rolle `%s` wird aus dem Auftragstext zu Ticket #%s nicht zurückgelesen; "
                 "%s nicht geschrieben." % (gewaehlt, nr, AUFTRAG))
    (ordner / AUFTRAG).write_text(text, encoding="utf-8")
    _datei_ausschliessen(ordner, AUFTRAG)


def _auftrag_offen(ordner, nr):
    """Ist die Auftragsdatei-Anlage am vorhandenen Ticket-Ordner unvollstaendig: Datei fehlt oder ist
    abgeschnitten/unlesbar, oder ihr Ausschluss-Eintrag in `info/exclude` fehlt? Dann schreibt
    `orca_ticket.py auf <nr>` die Datei; steht alles, laesst es den Auftrag stehen."""
    datei = ordner / AUFTRAG
    try:
        text = datei.read_text(encoding="utf-8")
    except (FileNotFoundError, UnicodeDecodeError):
        return True
    if not text.startswith("# Auftrag zu Ticket #%s: " % nr) or "\n## Erster Schritt\n" not in text:
        return True
    pfad = _exclude_pfad(ordner)
    if not pfad.is_file():
        return True
    return ("/" + AUFTRAG) not in pfad.read_text(encoding="utf-8").splitlines()


def _ticket_ordner_zweig(ordner, nr):
    """Zweig des vorhandenen Ticket-Ordners, wenn <ordner> ein Arbeitsordner auf `ticket/<nr>-*` ist,
    sonst None. Reine Bestandsaufnahme: legt nichts an und aendert nichts."""
    if not ordner.is_dir():
        return None
    zweig = git("rev-parse", "--abbrev-ref", "HEAD", cwd=str(ordner), check=False)
    if zweig.returncode != 0:
        return None                     # kein Git-Arbeitsordner (z. B. ein fremder Ordner)
    name = zweig.stdout.strip()
    return name if re.fullmatch(r"ticket/%s-.+" % re.escape(nr), name) else None


def _befehl(args, unterbefehl, nr):
    """Kopierfaehiger Weiter-Befehl `<unterbefehl> <nr>` (`landen`, `werkstueck`); EINE Quelle fuer
    jeden genannten Befehl. Traegt die Wurzel als Zusatz mit, sobald sie NICHT der Standard ist
    (also aus `--worktrees-dir` ODER aus der Umgebung kam) - sonst fuehrte derselbe Text nach dem
    Ordnerwechsel (Erfolgsmeldung) in den Standardordner statt zum gemeinten Ziel. Nur der
    Standard bleibt ohne Zusatz (gilt in derselben Shell weiter). Genannt wird ABSOLUT das Dach, in
    dem der Ticket-Ordner steht (alter oder neuer Ort), also ueberlebt der Befehl auch Spaet-Zurueckweisung/Ordnerwechsel; doppelten
    Anfuehrungszeichen, sonst zerbricht ein Leerzeichen den Befehl."""
    if args.worktrees_dir or os.environ.get("KS_TICKET_WORKTREES"):
        return '%s %s --worktrees-dir "%s"' % (unterbefehl, nr, _code_ordner(args, nr).parent)
    return "%s %s" % (unterbefehl, nr)


def _commits_vor_main(zweig):
    """Zahl der Commits von <zweig> vor origin/main; None, wenn Git sie nicht liefert (nie als 0 deuten)."""
    p = git("rev-list", "--count", "origin/main..%s" % zweig, check=False)
    try:
        return int(p.stdout.strip()) if p.returncode == 0 else None
    except ValueError:
        return None


def _unterlauf(ordner, *argumente):
    """Eigener Unterbefehl in <ordner> (dessen Git-Repo gilt, siehe Modulkopf); Ausgabe sichtbar, Exit zurueck."""
    return subprocess.run([sys.executable, str(Path(__file__).resolve()), *argumente], cwd=str(ordner)).returncode


def _grundkopie_holen(projekt, haupt):
    """Grundkopie klonen oder die vorhandene pruefen, dann einmal auf origin/main vorspulen. Der Ausschluss
    `/_runtime/` gilt fuer alle Worktrees der Grundkopie (Bau-Reste bleiben aus dem Commit)."""
    if haupt.exists():
        kopf = git("rev-parse", "--abbrev-ref", "HEAD", cwd=str(haupt), check=False)
        if not (haupt / ".git").exists() or kopf.returncode != 0 or kopf.stdout.strip() != "main":
            sys.exit("Unbrauchbarer Rest statt Grundkopie: %s (kein Klon auf main) - von Hand pruefen." % haupt)
    else:
        haupt.parent.mkdir(parents=True, exist_ok=True)
        _gh("repo", "clone", _projekt_repo(projekt), str(haupt))
    git("fetch", "origin", cwd=str(haupt))
    git("merge", "--ff-only", "origin/main", cwd=str(haupt))
    _datei_ausschliessen(haupt, wurzeln.RUNTIME_ORDNER + "/")


def _werkstueck_anlegen(nr, projekt, zweig):
    """Grundkopie + Werkstueck des Tickets; Zweig wie im Steuer-Ordner. Wiederholbar: Fertiges wird
    uebersprungen, ein unbrauchbarer Rest endet laut. Kein Aufraeumen, kein Ersatzweg.

    W-KSBAU-6 B'1.3: gemeinsamer Anlege-Punkt aller Eintritte (CLI `werkstueck`, `Naht.werkstueck_anlegen`,
    `werkstueck_starten`); bei `ks-bau` ist das Werkzeug das Werkstueck, ein dritter Ordner entsteht nie."""
    if _ist_reserviert(projekt, WERKZEUG_PROJEKT):
        sys.exit("ABBRUCH: Werkzeug ist Werkstück (Projekt %r ist das Werkzeug-Repo); kein Ordner unter %s angelegt."
                 % (projekt, _ablage()))
    werkstueck = _werkstueck_pfad(projekt, nr)
    if _ticket_ordner_zweig(werkstueck, nr):
        print("Werkstueck: %s (stand schon)" % werkstueck)
        return werkstueck
    if werkstueck.exists():
        sys.exit("Unbrauchbarer Rest statt Werkstueck: %s (kein Ordner auf ticket/%s-*) - von Hand pruefen."
                 % (werkstueck, nr))
    haupt = grundkopie_von(projekt)
    if _ist_reserviert(projekt, PAPIER_PROJEKT):
        kopf = git("rev-parse", "--abbrev-ref", "HEAD", cwd=str(haupt), check=False) if haupt.is_dir() else None
        if (not (haupt / ".git").exists() or kopf is None
                or kopf.returncode != 0 or kopf.stdout.strip() != "main"):
            sys.exit("Unbrauchbarer Rest statt Papier-Grundkopie: %s (kein Git-Ordner auf main) "
                     "- von Hand pruefen." % haupt)
    else:
        _grundkopie_holen(projekt, haupt)
    kurz = zweig[len("%s%s-" % (ZWEIG_PRAEFIX, nr)):]
    rc = _unterlauf(haupt, "start", nr, kurz, "--worktrees-dir", str(werkstueck.parent))
    if rc != 0:
        sys.exit("`start %s` in %s endete mit Exit %s." % (nr, haupt, rc))
    print("Werkstueck: %s" % werkstueck)
    return werkstueck


def cmd_werkstueck(args):
    nr = nr_pruefen(args.nr)
    projekt = _ticket_projekt(nr)
    if projekt is None:
        sys.exit("ABBRUCH: Ticket #%s traegt keine Marke %s<name> - kein Werkstueck." % (nr, MARKE_PROJEKT))
    ordner = _code_ordner(args, nr)
    zweig = _ticket_ordner_zweig(ordner, nr)
    if zweig is None:
        sys.exit("ABBRUCH: Kein Steuer-Ordner %s auf ticket/%s-* - zuerst "
                 "`python scripts/orca_ticket.py auf %s`." % (ordner, nr, nr))
    _projekt_repo_erreichbar(projekt)
    _werkstueck_anlegen(nr, projekt, zweig)
    return 0


def _werkstuecke(nr):
    """Werkstuecke <Ablage>/*/<nr> und Papier am neuen Ort (nur lesend, Platte statt Marke): sortierte
    Liste, leer wenn keine. Der Code-Ordner `<Ort>/ks-bau/<nr>` zaehlt nie."""
    ablage = _ablage()
    funde = set(ablage.glob("*/%s" % nr)) if ablage.is_dir() else set()
    orte = _papier_orte(nr)
    stehen = [wurzeln.pfad_steht(p) for p in orte]     # auch der alte: `glob` verschluckt Lesefehler
    funde.update(p for p, da in zip(orte[1:], stehen[1:]) if da)
    return sorted(funde)


# Ignorierte Pfade, die `orca_ticket.py ende` als Wegwerf (bekannte Hilfsdatei) durchlaesst.
# Wert: Praefixe/Komponenten/Dateinamen unten; Quelle: Messung 2026-11-13 an den 14 raeumbaren Ordnern und
# docs/tech/LIESMICH_runtime.md "Wegwerf-Ort"; Konsequenz: ein ignorierter Pfad ausserhalb der Liste (z. B.
# refs/locations/bild.png) blockiert das Raeumen, weil `worktree remove` ihn sonst mit loeschte.
# Nachtrag #5153: genau fuenf Formen Kosten-/Zaehl-Telemetrie des Claude-Code-Plugins mtk: `.mtk/metrics/costs.jsonl`,
# `.mtk/metrics/.costs.lock`, `.mtk/metrics/sessions/<id>.json`, `.mtk/sessions/<id>/telemetry.json`, `.claude/analytics.json`
# (Schreiber: cost-tracker.sh, session_store.py, context-guard.sh). Wert + Quelle: Messung 2026-12-20 ueber 26 Ticket-Ordner
# (analytics.json 22x, costs.jsonl/.costs.lock 26x, metrics/sessions/<id>.json 31x, sessions/<id>/telemetry.json 31x), nur diese
# fuenf Formen kommen vor; kein Konsument im Repo; das Plugin liest sie nur fuer den Ordner, in dem es laeuft (session-cost.sh,
# cost-tracker.sh) - mit dem geschlossenen Ordner endet dieser Nutzen. Konsequenz: Ordner mit nur dieser Telemetrie bleiben
# nicht mehr stehen.
# Bewusst nicht: `.mtk/workflows`, `.mtk/config-guard-allow`, `.mtk/sessions/*/compact-*.md` (Inhalt mit Wert); uebrige Dateien
# unter `.mtk/metrics/` (z. B. enforcement-shadow.jsonl, .analytics-error), `.mtk/lessons/`, `.claude/observability/`
# (in keinem Ordner gemessen; bleiben unbekannt).
WEG_WEGWERF_PRAEFIXE = (wurzeln.RUNTIME_ORDNER, ".opencode/node_modules")
WEG_WEGWERF_KOMPONENTEN = ("__pycache__", ".pytest_cache", ".ruff_cache")
WEG_WEGWERF_DATEIEN = (".opencode/package.json", ".opencode/package-lock.json", ".opencode/.gitignore",
                       "Auftrag.md", "Uebergabe.md", ".claude/analytics.json",
                       ".mtk/metrics/costs.jsonl", ".mtk/metrics/.costs.lock")
WEG_WEGWERF_NAMEN = (".write.lock",)
# Endungen: `.prev.md`/`.prev.json` = Laufzeit-Backup, kein Versions-Material, kein Konsument (.gitignore:140-150)
WEG_WEGWERF_ENDUNGEN = (".prev.md", ".prev.json")
# Eine Konstante, beide enge Muster, nur mit Sitzungs-Id in UUID-Form (8-4-4-4-12 Hex, klein; alle 62 gemessenen Faelle):
# `.mtk/sessions/<uuid>/telemetry.json` und `.mtk/metrics/sessions/<uuid>.json` (Pfad vorher normalisiert, fullmatch).
_UUID = "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
WEG_WEGWERF_MTK_TELEMETRIE = re.compile(r"\.mtk/(?:sessions/%s/telemetry\.json|metrics/sessions/%s\.json)" % (_UUID, _UUID))


def _weg_ist_wegwerf(pfad):
    p = pfad.replace("\\", "/").rstrip("/")
    teile = p.split("/")
    return (any(p == x or p.startswith(x + "/") for x in WEG_WEGWERF_PRAEFIXE)
            or any(t in WEG_WEGWERF_KOMPONENTEN for t in teile)
            or p in WEG_WEGWERF_DATEIEN or teile[-1] in WEG_WEGWERF_NAMEN
            or teile[-1].endswith(WEG_WEGWERF_ENDUNGEN)
            or WEG_WEGWERF_MTK_TELEMETRIE.fullmatch(p) is not None)


# --- landen -----------------------------------------------------------------

def _konfig(ordner, zweig, schluessel, wert=None):
    """Zweig-Konfig `branch.<zweig>.<schluessel>`: lesen (wert=None) / setzen / loeschen ('')."""
    key = "branch.%s.%s" % (zweig, schluessel)
    if wert is None:
        return git("config", "--get", key, cwd=str(ordner), check=False).stdout.strip()
    if wert == "":
        git("config", "--unset", key, cwd=str(ordner), check=False)
    else:
        git("config", key, wert, cwd=str(ordner))
    return wert


def _hauptordner(ordner):
    for zeile in git("worktree", "list", "--porcelain", cwd=str(ordner)).stdout.splitlines():
        if zeile.startswith("worktree "):
            return zeile[len("worktree "):].strip()   # erster Eintrag = Hauptordner
    sys.exit("Hauptordner nicht bestimmbar (git worktree list leer).")


def _rebase_laeuft(ordner):
    for name in ("rebase-merge", "rebase-apply"):
        pfad = git("rev-parse", "--git-path", name, cwd=str(ordner)).stdout.strip()
        if (Path(ordner) / pfad).exists():          # absoluter Pfad bleibt absolut
            return True
    return False


class PrUnlesbar(RuntimeError):
    """Der PR-Stand liess sich nicht lesen; das belegt nicht, dass es keinen PR gibt."""


def _pr_lesen(wm, ordner, zweig):
    """Offener PR des Zweigs: {'number', 'labels': [namen], 'kopf': commit}; None = es gibt keinen offenen PR.
    PrUnlesbar bei einem Fehler von `gh` oder einer unlesbaren Antwort."""
    out = wm._gh(["pr", "view", zweig, "--json", "number,state,labels,headRefOid"], str(ordner))
    if out.returncode != 0:
        grund = " ".join((out.stderr or "").split())
        if "no pull requests found" in grund:
            return None
        raise PrUnlesbar("gh pr view Exit %s: %s" % (out.returncode, grund or "ohne Meldung"))
    try:
        daten = json.loads(out.stdout)
    except ValueError as exc:
        raise PrUnlesbar("gh pr view: Antwort ist kein JSON (%s)" % exc) from exc
    if not isinstance(daten, dict) or "state" not in daten:
        raise PrUnlesbar("gh pr view: Antwort ohne PR-Stand")
    if daten["state"] != "OPEN":
        return None
    namen = [l.get("name") if isinstance(l, dict) else str(l) for l in daten.get("labels") or []]
    return {"number": str(daten.get("number", "")), "labels": [n for n in namen if n],
            "kopf": str(daten.get("headRefOid") or "")}


def _halt_labels(wm, ordner, zweig, grund, rebase_n):
    """Halt sichtbar am PR des Zweigs: wartet-auf-hans + grund:<wert> + rebase + weg.
    Beim Grund `konflikt` (Rebase-Konflikt, den die Sitzung selbst loest) setzt es nur
    rebase:<n> + weg:schlank; wartet-auf-hans und grund:konflikt setzt die Sitzung selbst,
    wenn der Konflikt Ziel oder Umfang einer fremden Arbeit aendert (echter Halt 5,
    Hans 2026-11-01, Frage 6). Alte grund:-/rebase:-Labels raeumt es weg.
    Gibt es noch keinen PR, bleibt es bei der lauten Meldung."""
    try:
        pr = _pr_lesen(wm, ordner, zweig)
    except PrUnlesbar:
        pr = None
    if pr is None:
        if grund == "konflikt":
            print("Hinweis: noch kein offener PR fuer %s - Label rebase:%s kann nicht gesetzt werden."
                  % (zweig, rebase_n), file=sys.stderr)
        else:
            print("Hinweis: noch kein offener PR fuer %s - Label %s + grund:%s kann nicht gesetzt werden."
                  % (zweig, LABEL_HALT, grund), file=sys.stderr)
        return
    if grund == "konflikt":
        neu = ["rebase:%s" % rebase_n, LABEL_WEG]
    else:
        neu = [LABEL_HALT, "grund:%s" % grund, "rebase:%s" % rebase_n, LABEL_WEG]
    alt = [n for n in pr["labels"] if (n.startswith("grund:") or n.startswith("rebase:")) and n not in neu]
    fehler = wm.labels_setzen(str(ordner), pr["number"], neu, alt)
    if fehler:
        print("WARNUNG Labels: %s" % fehler, file=sys.stderr)


def _grund_aus_meldung(text):
    t = text.lower()
    if "sperre" in t:
        return "sperre"
    if "rebase noetig" in t or "konflikt" in t:
        return "konflikt"
    return "landung"


def _betroffene_tests(ordner):
    """Testauswahl aus dem Diff gegen origin/main: geaenderte Testdateien plus zu geaenderten
    scripts/<x>.py passende tests/test_<x>*.py - nur Dateien, die laufen (TESTAUSWAHL).
    Ist eine Liste unlesbar oder die Auswahl leer: testgate_klassen.ListenFehler (der Aufrufer
    bricht laut ab, kein stilles "leer")."""
    ordner = Path(ordner)
    auswahl = set(testgate_klassen.bau_auswahl(ordner))
    geaendert = git("diff", "--name-only", "origin/main...HEAD", cwd=str(ordner)).stdout.split()
    treffer = []
    for pfad in geaendert:
        if pfad in auswahl:
            treffer.append(pfad)
        elif pfad.startswith("scripts/") and pfad.endswith(".py"):
            stamm = Path(pfad).stem
            treffer += [t for t in auswahl if t.startswith("tests/test_%s" % stamm) and t.endswith(".py")]
    return sorted({t for t in treffer if (ordner / t).is_file()})


@dataclass
class TestErgebnis:
    """W1a-E2: Ergebnis des Pflicht-Testlaufs. `gruen` = pytest bei gruenem Lauf;
    `anzahl` = Testanzahl aus der pytest-Summenzeile (`_tests_anzahl`, None, wenn
    keine Summe lesbar — das wird laut, nie still als 0 uebernommen); `dauer_s`
    = Laufdauer der Wanduhr. Die Wahrheit der Instanz ist der alte BOOL-Vertrag
    (`wahr` genau dann, wenn der Lauf gruen war): Aufrufer, die mit
    `if _tests_laufen(...)` pruefen, bleiben unveraendert lesbar; die Felder
    sind der Zusatz, kein Fallback."""
    gruen: bool
    anzahl: int | None
    dauer_s: float

    def __bool__(self):
        return self.gruen


# Summen-Zeilen der pytest-Ausgabe: "2 failed, 9 passed, 1 skipped in 1.2s".
TEST_ZUORDNUNG = re.compile(r"(\d+)\s+(error|errors|failed|passed|skipped|xfailed|xpassed)\b")
"""Testarten der pytest-Summenzeile; Deselektiertes laeuft nicht und zaehlt nicht (Quelle: pytest-Ausgabe mit -q)."""


def _tests_anzahl(ausgabe):
    """Testanzahl aus der pytest-Summenzeile, None, wenn sie unlesbar ist (kein
    stiller Ersatzwert — die Meldung sagt „Testanzahl unbekannt“)."""
    if not ausgabe:
        return None
    schluss = ausgabe.strip().splitlines()[-1].strip()
    treffer = TEST_ZUORDNUNG.findall(schluss)
    if treffer:
        return sum(int(zahl) for zahl, _art in treffer)
    return 0 if schluss.startswith("no tests ran") else None


def _testausgabe_durchreichen(roh, text):
    """Kind-Ausgabe 1:1 weiterreichen (W1a Audit Runde 2).

    Rohbytes gehen in den Puffer unter `sys.stdout` (`sys.stdout.buffer`): damit
    schreibt die Kind-Ausgabe unveraendert durch, auch wenn sie `\\r\\n` traegt.
    Ein Text-Write in einen Strom mit Zeilenuebersetzung macht daraus `\\r\\r\\n`.
    Nur wo kein Puffer existiert (reine Text-Attrappen), wird der dekodierte
    Text geschrieben — die laufende Ausgabe bleibt in beiden Wegen erhalten."""
    puffer = getattr(sys.stdout, "buffer", None)
    if puffer is not None:
        puffer.write(roh)
        puffer.flush()
    elif text:
        sys.stdout.write(text)
        sys.stdout.flush()


def _pytest_mitlaufend(cmd, ordner):
    """wait() holt nur das Ende des eigenen Kindes wie subprocess.run, keine Last-Lesung; keine Last-Aufrufe und kein Schlafen.

    Die Startkoordination sitzt NICHT hier, sondern eine Ebene hoeher in `_tests_laufen`
    (Einlass Stelle `landen`, SYS-PCLAST-01 W7 E3, Hans' Entscheid 2026-11-10, Kommentar #1321)."""
    entschluesseln = codecs.getincrementaldecoder("utf-8")("replace")
    stuecke = []
    p = subprocess.Popen(cmd, cwd=str(ordner), stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, bufsize=0,
                         env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    fd = p.stdout.fileno()
    while True:
        block = os.read(fd, 65536)   # gibt zurueck, was da ist - kein Warten auf eine volle Buendelung
        if not block:
            break
        text = entschluesseln.decode(block)
        if text:
            stuecke.append(text)
        _testausgabe_durchreichen(block, text)
    rest = entschluesseln.decode(b"", True)
    if rest:
        stuecke.append(rest)
        _testausgabe_durchreichen(rest.encode("utf-8"), rest)
    rueckgabe = p.wait()
    p.stdout.close()
    return rueckgabe, "".join(stuecke)


def _tests_laufen(ordner, tests):
    """Pflicht-Testlauf (ein pytest): Rueckgabe ist seit W1a-E2 ein `TestErgebnis`
    (gruen, Testanzahl, Dauer) statt nur wahr/falsch.

    Die pytest-Ausgabe laeuft **mit**: jeder Block wird sofort ausgegeben
    (Lebenszeichen langer Laeufe, `regeln/waehrend-ein-helfer-laeuft-oder-zurueckkommt/feedback_lebenszeichen_vor_stoppuhr_2026-10-23.md`)
    und zugleich fuer die Summenzeile mitgesammelt. Nichts wird bis zum Laufende
    zurueckgehalten. Blockweise statt zeilenweise, weil pytest mit `-q` seinen
    Fortschritt als Punkte OHNE Zeilenumbruch schreibt: eine Zeilenschleife
    haelte genau diese Lebenszeichen bis zum Laufende zurueck (gemessen an einem
    2x2-s-Lauf: erster Punkt bei 6,6 s roh gegen 8,1 s zeilenweise). stderr geht
    in denselben Strom, damit die Reihenfolge der Zeilen erhalten bleibt; der
    UTF-8-Zerleger traegt angeschnittene Mehrbyte-Zeichen in den naechsten Block.
    Das Kind bekommt `PYTHONIOENCODING=utf-8` (wie die Nachbaraufrufe
    `_integritaet_pruefen`/`_papier_lauf`): sonst schreibt ein gepipter
    Python-Kind auf Windows in der ANSI-Codepage und zerlegt Umlaute. Die
    Ausgabe wird roh durchgereicht (`_testausgabe_durchreichen`), damit die
    `\\r\\n` des Kindes nicht zu `\\r\\r\\n` verdoppelt werden.
    Die Summenzeile speist `TestErgebnis.anzahl` (unlesbar = None, laut gemeldet,
    nie still als 0)."""
    cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *tests]
    print("Pflicht-Testlauf: %s" % " ".join(tests), flush=True)
    uhr = time.monotonic()
    # SYS-PCLAST-01 W7 E3 (#1670): Stelle landen; wartet ab 80 % Gesamt-CPU (GL-2d);
    # Beobachtung nur Rueckfall SCHWELLE = None (Hans' Entscheid 2026-11-10, #1321 6780510696,
    # Frage (e): auch der Pflicht-Testlauf beim Landen fragt an).
    with startkoordination.einlass("landen", None, set_ordner=str(ordner)):
        rueckgabe, schrift = _pytest_mitlaufend(cmd, ordner)
    dauer_s = time.monotonic() - uhr
    schrift = schrift.strip()
    return TestErgebnis(gruen=rueckgabe == 0, anzahl=_tests_anzahl(schrift), dauer_s=dauer_s)


# Hoechstens 1500 Zeichen der Checker-Meldung im Abbruchtext. Quelle: Eigenwert; die FAIL-Zeilen
# (Fundstelle + Grund) und die Summe passen hinein, ohne das Terminal zu fluten. Folge: laengere
# Ausgaben werden vorn abgeschnitten (der Schluss mit der Summe bleibt), die volle Ausgabe laeuft
# mit `python integrity_check.py --check` im Ticket-Ordner.
INTEGRITAET_TAIL = 1500


def _integritaet_pruefen(ordner):
    """OHNE PRODUKTIONS-AUFRUFER (GL-5 Landung 3 E10b-Rest): `landen` ruft sie nicht mehr; die Integritaet laeuft im
    Vortest (Hook `vortest-integritaet`, beide Wege). Die Funktion bleibt fuer Handlaeufe und Tests.

    Pflicht-Integritaetspruefung im Ticket-Baum (`integrity_check.py --check`, Exit 0 = sauber
    oder nur WARN, 1 = FAIL, 2 = Absturz). Gibt (ok, Text) zurueck; Text = Summenzeile bei ok, sonst
    Grund + Fundstelle (FAIL-Zeilen, sonst Ausgabe-Schluss). Kein Ersatzweg, wenn das Skript fehlt."""
    skript = Path(ordner) / "integrity_check.py"
    if not skript.is_file():
        return False, "integrity_check.py fehlt im Ticket-Ordner %s" % ordner
    p = subprocess.run([sys.executable, str(skript), "--check"], cwd=str(ordner), capture_output=True,
                       text=True, encoding="utf-8", errors="replace",
                       env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    zeilen = (p.stdout + p.stderr).splitlines()
    if p.returncode == 0:
        summe = [z.strip() for z in zeilen if "Summe:" in z]
        return True, summe[-1] if summe else "Exit 0"
    fehl = ["FAIL " + z.replace("\U0001F534", "").strip() for z in zeilen if "\U0001F534" in z]
    text = "\n".join(fehl or [z for z in zeilen if z.strip()])
    return False, ("Exit %d\n%s" % (p.returncode, text[-INTEGRITAET_TAIL:])).encode("ascii", "replace").decode()


# SYS-SCHLANK-01 L2b: Papier-Vorab-Lauf. Dieselben zwei Pruefer wie der GitHub-Job `ks-papier`
# (.github/workflows/ks-papier.yml). Sie laufen aus dem Ticket-Ordner (ihre Wurzel ist der Ordner,
# in dem das Skript liegt) und nur auf den geaenderten Papieren. Kein Zeitlimit: ein Lauf endet,
# wenn der Pruefer endet (gemessen ca. 0,4 s je Plan, ca. 3 s papier_check).
ABBAU_TESTDATEIEN = ("tests/test_w_abbau_10_namen.py", "tests/test_w_abbau_11_sets.py")
DOCWACHT_ABSCHNITT = (
    "import sys; sys.path.insert(0, 'scripts'); import docwacht_bauplan_waechter as w; "
    "erg, zeilen = w.docwacht_tor(sys.argv[1:], 'abschluss', schreiben=False); "
    "print('\\n'.join(zeilen)); "
    "sys.exit({'weiter': 0, 'halt': 2}.get(erg, 1))")


def _bauplan_papier(rel):
    """Plan-Papier nach der einen Klassifikation `papier_pfade.ist_papier_bauplan`.

    Keine eigene Pfad-Regel: Testdaten, Archiv und Nicht-Plaene sind kein
    Plan, sonst bricht der Plan-Waechter an ihnen mit KernFehler ab (Ticket #1398)."""
    import papier_pfade
    return papier_pfade.ist_papier_bauplan(rel.replace("\\", "/"))


def _papier_lauf(cmd, ordner, eingabe=None):
    """Ein Pruefer-Aufruf (Seam fuer Tests): (Exit, Ausgabe)."""
    p = subprocess.run(cmd, cwd=str(ordner), capture_output=True, text=True, encoding="utf-8",
                       errors="replace", input=eingabe,
                       env=dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1"))
    return p.returncode, (p.stdout + p.stderr).strip()


def _befund_schutz_pruefen(ordner, basis_sha, melden):
    """W11b E1: derselbe Befund-Schutz wie der Job `ks-papier` (Exit 0 ok, 2 Befund, sonst Werkzeugfehler)."""
    skript = ordner / "scripts" / "befunde_schutz.py"
    if not skript.is_file():
        melden("fehler", "Befund-Schutz fehlt im Ticket-Ordner: %s" % skript)
        return
    t0 = time.perf_counter()
    rc, text = _papier_lauf([sys.executable, str(skript), "--basis", basis_sha, "--kopf", "HEAD"], ordner)
    kopf = "Befund-Schutz (Exit %d, %.1f s)" % (rc, time.perf_counter() - t0)
    if rc == 0:
        letzte = [z for z in text.splitlines() if z.strip()][-1:]
        melden("ok", "\n".join([kopf, *letzte]))
    else:
        melden("befund" if rc == 2 else "fehler", "%s%s" % (kopf, ("\n" + text[-INTEGRITAET_TAIL:]) if text else ""))


def _abbau_waechter_pruefen(ordner, melden):
    """W11b E2: Docs-Erkennung, bei reinem Text die zwei Abbau-Dateien (wie der Job `ks-papier`).
    Erkennung gescheitert oder unerwartete Ausgabe: die Waechter laufen trotzdem (fail-closed)."""
    erkennung = ordner / "scripts" / "ci_nur_docs.py"
    if not erkennung.is_file():
        melden("fehler", "Docs-Erkennung fehlt im Ticket-Ordner: %s" % erkennung)
        return
    rc, text = _papier_lauf([sys.executable, str(erkennung), "--pr-basis", "origin/main", "--kopf", "HEAD"], ordner)
    zeilen = [z.strip() for z in text.splitlines() if z.strip()]
    treffer = [z for z in zeilen if z in ("nur_docs=true", "nur_docs=false")]
    if rc != 0 or len(treffer) != 1:
        melden("ok", "Docs-Erkennung unklar (Exit %d: %s) - Abbau-Waechter laufen trotzdem" % (
            rc, " | ".join(zeilen)[-300:]))
    elif treffer[0] == "nur_docs=false":
        melden("ok", "Abbau-Waechter entfaellt: kein reiner Text-PR, ks-tests prueft in der Warteschlange voll")
        return
    t0 = time.perf_counter()
    rc, text = _papier_lauf([sys.executable, "-m", "pytest", *ABBAU_TESTDATEIEN, "-q", "-p", "no:cacheprovider"], ordner)
    kopf = "Abbau-Waechter (Exit %d, %.1f s)" % (rc, time.perf_counter() - t0)
    melden("ok" if rc == 0 else "befund" if rc == 1 else "fehler",
           "%s%s" % (kopf, ("\n" + text[-INTEGRITAET_TAIL:]) if text and rc != 0 else ""))


def _papier_pruefen(ordner):
    """Seit GL-5 Landung 3 (E10b) ohne Produktions-Aufrufer: `landen` startet das Papier-Vorab nicht mehr; die
    Pruefer laufen als GitHub-Pruefung `ks-vortest` am PR und in `ks-papier` der Warteschlange.
    Papier-Vorab-Lauf im Ticket-Baum. Gibt (Status, Text) zurueck: "ok" | "befund" (Exit 2 /
    Docwacht-Halt) | "fehler" (Werkzeugfehler: Exit 1 oder anderer Exit, Pruefer fehlt, Basis fehlt).
    Kein Ersatzweg: ein Pruefer, der nicht laufen kann, haelt die Landung an (nur noch fuer direkte Aufrufer)."""
    ordner = Path(ordner)
    basis_sha = git("merge-base", "origin/main", "HEAD", cwd=str(ordner), check=False)
    if basis_sha.returncode != 0 or not basis_sha.stdout.strip():
        return "fehler", "Abzweig-Basis gegen origin/main nicht bestimmbar: %s" % (
            (basis_sha.stderr or basis_sha.stdout).strip())
    basis_sha = basis_sha.stdout.strip()
    # core.quotePath=false: Umlaut-Pfade kommen unquotiert (Audit R1 A2), sonst fielen sie durch den Filter.
    # W1: 100 % aus Auftrag #1008: nur inhaltsgleiche Verschiebungen ausnehmen;
    # Verschieben mit Aenderung wird als A geliefert und bleibt pruefpflichtig.
    diff = git("-c", "core.quotePath=false", "diff", "--name-status", "--find-renames=100%", "--diff-filter=ACMR", "%s..HEAD" % basis_sha,
               cwd=str(ordner), check=False)
    if diff.returncode != 0:
        return "fehler", "Diff gegen die Abzweig-Basis nicht lesbar: %s" % diff.stderr.strip()
    angefasst = [z.split("\t")[-1] for z in diff.stdout.splitlines()
                 if z and not z.split("\t", 1)[0].startswith("R")]
    md = [z for z in angefasst if z.lower().endswith(".md")]
    plaene = [f for f in md if _bauplan_papier(f)]
    docs = [f for f in md if f.startswith("docs/")]
    berichte, schlimmster = [], "ok"

    def _melden(status, text):
        nonlocal schlimmster
        berichte.append(text)
        if status == "fehler" or (status == "befund" and schlimmster == "ok"):
            schlimmster = status

    # W11b E1/E2: beide Schritte stehen vor dem fruehen Ruecksprung und entscheiden selbst,
    # ob sie etwas zu tun haben (Befund-Pfade und `regeln/`-Texte stehen nicht in der Papierliste).
    _befund_schutz_pruefen(ordner, basis_sha, _melden)
    _abbau_waechter_pruefen(ordner, _melden)
    if not plaene and not docs:
        _melden("ok", "keine geaenderten Papiere")
        return schlimmster, "\n".join(berichte)

    if plaene:
        skript = ordner / "scripts" / "docwacht_bauplan_waechter.py"
        if not skript.is_file():
            _melden("fehler", "Docwacht fehlt im Ticket-Ordner: %s" % skript)
        else:
            t0 = time.perf_counter()
            rc, text = _papier_lauf([sys.executable, "-c", DOCWACHT_ABSCHNITT, *plaene], ordner)
            dauer = time.perf_counter() - t0
            kopf = "Docwacht (%d Plan(e), %.1f s, Exit %d)" % (len(plaene), dauer, rc)
            _melden("ok" if rc == 0 else "befund" if rc == 2 else "fehler",
                    "%s%s" % (kopf, ("\n" + text) if text and rc != 0 else ""))
    if docs:
        skript = ordner / "scripts" / "papier_check.py"
        if not skript.is_file():
            _melden("fehler", "papier_check.py fehlt im Ticket-Ordner: %s" % skript)
        else:
            sys.path.insert(0, str(SKRIPTE))
            import pfadliste
            t0 = time.perf_counter()
            with pfadliste.temp_liste(docs) as liste:
                rc, text = _papier_lauf([sys.executable, str(skript), "--gate",
                                         "--files-from", liste], ordner)
            dauer = time.perf_counter() - t0
            kopf = "papier_check --gate (%d Papier(e), %.1f s, Exit %d)" % (len(docs), dauer, rc)
            _melden("ok" if rc == 0 else "befund" if rc == 2 else "fehler",
                    "%s%s" % (kopf, ("\n" + text[-INTEGRITAET_TAIL:]) if text and rc != 0 else ""))
    return schlimmster, "\n".join(berichte)


# --- L5: Beispiel-Vergleich vor dem Landungs-Antrag ---------------------------------------------

def _beispiele_manifest(ordner, basis_sha, *, zweig_umzuege=True):
    """BAUPLAN_*.md, die IRGENDEIN Commit des Tickets seit der Abzweig-Basis beruehrt hat (alle Status,
    auch geloeschte/umbenannte - nicht der Netto-Diff). Fehler: ValueError.
    zweig_umzuege=False bewahrt fuer brief_preflight (Z10) fehlende alte Zweig-Pfade."""
    p = git("-c", "core.quotePath=false", "log", "--no-renames", "--name-only", "--format=",
            "%s..HEAD" % basis_sha, cwd=str(ordner), check=False)
    if p.returncode != 0:
        raise ValueError("Commit-Verlauf nicht lesbar: %s" % (p.stderr or p.stdout).strip())
    namen = {z.strip() for z in p.stdout.splitlines() if z.strip()}
    verschoben = _beispiele_verschiebungen(ordner, basis_sha, zweig_umzuege=zweig_umzuege)
    for alt, (neu, exakt) in verschoben.items():
        namen.discard(alt)
        if exakt:
            namen.discard(neu)
        else:
            namen.add(neu)
    return sorted(n for n in namen
                  if os.path.basename(n).startswith("BAUPLAN_") and n.endswith(".md"))


def _beispiele_verschiebungen(ordner, basis_sha, *, zweig_umzuege=True):
    """Netto- und Zweig-Umzuege alt -> (neu, inhaltsgleich), Fehler bleiben laut.
    zweig_umzuege=False liest fuer brief_preflight (Z10) nur Netto-Umzuege."""
    # W2: -l 20000 aus Auftrag #1008; auch die grosse Ordner-Verschiebung
    # bekommt die vollstaendige Rename-Suche statt Gits kleinerem Standardlimit.
    p = git("-c", "core.quotePath=false", "diff", "--name-status", "-M", "-l", "20000",
            "%s..HEAD" % basis_sha, cwd=str(ordner), check=False)
    if p.returncode != 0:
        raise ValueError("Verschiebungen nicht lesbar: %s" % (p.stderr or p.stdout).strip())
    ergebnis = {}
    for zeile in p.stdout.splitlines():
        teile = zeile.split("\t")
        if teile[0].startswith("R"):
            status, alt, neu = teile
            if os.path.basename(neu).startswith("BAUPLAN_") and neu.endswith(".md"):
                ergebnis[alt] = (neu, status == "R100")
    if not zweig_umzuege:
        return ergebnis
    verlauf = git("-c", "core.quotePath=false", "log", "--reverse", "-M", "--name-status",
                  "--diff-filter=R", "--format=", f"{basis_sha}..HEAD",
                  cwd=str(ordner), check=False)
    if verlauf.returncode != 0:
        raise ValueError(f"Verschiebungs-Verlauf nicht lesbar: {(verlauf.stderr or verlauf.stdout).strip()}")
    ketten = {}
    for zeile in verlauf.stdout.splitlines():
        teile = zeile.split("\t")
        if teile[0].startswith("R"):
            _, alt, neu = teile
            for anfang, ende in list(ketten.items()):
                if ende == alt:
                    ketten[anfang] = neu
            ketten[alt] = neu
    if ketten:
        head = git("ls-tree", "-r", "--name-only", "-z", "HEAD", cwd=str(ordner), check=False)
        if head.returncode != 0:
            raise ValueError(f"HEAD-Pfade nicht lesbar: {(head.stderr or head.stdout).strip()}")
        vorhanden = set(head.stdout.split("\0"))
        for alt, neu in ketten.items():
            if (alt not in vorhanden and neu in vorhanden and alt not in ergebnis
                    and os.path.basename(neu).startswith("BAUPLAN_") and neu.endswith(".md")):
                ergebnis[alt] = (neu, False)
    return ergebnis


def _issue_kommentar(nr, text, kopf="BEISPIEL-VERGLEICH HANS-ABNAHME: ", name="beispiel-vergleich"):
    """Schreibt einen Kommentar am Ticket (Hans-Go-Vermerk bzw. Lande-Telemetrie W1a
    mit leerem `kopf`). Laeuft ueber `_gh` (Systemgrenze, Zeitlimit GH_ZEITLIMIT, keine
    Wiederholung). Gibt True/False zurueck; jeder Fehler wird mit Grund laut gemeldet
    und ergibt False. Was False bedeutet, entscheidet der Aufrufer: als `notiz` des
    Hans-Go-Vermerks reicht `beispiel_vergleich` es weiter und die Landung endet mit
    Exit 2; bei der Lande-Telemetrie (`cmd_landen`) bleibt es ohne Folge, die Landung laeuft weiter."""
    try:
        import absender_vormerkung
        _gh("issue", "comment", str(nr), "--body", absender_vormerkung.mit_sitzungsmarke(kopf + text))
    except SystemExit as exc:
        print("[%s] Kommentar am Ticket #%s nicht geschrieben: %s" % (name, nr, exc), file=sys.stderr)
        return False
    return True


def _beispiele_sitzung_pruefen(nr, ort_abnahmen, tafel_gilt=False):
    """Sitzungs-Weg des Beispiel-Vergleichs (#3177): (True, Meldungen), (False, [erste Ursache]) oder
    (False, []) = nicht anwendbar (Tafel gilt nicht, Stellung `an` oder Tafel nicht lesbar; die Ursache steht
    dann nur auf stderr aus der Rand-Lesung). Kein Teil-Erfolg, nichts wird geschrieben. Reihenfolge: Stellung
    `beispiele` der Halte-Tafel (semi|aus), Nachfolger in Sitzungs-Form je fehlender Ziffer (gemeinsame
    Test-Datei), dann nur fuer diese Nachfolger Stellung wie in der Zeile und Protokoll-Zeile am Ticket.
    Andere neue Bloecke (auch Hans-Form) bleiben unberuehrt."""
    gilt = halte_tafel.tafel_gilt() or tafel_gilt
    stellung = halte_tafel.rand_stellungen(nr, ("beispiele",), gilt)["beispiele"]
    if stellung not in ("semi", "aus"):
        return False, []
    nachfolger = []
    for papier, stand, neue, alte in ort_abnahmen:
        verwendet = []
        for ziffer, pfade in alte:
            gemeinsam = [abnahme for abnahme in neue if set(pfade) & set(abnahme["test_pfade"])]
            # den Schluessel `sitzung` traegt nur die Sitzungs-Form
            passend = [abnahme for abnahme in gemeinsam if abnahme.get("sitzung") is True]
            if not passend:
                if gemeinsam:
                    return False, ["%s · %s: neuer Block traegt keine Sitzungs-Abnahme (%s)"
                                   % (papier, stand, gemeinsam[0]["zeile"])]
                return False, ["%s · %s: Block mit Ziffer %s hat keinen Nachfolger-Block (neuer gueltiger Block "
                               "mit gemeinsamer Test-Datei)" % (papier, stand, ziffer)]
            verwendet += [abnahme for abnahme in passend if abnahme not in verwendet]
        nachfolger.append((papier, verwendet))
    meldungen, belegt = [], set()
    for papier, verwendet in nachfolger:
        for abnahme in verwendet:
            teile = re.fullmatch(r"Halte-Tafel beispiele=(semi|aus) · Zeile (\d+)", abnahme["wortlaut"])
            if teile is None:
                return False, ["%s: Abnahme-Wortlaut nicht lesbar (%s)" % (papier, abnahme["wortlaut"])]
            zeilen_stellung, zeile = teile.groups()
            if zeilen_stellung != stellung:
                return False, ["%s: Stellung der Zeile weicht von der Tafel ab (Zeile %s: %s, Tafel: %s)"
                               % (papier, zeile, zeilen_stellung, stellung)]
            schluessel = (papier, zeile, abnahme["eingetragen"])
            if schluessel in belegt:                    # derselbe Block in HEAD und Arbeitsstand
                continue
            ok, grund = halte_tafel.protokoll_zeile_pruefen(nr, zeile, "beispiele", stellung,
                                                            abnahme["eingetragen"])
            if not ok:
                return False, [grund]
            belegt.add(schluessel)
            meldungen.append("[beispiel-vergleich] Sitzungs-Abnahme gilt: Tafel beispiele=%s, Zeile %s (%s) — "
                             "keine Notice nötig.%s" % (stellung, zeile, papier,
                             " vorläufig, Abhaken offen" if stellung == "semi" else ""))
    return True, meldungen


# --- Pruef-Kommentare am Ticket (#3187 W5) -----------------------------------------------------------
# Versand und Nachtrag laufen ueber `_gh` (Zeitgrenze GH_ZEITLIMIT, lauter Abbruch ohne Wiederholung).
# Der Text geht ueber eine Datei (Windows begrenzt die Befehlszeile); nichts wird gekuerzt oder geteilt.
PRUEF_KOMMENTAR_API = "repos/" + TICKET_REPO + "/issues/comments/%s"


def _gh_mit_datei(inhalt, schalter, *args):
    """`gh <args> <schalter> <Temp-Datei mit inhalt>` ueber `_gh`; die Datei verschwindet danach."""
    griff, pfad = tempfile.mkstemp(suffix=".txt", prefix="pruefung_")
    try:
        with os.fdopen(griff, "w", encoding="utf-8", newline="") as datei:
            datei.write(inhalt)
        return _gh(*args, schalter, pfad)
    finally:
        os.remove(pfad)


def pruefung_senden(nr, text):
    """Sendet EINEN Pruef-Kommentar; vorher werden die Kommentare gelesen (Doppel-Schutz).
    Schluessel = Station, voller Fingerabdruck, Pruef-Kennung: gleiche Urteils-Zeilen = nicht neu senden,
    andere = Fehler (nie ueberschreiben). Rueckgabe: (Status, Kommentar-ID) mit Status "gesendet" |
    "schon vorhanden, nicht erneut gesendet"; die ID ist die Zahl hinter `#issuecomment-` im Link, sonst None
    (gh nannte keinen Link - der Aufrufer sagt das). Fehler: PruefZeilenFehler bzw. SystemExit aus `_gh`."""
    neu = pruef_zeilen.lies_kommentar(text)
    if neu is None:
        raise pruef_zeilen.PruefZeilenFehler("Text ist kein Prüf-Kommentar")
    schluessel = ("station", "fingerabdruck", "pruefung")
    daten = json.loads(_gh("issue", "view", str(nr), "--json", "comments"))
    kommentare = daten.get("comments") if isinstance(daten, dict) else None
    if not _kommentare_lesbar(kommentare):
        raise pruef_zeilen.PruefZeilenFehler("Kommentar-Liste von Ticket #%s nicht lesbar" % nr)
    vorhanden = None
    for k in kommentare:
        body = k["body"]
        try:
            alt = pruef_zeilen.lies_kommentar(body)
        except pruef_zeilen.PruefZeilenFehler:
            # Ein kaputter Kommentar anderer Schluessel stoert den Versand nicht (die Landung meldet ihn);
            # mit DIESEM Schluessel waere sein Inhalt unbekannt.
            if text.split("\n")[0] in body.split("\n")[0]:
                raise
            continue
        if alt is None or any(alt[f] != neu[f] for f in schluessel):
            continue
        if sorted(alt["urteile"]) != sorted(neu["urteile"]):
            raise pruef_zeilen.PruefZeilenFehler(
                "Ticket #%s hat zu Station %s, Prüfung %s schon einen Kommentar mit anderen Urteils-Zeilen "
                "(dieselbe Prüfung kann nicht zwei Ergebnisse haben) - nichts gesendet, nichts überschrieben."
                % (nr, neu["station"], neu["pruefung"]))
        vorhanden = k
    if vorhanden is not None:
        return "schon vorhanden, nicht erneut gesendet", _kommentar_id(vorhanden.get("url"))
    import absender_vormerkung
    return "gesendet", _kommentar_id(_gh_mit_datei(
        absender_vormerkung.mit_sitzungsmarke(text), "--body-file", "issue", "comment", str(nr)))


def _kommentar_id(link):
    """Zahl hinter `#issuecomment-` im Kommentar-Link, sonst None."""
    treffer = re.search(r"issuecomment-(\d+)", link or "")
    return treffer.group(1) if treffer else None


def _textdatei_lesen(pfad, schalter):
    try:
        text = Path(pfad).read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as exc:
        raise pruef_zeilen.PruefZeilenFehler("%s %s nicht lesbar: %s" % (schalter, pfad, exc))
    if not text.strip():
        raise pruef_zeilen.PruefZeilenFehler("%s %s ist leer (ohne Einwand: das Wort keine)" % (schalter, pfad))
    return text.rstrip().splitlines()


def _pruefung_nachtragen(nr, args):
    if not args.kommentar.isdigit():
        raise pruef_zeilen.PruefZeilenFehler("--kommentar ist die Zahl hinter `#issuecomment-` im Kommentar-Link")
    daten = json.loads(_gh("api", PRUEF_KOMMENTAR_API % args.kommentar))
    if not isinstance(daten, dict):
        raise pruef_zeilen.PruefZeilenFehler("Antwort zu Kommentar %s ist kein Objekt" % args.kommentar)
    if not str(daten.get("issue_url") or "").endswith("/issues/%s" % nr):
        raise pruef_zeilen.PruefZeilenFehler("Kommentar %s gehört nicht zu Ticket #%s" % (args.kommentar, nr))
    body = daten.get("body")
    if pruef_zeilen.lies_kommentar(body) is None:
        raise pruef_zeilen.PruefZeilenFehler("Kommentar %s ist kein Prüf-Kommentar" % args.kommentar)
    if args.fuellstand is not None:
        body = pruef_zeilen.ersetze_fuellstand(body, args.fuellstand)
    if args.antwort_datei is not None:
        body = pruef_zeilen.ersetze_antwort(body, _textdatei_lesen(args.antwort_datei, "--antwort-datei"))
    _gh_mit_datei(json.dumps({"body": body}, ensure_ascii=False), "--input",
                  "api", "--method", "PATCH", PRUEF_KOMMENTAR_API % args.kommentar)
    print("Prüf-Kommentar %s an Ticket #%s nachgetragen." % (args.kommentar, nr))
    return 0


def cmd_pruefung(args):
    """`pruefung <nr>`: Fingerabdruck zeigen, Pruef-Kommentar schreiben oder nachtragen (Handweg)."""
    nr = nr_pruefen(args.nr)
    schreib = ("station", "pruef_kennung", "plan_doc", "urteil", "fundstelle", "einwaende_datei",
               "fingerabdruck")
    if args.kommentar is not None:
        art, pflicht, erlaubt = "Nachtrag", (), ("fuellstand", "antwort_datei")
    elif args.nur_fingerabdruck:
        art, pflicht, erlaubt = "--nur-fingerabdruck", ("plan_doc",), ()
    else:
        art, pflicht, erlaubt = "Schreiben", schreib, ("lauf", "antwort_datei", "fuellstand")
    gesetzt = [n for n in schreib + ("lauf", "antwort_datei", "fuellstand") if getattr(args, n) is not None]
    fehlt = [n for n in pflicht if getattr(args, n) is None]
    zuviel = [n for n in gesetzt if n not in pflicht + erlaubt]
    if args.kommentar is not None and args.nur_fingerabdruck:
        zuviel.append("nur_fingerabdruck")
    if args.kommentar is not None and not gesetzt:
        fehlt = ["fuellstand oder antwort_datei"]
    if fehlt or zuviel:
        print("ABBRUCH: pruefung (%s): %s" % (art, "; ".join(
            "%s: --%s" % (kopf, ", --".join(n.replace("_", "-") for n in namen))
            for kopf, namen in (("fehlt", fehlt), ("passt nicht dazu", zuviel)) if namen)), file=sys.stderr)
        return 2
    try:
        if args.kommentar is not None:
            return _pruefung_nachtragen(nr, args)
        ordner = _landeordner_suchen(args, nr)
        if not ordner.is_dir():
            raise pruef_zeilen.PruefZeilenFehler("Ordner fehlt: %s" % ordner)
        fp, paare, bauteile = pruef_zeilen.plan_stand_mit_bauteilen(ordner, args.plan_doc)
        if args.nur_fingerabdruck:
            print(fp)
            return 0
        if fp != args.fingerabdruck:
            raise pruef_zeilen.PruefZeilenFehler(
                "Plan seit der Prüfung geändert (Fingerabdruck der Prüfung %s, auf der Platte %s) - nichts "
                "gesendet" % (args.fingerabdruck, fp))
        urteile = []
        for eintrag in args.urteil:
            pruefer, trenner, urteil = eintrag.partition("=")
            if not trenner or not pruefer.strip() or not urteil.strip():
                raise pruef_zeilen.PruefZeilenFehler('--urteil hat die Form "<cli/modell>=<Urteil>": %r' % eintrag)
            urteile.append((pruefer, urteil))
        text = pruef_zeilen.baue_kommentar(
            station=args.station, pruef_kennung=args.pruef_kennung, fingerabdruck=fp, plan_paare=paare,
            bauteile=bauteile,
            urteile=urteile, fundstelle=args.fundstelle,
            einwaende=_textdatei_lesen(args.einwaende_datei, "--einwaende-datei"),
            antwort=(_textdatei_lesen(args.antwort_datei, "--antwort-datei")
                     if args.antwort_datei is not None else ()),
            graph_lauf=args.lauf or "fehlt: Handweg ohne Graph-Lauf", fuellstand=args.fuellstand)
        status, kommentar_id = pruefung_senden(nr, text)
        print("Prüf-Kommentar an Ticket #%s: %s (Kommentar-ID: %s)"
              % (nr, status, kommentar_id or "fehlt: gh nannte keinen Kommentar-Link"))
        return 0
    except (pruef_zeilen.PruefZeilenFehler, ValueError) as exc:
        print("ABBRUCH: %s" % exc, file=sys.stderr)
        return 2


def _beispiele_pruefen(ordner, hans_go, nr, schreiben=True, tafel_gilt=False):
    """Beispiel-Vergleich des Tickets (gleiche Funktion wie der alte Abschluss). Gibt (Exit, Text) zurueck:
    0 = sauber/weiter, 2 = Befund oder Werkzeugfehler (Text nennt die Art). Ohne `hans_go` bekommt der
    Vergleich den Sitzungs-Weg (`_beispiele_sitzung_pruefen`); `tafel_gilt` = `landen --tafel-gilt`."""
    ordner = Path(ordner)
    try:
        papier = papier_ordner_von(ordner)
        zwei_wurzeln = _norm_ort(papier) != _norm_ort(ordner)
        if zwei_wurzeln:
            # B'4.2 (L6): vor der Manifest-Lesung im Papier-Ordner den Stand holen;
            # hoechstens ein lesendes `git fetch origin` je Pruefung, kein Fehlerabbruch.
            f = git("fetch", "origin", cwd=str(papier), check=False)
            if f.returncode != 0:
                print("[beispiele] Hinweis: git fetch origin im Papier-Ordner %s gescheitert: %s — "
                      "origin/main bleibt lokaler Stand."
                      % (papier, (f.stderr or f.stdout).strip()), file=sys.stderr)
        b = git("merge-base", "origin/main", "HEAD", cwd=str(papier), check=False)
        if b.returncode != 0 or not b.stdout.strip():
            return 2, "Werkzeugfehler: Abzweig-Basis gegen origin/main nicht bestimmbar: %s" % (
                (b.stderr or b.stdout).strip())
        basis_sha = b.stdout.strip()
        manifest = _beispiele_manifest(papier, basis_sha)
        verschiebungen = {alt: neu for alt, (neu, exakt)
                         in _beispiele_verschiebungen(papier, basis_sha).items() if not exakt}
        import beispiel_vergleich as bv
        ns = argparse.Namespace(beispiele_hans_go=hans_go)
        weg = {}
        if hans_go is None:     # mit Hans' Wort gilt der Hans-Weg, der Sitzungs-Weg wird nicht angeboten
            weg["sitzung"] = lambda ort_abnahmen: _beispiele_sitzung_pruefen(nr, ort_abnahmen, tafel_gilt)
        if zwei_wurzeln:
            weg["test_ordner"] = str(ordner)   # L7: Test-Dateien im Ticket-Ordner
        rc = bv._beispiel_vergleich(ns, str(papier), _hauptordner(papier), manifest, basis_sha,
                                    execute=schreiben, verschiebungen=verschiebungen,
                                    notiz=(lambda text: _issue_kommentar(nr, text)) if schreiben else None,
                                    **weg)
    except (Exception, SystemExit) as exc:   # Systemgrenze: kein Rueckfall, Werkzeugfehler haelt an
        return 2, "Werkzeugfehler: %s: %s" % (type(exc).__name__, exc)
    return (0, "") if rc == 0 else (2, "Befund (Exit %s, Einzelheiten oben)" % rc)


NO_GO_UEBERSCHRIFT = "NO-GO-Vermerke"
FOLGE_UEBERSCHRIFT = "Folge von"
# Werte der zwei Uebergabe-Abschnitte (W1b-E1); Wortlaut = .github/pull_request_template.md.
NO_GO_KEINE = "keine no-go"
FOLGE_KEINE = "keins"
NO_GO_URTEILE = ("stimmte", "stimmte-nicht", "beobachtung")
NO_GO_FUND = {"stimmte": "bestaetigt", "stimmte-nicht": "verworfen"}
"""Abbildung der zwei schreibenden NO-GO-Vermerke auf `langfuse_bewertung.fund`
(W-BEWERTUNG B1: stimmte -> fund_bestaetigt 1, stimmte-nicht -> 0); `beobachtung`
schreibt keinen Wert."""

UEBERGABE = "Uebergabe.md"
# Wert: 10 Pflicht-Abschnitte; Quelle: .github/pull_request_template.md (#3236 E9.4).
# Folge: jede fehlende oder leere Ueberschrift blockiert, keine Inhaltsbewertung.
UEBERGABE_PFLICHT_ABSCHNITTE = (
    "Was und warum", "Abweichungen vom Plan", "Werkzeug-Funde",
    "Offen bei Hans + n\u00e4chste Schritte", "\u26a0 SCOPE-\u00c4NDERUNG",
    "Modelle je Rolle", NO_GO_UEBERSCHRIFT, "Prüf-Funde", FOLGE_UEBERSCHRIFT,
    "Kontext-F\u00fcllstand",
)
# Wert: 1 bedingter Vorlage-Abschnitt; Quelle: .github/pull_request_template.md, Plan E-2 (W-HAERTE-A).
# Folge: steht in der Vorlage, ist aber nur bei eigenen Papieren Pflicht (`_dauerwissen_pruefen`),
# nicht Teil der festen 10; ein Test haelt Vorlage = 10 Pflicht + dieser Abschnitt.
UEBERGABE_BEDINGTE_ABSCHNITTE = ("Dauerwissen",)


def _abschnitte_zerlegen(text):
    """Abschnitte einer Uebergabe als {Ueberschrift: [Zeilen]}. HTML-Kommentare werden
    vorher entfernt; Checkbox-Zeilen und leere Geruestzeilen (`- Schluessel:`) zaehlen nicht.
    Ein Ort fuer die Leere-Pruefung und den W1b-Vermerk-Parser."""
    abschnitte = {}
    kopf = None
    for zeile in re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL).splitlines():
        treffer = re.match(r"^##[ \t]+(.+?)\s*$", zeile)
        if treffer:
            kopf = treffer.group(1)
            abschnitte.setdefault(kopf, [])
        elif kopf is not None:
            if re.match(r"^\s*[-*+]\s+\[[ xX]\](?:\s|$)", zeile):
                continue
            if re.match(r"^\s*[-*+]\s+[^:]+:\s*$", zeile):
                continue
            abschnitte[kopf].append(zeile)
    return abschnitte


def _audit_kommentare_lesen(nr):
    """Alle REST-Seiten, keine feste Kommentar-/Laufobergrenze (#3236).

    Quelle der Schalter: https://cli.github.com/manual/gh_api (2026-12-19).
    --paginate folgt bis zur letzten Seite; --slurp erhaelt deren Grenzen.
    """
    # Systemgrenze GitHub, nicht interner Ersatzweg. Werte/Quelle/Folge:
    # 60 s Mindestpause, danach Faktor 2: GitHub REST-Doku, "Exceeding the
    # rate limit" (Abruf 2026-12-19):
    # https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api
    # Kein erneutes
    # Anfragen waehrend retry-after bzw. leerem Kontingent vor Header-Reset.
    # Endgrenze: erster fehlgeschlagener Versuch NACH resources.core.reset,
    # Router-Entscheid Runde 6; keine feste Versuchszahl und keine Modell-Uhr.
    reset, pause, versuch = None, 60, 0
    while True:
        gestartet = time.time()
        try:
            seiten = json.loads(_gh(
                "api", "repos/%s/issues/%s/comments" % (TICKET_REPO, nr),
                "--paginate", "--slurp", "--include"))
            break
        except (ValueError, SystemExit) as exc:
            text = str(exc).casefold()
            limit = isinstance(exc, SystemExit) and any(w in text for w in (
                "rate limit", "rate-limit", "abuse detection"))
            if not limit:
                raise pruef_zeilen.PruefZeilenFehler(
                    "Audit-Kommentare nicht lesbar (kein Null-Fund-Ergebnis): %s" % exc) from exc
            header = exc.header if isinstance(exc, GitHubAbfrageFehler) else {}
            if reset is not None and gestartet > reset:
                raise pruef_zeilen.PruefZeilenFehler(
                    "Audit-Kommentare: Abfragelimit auch nach stuendlichem Reset "
                    "(kein Null-Fund-Ergebnis): %s" % exc) from exc
            if reset is None:
                try:
                    reset = float(json.loads(_gh("api", "rate_limit"))["resources"]["core"]["reset"])
                    if reset <= gestartet:
                        raise ValueError("core.reset liegt nicht in der Zukunft")
                except (ValueError, KeyError, TypeError, SystemExit) as reset_fehler:
                    raise pruef_zeilen.PruefZeilenFehler(
                        "Audit-Abfragelimit: naechster Reset nicht lesbar: %s" % reset_fehler
                    ) from reset_fehler
            jetzt = time.time()
            # Keine Kuerzung der exponentiellen Pause am Reset. 1 s nach
            # Header-Reset: UTC-Sekundenaufloesung des Servers; Konsequenz:
            # der Versuch liegt strikt hinter der Server-Grenze.
            warten = pause
            try:
                if "retry-after" in header:
                    warten = max(warten, float(header["retry-after"]))
                if header.get("x-ratelimit-remaining") == "0" and "x-ratelimit-reset" in header:
                    warten = max(warten, float(header["x-ratelimit-reset"]) + 1 - jetzt)
            except ValueError as header_fehler:
                raise pruef_zeilen.PruefZeilenFehler(
                    "Audit-Abfragelimit: Server-Wartevorgabe unlesbar") from header_fehler
            versuch += 1
            print("Audit-Abfragelimit · Lebenszeichen · Wiederholung %d in %.1f s "
                  "· Reset %.0f · %s" % (versuch, warten, reset, exc),
                  file=sys.stderr, flush=True)
            time.sleep(warten)
            pause *= 2
    if not isinstance(seiten, list) or not all(isinstance(s, list) for s in seiten):
        raise pruef_zeilen.PruefZeilenFehler("Audit-Kommentarseiten nicht lesbar")
    kommentare = [k for seite in seiten for k in seite]
    if not _kommentare_lesbar(kommentare):
        raise pruef_zeilen.PruefZeilenFehler("Audit-Kommentare nicht lesbar")
    return kommentare


def audit_inventar_sichern(nr, daten, urteile):
    """Ein Kommentar ab erster Quelle; monotone Nachtraege, kein Neuversand.

    Getrennt von pruefung_senden(): dessen Urteils-Doppelschutz bleibt unveraendert.
    Resume liest das schon gesicherte Inventar derselben Laufkennung.
    """
    pruef_zeilen.audit_inventar_pruefen(daten, nr)
    kommentare = _audit_kommentare_lesen(nr)
    treffer = []
    for k in kommentare:
        alt = pruef_zeilen.audit_inventar_lesen(k["body"], nr)
        if alt is not None and alt["lauf"] == daten["lauf"]:
            treffer.append(k)
    if len(treffer) > 1:
        raise pruef_zeilen.PruefZeilenFehler("Audit: mehrere Kommentare derselben Laufkennung")
    if treffer:
        k = treffer[0]
        body = pruef_zeilen.audit_inventar_ergaenzen(k["body"], daten)
        alt = pruef_zeilen.lies_kommentar(k["body"])
        neue_urteile = ["Prüfer: %s · Urteil: %s" % (
            pruef_zeilen._einzeilig(n), pruef_zeilen._einzeilig(u)) for n, u in urteile]
        # #6468: nur den Einsatz-Grund monoton ergaenzen; weder Urteil noch
        # bereits gesicherten Grund ersetzen. Der fruehe Versuch bleibt belegt.
        if any(not any(neu == z or (
                " · nur als Ersatz: " not in z
                and neu.startswith(z + " · nur als Ersatz: ")
                and neu[len(z + " · nur als Ersatz: "):].strip())
                for neu in neue_urteile) for z in alt["urteile"]):
            raise pruef_zeilen.PruefZeilenFehler("Audit: gesicherte Urteile entfernt/geaendert")
        # Nur die Urteil-Zeilen ergaenzen; Antwort-/Fuellstand-Nachtraege erhalten.
        zeilen = body.splitlines()
        start = next(i for i, z in enumerate(zeilen) if z.startswith("Prüfer: "))
        ende = start
        while ende < len(zeilen) and zeilen[ende].startswith("Prüfer: "):
            ende += 1
        body = "\n".join(zeilen[:start] + neue_urteile + zeilen[ende:])
        if body != k["body"]:
            _gh_mit_datei(json.dumps({"body": body}, ensure_ascii=False), "--input",
                          "api", "--method", "PATCH", PRUEF_KOMMENTAR_API % k["id"])
        return str(k["id"])
    text = pruef_zeilen.baue_kommentar(
        station="audit", pruef_kennung=daten["lauf"], fingerabdruck=daten["fingerabdruck"],
        plan_paare=daten["plan_paare"], urteile=urteile, fundstelle="; ".join(
            q["bericht"] for q in daten["quellen"].values()),
        einwaende=[], antwort=[pruef_zeilen.audit_inventar_text(daten)])
    import absender_vormerkung
    link = _gh_mit_datei(absender_vormerkung.mit_sitzungsmarke(text), "--body-file",
                         "issue", "comment", str(nr))
    kommentar_id = _kommentar_id(link)
    if kommentar_id is None:
        raise pruef_zeilen.PruefZeilenFehler("Audit-Inventar gesendet, Kommentar-ID fehlt")
    return kommentar_id


# 0 Kontextzeilen: Quelle eigener Ticket-Patch (#3236), Konsequenz keine
# fremden main-Zeilen im Abdruck; auch Git-Konfiguration aendert das nicht.
_AUDIT_DIFF_OPTIONEN = ("--binary", "--full-index", "--no-color", "--no-ext-diff",
                        "--no-textconv", "--no-renames", "--unified=0", "--inter-hunk-context=0")


def _audit_patch_id(ordner, diff):
    """#3236/#5261: Patch-IDs mit `--verbatim` (erhaelt Python-Einrueckung, stabile Reihenfolge).

    Gemeinsam fuer den Code-/Test-Baum und das Regel-Papier; Git >= 2.39.
    """
    try:
        patch = subprocess.run(
            ["git", "patch-id", "--verbatim"], cwd=str(ordner), input=diff,
            capture_output=True, text=True, encoding="utf-8", errors="surrogateescape", check=False,
            env=git_lesen.lese_umgebung(), timeout=15, **verborgen_kwargs())
    except subprocess.TimeoutExpired as exc:
        raise pruef_zeilen.PruefZeilenFehler(
            "Audit patch-id: Zeitgrenze 15 s ueberschritten (%d Zeichen Diff)" % len(diff)) from exc
    # 15 s: technische Git-Systemgrenze wie audit_code_review._git, kein
    # Modell-Limit; Ueberschreitung bricht laut ab, nie mit einem Ersatzwert.
    if patch.returncode:
        raise pruef_zeilen.PruefZeilenFehler(
            "Audit patch-id fehlgeschlagen: " + patch.stderr.strip())
    ids = [zeile.split()[0] for zeile in patch.stdout.splitlines()]
    if len(ids) != (1 if diff else 0):
        dateien = [z for z in diff.splitlines() if z.startswith("diff --git ")]
        raise pruef_zeilen.PruefZeilenFehler(
            "Audit patch-id: unerwartete Ausgabe (Soll: %d, Ist: %d; Dateien: %s)"
            % (1 if diff else 0, len(ids), "; ".join(dateien)))
    return ids


def _audit_eigener_patch(ordner, bereich):
    """#3236: gleicher Code-/Test-Bereich fuer Aktualitaet und Auditfreiheit."""
    def lesen(*args, roh=False):
        # Keine Universal-Newline-Umsetzung beim Diff: CR CR LF zerteilt
        # sonst den Patch vor der naechsten Datei.
        res = git(*args, cwd=str(ordner), check=False, errors="surrogateescape", roh=roh)
        stdout, stderr = res.stdout, res.stderr
        if res.returncode:
            raise pruef_zeilen.PruefZeilenFehler(
                "Audit-Patch nicht lesbar: " + stderr.strip())
        return stdout

    basis = lesen("merge-base", "origin/main", "HEAD").strip()
    pfade = [*bereich, ":(exclude,icase)*.md"]
    # Im Normalfall genau der gepruefte Commit-Bereich. Ein schmutziger
    # Arbeitsbaum wird dagegen als effektiver Gesamt-Patch ab Basis erfasst,
    # damit git add/commit denselben Inhalt nicht kuenstlich altern lassen.
    schmutzig = lesen("diff", "--name-only", "HEAD", "--", *pfade).strip()
    ziel = basis if schmutzig else basis + "..HEAD"
    diff = lesen("diff", *_AUDIT_DIFF_OPTIONEN, ziel, "--", *pfade, roh=True)
    dateien = lesen("ls-files", "--others", "--exclude-standard",
                   "-z", "--", *pfade)
    return diff, sorted(set(dateien.split("\0")) - {""})


def _audit_baum(ordner, bereich):
    """Eigener Ticket-Patch, ohne fremden main-Inhalt und Markdown-Nachtraege.

    #3236: patch-id --verbatim erhaelt Python-Einrueckung und impliziert
    stabile Dateireihenfolge (Git >= 2.39, git help patch-id / git-scm.com/docs/git-patch-id).
    Ein sauberer Rebase bleibt gleich, geaenderte eigene Zeilen nicht.
    Uncommittierte Aenderungen sind eingeschlossen; kontext() lehnt sie vor
    dem Review ab. Nur Lesen, kein Index-Schreiben/Modell/Rebase.
    """
    import hashlib
    diff, dateien = _audit_eigener_patch(ordner, bereich)
    ids = _audit_patch_id(ordner, diff)
    baum = hashlib.sha256()
    baum.update(pruef_zeilen.AUDIT_BAUM_VERTRAG.encode("ascii") + b"\0")
    baum.update("\n".join(ids).encode("ascii") + b"\0")
    for relativ in dateien:
        if relativ.lower().endswith(".md"):
            continue
        pfad = Path(ordner) / relativ
        try:
            if pfad.is_symlink():
                art = b"symlink"
                inhalt = os.fsencode(os.readlink(pfad))
            else:
                art = b"datei"
                inhalt = pfad.read_bytes()
        except FileNotFoundError:
            # ls-files --cached enthaelt auch inzwischen geloeschte Dateien.
            continue
        except OSError as exc:
            raise pruef_zeilen.PruefZeilenFehler(
                "Audit-Baum nicht lesbar (%s): %s" % (relativ, exc)) from exc
        for teil in (relativ.encode("utf-8"), art, inhalt):
            # Dezimale Laenge ist Rahmung, kein Groessenlimit.
            baum.update(str(len(teil)).encode("ascii") + b":" + teil)
    return baum.hexdigest()


def _audit_dateiliste(ordner):
    """#5261: Dateiliste des ganzen Patches, Pfade ab der Repo-Wurzel (4 Lesungen)."""
    def lesen(*args):
        res = git(*args, cwd=str(ordner), check=False)
        if res.returncode:
            raise pruef_zeilen.PruefZeilenFehler(
                "Audit-Dateiliste nicht lesbar: " + res.stderr.strip())
        return res.stdout

    # Vier Namenslisten: Arbeitsbaum, Index und HEAD gegen die Merge-Basis
    # plus unversionierte, nicht ignorierte Dateien (Pfade ab der Wurzel).
    arbeit = lesen("diff", "--name-only", "-z", "--no-renames",
                   "--merge-base", "origin/main", "--")
    index = lesen("diff", "--cached", "--name-only", "-z", "--no-renames",
                  "--merge-base", "origin/main", "--")
    kopf = lesen("diff", "--name-only", "-z", "--no-renames",
                 "--merge-base", "origin/main", "HEAD", "--")
    neu = lesen("ls-files", "--others", "--exclude-standard", "--full-name", "-z")
    neu_pfade = set(neu.split("\0")) - {""}
    pfade = sorted((set(arbeit.split("\0")) | set(index.split("\0"))
                    | set(kopf.split("\0")) | neu_pfade) - {""})
    return pfade, neu_pfade


def _audit_papier_nachzug(pfade):
    """#5261: ganzer Patch ohne Code/Test -> (maengel, hinweis)."""
    nicht_md = [p for p in pfade if not p.lower().endswith(".md")]
    if nicht_md:
        return ["Code/Test im Patch: " + ", ".join(nicht_md)], None
    hinweis = ("Audit: Papier-Nachzug ohne Code im Patch (%s) - Abdruckvergleich entfällt. "
               "Papier mit neuem Inhalt (Regel-Satz, Entscheidung, Befund) verlangt laut Kern "
               "weiter ein Audit: erkannt wird nur Regel-Papier am Pfad, sonst entscheidet "
               "die Sitzung." % ", ".join(pfade))
    return [], hinweis


def _audit_regel_papier(ordner, letztes, *, pfade=None, neu=None):
    """#5261 Schritt 4: Regel-Papier muss dem Text des letzten Audits gleichen.

    Unabhaengig vom Code-Abdruck; nur lesen. Kandidaten aus vier Namenslisten
    (Arbeitsbaum, Index, HEAD gegen die Merge-Basis, unversioniert), Pfade ab
    der Repo-Wurzel. Je Regel-Datei R gilt: Blob an kopf == HEAD == Index ==
    Arbeitsstand; verglichen wird der Inhalt, nicht der Patch (git patch-id
    ignoriert Zeilennummern und sieht den Index nicht). `pfade`/`neu` sind die
    einmal je Aufruf gelesene Dateiliste, damit sie nicht doppelt gelesen wird.
    """
    if pfade is None:
        pfade, neu = _audit_dateiliste(ordner)
    md = [p for p in pfade if p.lower().endswith(".md")]
    if not md:
        return []
    from pruef_stufe import RegelPfadeNichtLesbar, untergrenze
    try:
        oben = git("rev-parse", "--show-toplevel", "--show-prefix",
                   cwd=str(ordner), check=False)
        if oben.returncode:
            raise pruef_zeilen.PruefZeilenFehler(
                "Audit-Regel-Papier nicht lesbar: " + oben.stderr.strip())
        zeilen = oben.stdout.splitlines()
        wurzel = zeilen[0]
        prefix = zeilen[1] if len(zeilen) > 1 else ""
        try:
            _, treffer = untergrenze(md)
            if prefix:
                gestutzt = [p[len(prefix):] for p in md if p.startswith(prefix)]
                if gestutzt:
                    _, treffer_gestutzt = untergrenze(gestutzt)
                    for p in md:
                        if (p.startswith(prefix)
                                and p[len(prefix):] in treffer_gestutzt):
                            treffer.append(p)
        except RegelPfadeNichtLesbar as exc:
            return ["Regel-Pfadliste nicht lesbar; neues Audit erforderlich (%s)" % exc]
    except pruef_zeilen.PruefZeilenFehler as exc:
        return ["Regel-Papier: %s; erst committen, dann neues Audit (nicht lesbar: %s)"
                % (", ".join(sorted(md)), exc)]
    regel = sorted(set(treffer))
    if not regel:
        return []
    mangel = ("Regel-Papier: %s; erst committen, dann neues Audit "
              "(git fetch origin, dann erneut)" % ", ".join(regel))
    if any(p in (neu or set()) for p in regel):
        return [mangel]

    def lesen_batch(eingabe, *args):
        res = subprocess.run(
            ["git", "--literal-pathspecs", "-C", wurzel, *args],
            input=eingabe, capture_output=True, text=True, encoding="utf-8",
            check=False, env=git_lesen.lese_umgebung(), timeout=15,
            # 15 s: technische Git-Systemgrenze wie _audit_baum(), kein Modell-Limit.
            **verborgen_kwargs())
        if res.returncode:
            raise pruef_zeilen.PruefZeilenFehler(
                "Audit-Regel-Papier nicht lesbar: " + res.stderr.strip())
        return res.stdout.splitlines()

    def blob(zeile):
        if zeile.endswith(" missing"):
            return "fehlt"
        teile = zeile.split()
        if len(teile) < 2:
            return "fehlt"
        return teile[0] if teile[1] == "blob" else "fehlt"

    try:
        kopf = letztes.get("kopf")
        if not isinstance(kopf, str) or not kopf:
            return [mangel]
        abfrage = [kopf]
        for r in regel:
            abfrage.extend(["%s:%s" % (kopf, r), "HEAD:%s" % r, ":0:%s" % r])
        aus = lesen_batch("\n".join(abfrage) + "\n", "cat-file", "--batch-check")
        if len(aus) != len(abfrage):
            return [mangel]
        kopf_obj = aus[0].split()
        if (not kopf_obj or kopf_obj[-1] == "missing" or len(kopf_obj) < 2
                or kopf_obj[1] != "commit"):
            return [mangel]
        vorhanden = [r for r in regel if (Path(wurzel) / r).exists()]
        arb = {}
        if vorhanden:
            hashes = lesen_batch("\n".join(vorhanden) + "\n",
                                 "hash-object", "--stdin-paths")
            if len(hashes) != len(vorhanden):
                return [mangel]
            arb = dict(zip(vorhanden, hashes))
        for i, r in enumerate(regel):
            an_kopf = blob(aus[1 + 3 * i])
            an_head = blob(aus[2 + 3 * i])
            im_index = blob(aus[3 + 3 * i])
            im_arb = arb.get(r, "fehlt")
            if not (an_kopf == an_head == im_index == im_arb):
                return [mangel]
    except pruef_zeilen.PruefZeilenFehler:
        return [mangel]
    return []


def _audit_funde_maengel(ordner, nr, uebergabe, kommentare, hinweise=None, funde=None):
    """Form-Abgleich vor fetch/Rebase/PR; Wahrheit der Triage bleibt E24."""
    if uebergabe is None:
        # Datei fehlt/nicht lesbar: `_uebergabe_lesen` meldet das schon (Mangel "Uebergabe fehlt");
        # ein zweiter Mangel aus demselben Grund zaehlte doppelt (Praxis-Lauf erwartet genau einen).
        return []
    abschnitte = _abschnitte_zerlegen(uebergabe)
    if "Prüf-Funde" not in abschnitte:
        return ["Prüf-Funde: Pflichtabschnitt fehlt"]
    if len(re.findall(r"^##\s+Prüf-Funde\s*$", uebergabe or "", re.MULTILINE)) != 1:
        return ["Prüf-Funde: Pflichtabschnitt doppelt"]
    try:
        if funde is None:
            maengel, inventare = pruef_zeilen.audit_fund_abgleich(
                kommentare, nr, "\n".join(abschnitte["Prüf-Funde"]))
        else:
            maengel, inventare, zeilen = pruef_zeilen.audit_fund_zeilen(
                kommentare, nr, "\n".join(abschnitte["Prüf-Funde"]))
            if not maengel:
                funde.extend(zeilen)
        if not inventare:
            # Der reine Kommentarparser kann den Ticket-Patch nicht kennen.
            # Eine behauptete Papier-Ausnahme ist erst mit diesem Nachweis
            # gueltig; Bereich identisch zum Aktualitaetsnachweis bei kontext().
            from audit_code_review import QUELLBEREICH
            diff, neu = _audit_eigener_patch(ordner, QUELLBEREICH)
            if diff or neu:
                maengel.append("Audit: Code-Bau ohne Audit-Inventar")
        else:
            letztes = inventare[-1]
            if not letztes["abgeschlossen"]:
                maengel.append("Audit: letzter gelieferter Lauf nicht abgeschlossen")
            elif "code-review" not in letztes["quellen"]:
                maengel.append("Audit: zweiter Bericht code-review fehlt")
            else:
                if letztes.get("baum_vertrag") != pruef_zeilen.AUDIT_BAUM_VERTRAG:
                    # Alte Inventare bleiben Fund-Historie, nicht Aktualitaetsbeleg.
                    grund = ("Audit: Abdruckvertrag veraltet; neues Audit erforderlich (%s)"
                             % pruef_zeilen.AUDIT_BAUM_VERTRAG)
                elif _audit_baum(ordner, ["."]) != letztes["baum"]:
                    grund = "Audit: Code-/Test-Baum seit der Prüfung geändert"
                else:
                    grund = None
                if grund is not None:
                    # #5261: ganzer Patch ohne Code/Test geht frei.
                    pfade, neu = _audit_dateiliste(ordner)
                    papier_maengel, hinweis = _audit_papier_nachzug(pfade)
                    if papier_maengel:
                        maengel.append(grund)
                        maengel.extend(papier_maengel)
                    regel_maengel = _audit_regel_papier(
                        ordner, letztes, pfade=pfade, neu=neu)
                    maengel.extend(regel_maengel)
                    if not papier_maengel and not regel_maengel and hinweise is not None:
                        hinweise.append(hinweis)
                else:
                    # #5261 Schritt 4: Regel-Papier in jedem Fall pruefen.
                    regel_maengel = _audit_regel_papier(ordner, letztes)
                    maengel.extend(regel_maengel)
        return maengel
    except pruef_zeilen.PruefZeilenFehler as exc:
        return ["Audit-Vertragsfehler: %s" % exc]


_SCHLIESS_REFERENZ = re.compile(
    r"\b(?:close[sd]?|fix(?:es|ed)?|resolve[sd]?):?\s+"
    r"(?:(?:[\w.-]+/[\w.-]+)?#\d+|https://github\.com/[\w.-]+/[\w.-]+/issues/\d+)\b",
    re.IGNORECASE,
)


def _uebergabe_lesen(ordner, schreiben=True):
    """(Text, Meldung): fehlendes Papier anlegen und anhalten; sonst alle Abschnitte pruefen.
    `schreiben=False` (Probelauf `--nur-pruefen`) legt nichts an und schreibt kein `info/exclude`;
    eine fehlende Uebergabe ist dann ein Mangel mit Pfad und Anlege-Hinweis."""
    pfad = Path(ordner) / UEBERGABE
    try:
        if not pfad.exists():
            if not schreiben:
                return None, "Uebergabe fehlt: %s - `landen <nr>` legt sie an" % pfad
            vorlage = Path(ordner) / ".github" / "pull_request_template.md"
            with vorlage.open(encoding="utf-8", newline="") as fh:
                text = fh.read()
            with pfad.open("w", encoding="utf-8", newline="") as fh:
                fh.write("".join(text.splitlines(keepends=True)[1:]))
            _datei_ausschliessen(ordner, UEBERGABE)
            return None, "ABBRUCH: Uebergabe angelegt: %s - ausfuellen, dann landen erneut." % pfad
        if schreiben:
            _datei_ausschliessen(ordner, UEBERGABE)
        with pfad.open(encoding="utf-8", newline="") as fh:
            text = fh.read()
    except (OSError, UnicodeError) as exc:
        return None, "ABBRUCH: Uebergabe %s nicht lesbar/anlegbar (Vorlage erforderlich): %s" % (pfad, exc)
    # GitHub wertet Schliesswoerter im gesamten PR-Text aus, nicht nur im Kopf.
    # E7.10e / M13: die Uebergabe bleibt unveraendert; solche Referenzen muss
    # die Sitzung vor der Landung ausdruecklich auf Refs umstellen.
    if _SCHLIESS_REFERENZ.search(text):
        return None, (f"ABBRUCH: Uebergabe {pfad} enthaelt eine schliessende Ticket-Referenz - "
                      "Refs statt Schliesswort verwenden; nur der Delegator schliesst (E7.10e).")
    abschnitte = _abschnitte_zerlegen(text)
    leer = [kopf for kopf in UEBERGABE_PFLICHT_ABSCHNITTE
            if not "\n".join(abschnitte.get(kopf, [])).strip()]
    if leer:
        # Ueberschriften wortgleich als Fundstelle, Meldung selbst ohne Umlaute.
        return None, "ABBRUCH: Uebergabe %s - leere Pflicht-Abschnitte: %s" % (pfad, "; ".join(leer))
    return text, None


MARKE_URTEIL_OFFEN = "Router-Urteil: offen"
MARKE_FUELLSTAND_OFFEN = "Füllstand: offen"
MARKE_FUELLSTAND_VOLL = "Füllstand: offen (Router misst am Stopp)"
_PRUEF_KOPF = re.compile(r"^\|\s*Art\s*\|\s*Lauf\s*\|\s*Modelle\s*\|\s*Urteil\s*\|\s*Log-Pfad\s*\|\s*$")


def _lies_roh(pfad):
    """Text einer Datei ohne Zeilenende-Umwandlung; fehlt sie: None (Lesefehler werden gefangen)."""
    if not Path(pfad).is_file():
        return None
    with Path(pfad).open(encoding="utf-8", newline="") as fh:
        return fh.read()


def _zellen(zeile):
    return [z.strip() for z in re.split(r"(?<!\\)\|", zeile.strip())[1:-1]]


def _kommentare_lesbar(kommentare):
    """True nur fuer eine Kommentar-Liste aus Objekten mit Text unter `body` (#3187)."""
    return isinstance(kommentare, list) and all(
        isinstance(k, dict) and isinstance(k.get("body"), str) for k in kommentare)


def _pruefkommentar_maengel(kommentare, nr):
    """#3187 W5: ein Mangel je Pruef-Kommentar mit offener Fuellstand-Marke oder ohne lesbare Form;
    eine nicht lesbare Kommentar-Liste ist selbst ein Mangel (nie Durchlass). Ein Pruef-Kommentar muss
    nicht vorhanden sein."""
    if not _kommentare_lesbar(kommentare):
        return ["ABBRUCH: Kommentar-Liste von Ticket #%s nicht lesbar - Prüf-Kommentare ungeprüft; "
                "`landen %s` erneut, sobald gh antwortet." % (nr, nr)]
    maengel = []
    for k in kommentare:
        ort = k.get("url") or "Kommentar `%s`" % k["body"].split("\n")[0].strip()
        try:
            daten = pruef_zeilen.lies_kommentar(k["body"])
        except pruef_zeilen.PruefZeilenFehler as exc:
            maengel.append("ABBRUCH: %s (%s) - Kommentar am Ticket in die Form bringen." % (exc, ort))
            continue
        if daten is None or daten["fuellstand"] != pruef_zeilen.FUELLSTAND_OFFEN:
            continue
        kennung = re.search(r"issuecomment-(\d+)", k.get("url") or "")
        maengel.append('ABBRUCH: offene Marke `%s` im Prüf-Kommentar %s - nachtragen: `python '
                       'scripts/ticket_sitzung.py pruefung %s --kommentar %s --fuellstand "<Wert> · <Quelle>"`.'
                       % (MARKE_FUELLSTAND_VOLL, ort, nr, kennung.group(1) if kennung else "<id>"))
    return maengel


def _offene_marken_maengel(steuer, ordner, plan_namen, kommentare, nr):
    """E5 (#2224): ein Mangel je Zeile mit offener Marke - in `Uebergabe.md` (`Router-Urteil: offen`,
    `Füllstand: offen`, HTML-Kommentare vorher entfernt), je Pruef-Kommentar am Ticket (#3187,
    `_pruefkommentar_maengel`) und je Alt-Pruef-Zeile (Kopf `| Art | Lauf | Modelle | Urteil |
    Log-Pfad |`) im Abschnitt `## Pruefungen` der beruehrten Plan-Papiere, deren Spalte Modelle auf die
    Fuellstand-Marke endet (nur lesen: seit #3187 erzeugt niemand mehr Zeilen). Fehlende Dateien: kein
    Marken-Mangel."""
    maengel = _pruefkommentar_maengel(kommentare, nr)
    pfad = Path(steuer) / UEBERGABE
    try:
        text = _lies_roh(pfad)
    except (OSError, UnicodeError):
        text = None
    if text is not None:
        ohne = re.sub(r"<!--.*?-->", lambda m: re.sub(r"[^\n]", "", m.group(0)), text, flags=re.DOTALL)
        for zeilen_nr, zeile in enumerate(ohne.splitlines(), 1):
            # Nur die volle Graph-Marke blockt (Runde 6): `Fuellstand: offenbar ...` ist keine Marke.
            for marke, ausweg in ((MARKE_URTEIL_OFFEN, "Zeile ersetzen durch `<id> <platz> stimmte|stimmte-nicht [Grund]`"),
                                  (MARKE_FUELLSTAND_VOLL, "gemessenen Füllstand eintragen")):
                if marke in zeile:
                    teile = re.sub(r"^\s*[-*+]\s+", "", zeile).split()
                    if (marke == MARKE_URTEIL_OFFEN and len(teile) >= 2
                            and _ist_abgeloester_versuch(teile[0])):
                        ausweg = ("Zeile ersetzen durch `%s %s beobachtung|stimmte|stimmte-nicht "
                                  "[Grund]` (Kennung samt ~v behalten; fuer abgeloeste Versuche "
                                  "wird kein Wert geschrieben)" % (teile[0], teile[1]))
                    maengel.append("ABBRUCH: offene Marke `%s` in %s Zeile %d - %s." % (marke, pfad, zeilen_nr, ausweg))
    for name in plan_namen:
        p = Path(ordner) / name
        try:
            plan = _lies_roh(p)
        except (OSError, UnicodeError):
            plan = None
        if plan is None:
            continue
        im_abschnitt, in_tabelle = False, False
        plan_zeilen = plan.splitlines()
        for zeilen_nr, zeile in enumerate(plan_zeilen, 1):
            kopf = re.match(r"^##[ \t]+(.+?)\s*$", zeile)
            if kopf:
                im_abschnitt = kopf.group(1).strip().lower().replace("ü", "ue") == "pruefungen"
                in_tabelle = False
                continue
            if not im_abschnitt:
                continue
            if _PRUEF_KOPF.match(zeile):
                in_tabelle = True
                continue
            if not zeile.lstrip().startswith("|"):
                in_tabelle = False
                continue
            if in_tabelle:
                folge = plan_zeilen[zeilen_nr] if zeilen_nr < len(plan_zeilen) else ""
                if _TRENNZEILE.match(folge) and not _TRENNZEILE.match(zeile):
                    in_tabelle = False      # neuer Tabellenkopf mit Trennzeile: eine andere Tabelle
                    continue
                z = _zellen(zeile)
                if len(z) >= 3 and z[2].endswith(MARKE_FUELLSTAND_VOLL):
                    maengel.append("ABBRUCH: offene Marke `%s` in %s Zeile %d (Pruef-Zeile, Spalte Modelle, Ticket #%s) - "
                                   "gemessenen Füllstand eintragen." % (MARKE_FUELLSTAND_VOLL, p, zeilen_nr, nr))
    return maengel


_TRENNZEILE = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")


# --- Lande-Sperre je Pruef-Station (#5625 W12-C1) -----------------------------------------------
# Ein Urteil zaehlt nur so; `auswertbar=nein`, `fehlt:` und "ohne Verdikt" sind Ausfall.
_URTEIL_ZAEHLT = re.compile(r"^(?:auswertbar=ja|GO|NO-GO)(?![\w=-])")


def _git_baum(ordner, rev):
    p = git("ls-tree", "-r", "--name-only", "-z", rev, cwd=str(ordner), check=False, roh=True)
    if p.returncode != 0:
        raise ValueError("Git-Stand %s nicht lesbar: %s" % (rev, (p.stderr or p.stdout).strip()))
    return set(p.stdout.split("\0"))


def _git_fassung(ordner, rev, pfad):
    p = git("show", "%s:%s" % (rev, pfad), cwd=str(ordner), check=False, roh=True)
    if p.returncode != 0:
        raise ValueError("%s in %s nicht lesbar: %s" % (pfad, rev, (p.stderr or p.stdout).strip()))
    return p.stdout


def _fruehere_namen(ordner, basis_sha, pfad, text):
    """Fruehere Pfade von `pfad` aus der Umbenennungs-Kette des Zweigs, je unter der Bedingung des
    Vorgaengers: gleicher Dateiname oder gleiche Ticket-Nummer. Fehler: ValueError."""
    import gate_vorflug
    # -l 20000 wie in `_beispiele_verschiebungen` (Quelle dort).
    p = git("-c", "core.quotePath=false", "log", "-M", "-l", "20000", "--name-status",
            "--diff-filter=R", "--format=%x01%H", "%s..HEAD" % basis_sha,
            cwd=str(ordner), check=False, roh=True)
    if p.returncode != 0:
        raise ValueError("Verschiebungs-Verlauf nicht lesbar: %s" % (p.stderr or p.stdout).strip())
    kette, frueher, commit = {pfad}, [], ""
    for zeile in p.stdout.splitlines():                  # juengster Commit zuerst
        if zeile.startswith("\x01"):
            commit = zeile[1:]
            continue
        teile = zeile.split("\t")
        if len(teile) != 3 or teile[2] not in kette or teile[1] in kette:
            continue
        alt = teile[1]
        kette.add(alt)                                   # die Kette laeuft auch hinter `alt` weiter
        if (os.path.basename(alt).casefold() == os.path.basename(pfad).casefold()
                or set(gate_vorflug.ticket_nummern(_git_fassung(ordner, commit + "^", alt)))
                & set(gate_vorflug.ticket_nummern(text))):
            frueher.append(alt)
    return frueher


def _station_belege(station, kommentare, namen, fassung):
    """(Belege, Zahl nicht lesbarer Pruef-Kommentare): je gueltigem Kommentar der Station zu einem
    Plan-Dateinamen aus `namen` (casefold) oder genau zur gelandeten `fassung`:
    (Fassungs-Hashes, Anzahl je Bauteil-Schluessel oder None ohne Liste)."""
    belege, unlesbar = [], 0
    for k in kommentare:
        try:
            daten = pruef_zeilen.lies_kommentar(k["body"])
        except pruef_zeilen.PruefZeilenFehler:
            unlesbar += 1       # kein Beleg; am Lande-Ticket meldet ihn die Marken-Pruefung
            continue
        if daten is None or daten["station"] != station or not any(
                _URTEIL_ZAEHLT.match(u.split(" · Urteil: ", 1)[1]) for u in daten["urteile"]):
            continue
        passend = [(p, h) for p, h in daten["plan_pfade"]
                   if h == fassung or os.path.basename(p).casefold() in namen]
        if not passend:
            continue
        anzahl = None
        for p, _h in passend:
            if p in daten["bauteile"]:
                anzahl = (anzahl or Counter()) | Counter(daten["bauteile"][p])
        belege.append(({h for _p, h in passend}, anzahl))
    return belege, unlesbar


def _station_hoechste(belege):
    """Je Schluessel die hoechste Anzahl EINER Bauteil-Liste (Maximum, keine Summe)."""
    hoechste = Counter()
    for _hashes, liste in belege:
        if liste is not None:
            hoechste |= liste
    return hoechste


def _station_deckt(belege, fassung, bedarf, neu):
    """(gedeckt, nur_ohne_Liste): gleiche Fassung, oder je Ausloeser reicht die hoechste Anzahl
    EINER Bauteil-Liste an `bedarf`; ein alter Kommentar ohne Liste deckt nur einen neuen Plan."""
    if any(fassung in hashes for hashes, _liste in belege):
        return True, False
    listen = [liste for _hashes, liste in belege if liste is not None]
    if listen and not bedarf - _station_hoechste(belege):
        return True, False
    ohne_liste = neu and any(liste is None for _hashes, liste in belege)
    return ohne_liste, ohne_liste


def _station_maengel(station, ordner, basis_sha, plan_namen, kommentare, nr, befehl):
    """(Maengel, Hinweise): je Bauplan, der neu auf main ist oder ein `muss`-Bauteil dazubekommt,
    braucht die Station einen Kommentar am Lande-Ticket oder am Ticket aus der Kopfzeile des Plans.
    Gelesen wird aus Git (Basis und HEAD); nicht Lesbares ist ein Mangel, nie Durchlass."""
    try:
        basis_baum, kopf_baum = _git_baum(ordner, basis_sha), _git_baum(ordner, "HEAD")
        umzuege = _beispiele_verschiebungen(ordner, basis_sha)
        # Baum gegen Baum: fasst den Index nie an.
        netto = git("-c", "core.quotePath=false", "diff-tree", "-r", "--name-only", "--no-renames", "-z",
                    basis_sha, "HEAD", cwd=str(ordner), check=False, roh=True)
        if netto.returncode != 0:
            raise ValueError("Netto-Diff nicht lesbar: %s" % (netto.stderr or netto.stdout).strip())
    except (ValueError, OSError) as exc:
        return ["ABBRUCH: Station %s nicht pruefbar: %s" % (station, exc)], []

    def ist_plan(pfad):
        return os.path.basename(pfad).startswith("BAUPLAN_") and pfad.endswith(".md")

    # Inhaltsgleiche Umzuege fehlen im Manifest, koennen hier aber neu sein (Vorgaenger kein Plan oder
    # fremd): jedes Umzugsziel laeuft durch den Vergleich unten. Der Netto-Diff ergaenzt, was nur in
    # einem Merge-Commit dazukam (das Manifest liest `git log` ohne Merge-Diffs).
    namen = (set(plan_namen) | {neu for neu, _exakt in umzuege.values()}
             | {p for p in netto.stdout.split("\0") if ist_plan(p)})
    import gate_vorflug
    maengel, hinweise, fremde = [], [], {}
    for pfad in sorted(namen):
        # Geloeschtes zaehlt nicht; Testdaten und Archiv sind keine Plaene. Der Vorgaenger darunter
        # darf von dort kommen: ein Rueckzug nach docs/ wird wie jeder Umzug verglichen.
        if pfad not in kopf_baum or not _bauplan_papier(pfad):
            continue
        name = os.path.basename(pfad).casefold()
        # Netto-Diff und Zweig-Kette koennen mehrere Vorgaenger liefern: gleicher Dateiname zuerst.
        kandidaten = [pfad] if pfad in basis_baum else sorted(
            (a for a, (n, _e) in umzuege.items() if n == pfad and a in basis_baum and ist_plan(a)),
            key=lambda a: (os.path.basename(a).casefold() != name, a))
        alt = alt_text = None
        try:
            text = _git_fassung(ordner, "HEAD", pfad)
            teile = pruef_zeilen.bauteile_aus_text(text, os.path.basename(pfad))
            # Gits Umbenennungs-Fund gilt nur bei gleichem Dateinamen oder gleichem Plan-Ticket.
            for kandidat in kandidaten:
                inhalt = _git_fassung(ordner, basis_sha, kandidat)
                if (os.path.basename(kandidat).casefold() == name
                        or set(gate_vorflug.ticket_nummern(inhalt))
                        & set(gate_vorflug.ticket_nummern(text))):
                    alt, alt_text = kandidat, inhalt
                    break
            alte_teile = None if alt is None else pruef_zeilen.bauteile_aus_text(
                alt_text, os.path.basename(alt))
        except (ValueError, OSError) as exc:
            maengel.append("ABBRUCH: Station %s: Plan nicht lesbar: %s" % (station, exc))
            continue
        neu = alt is None
        if neu:
            ausloeser = list(dict.fromkeys(s for s, _k in teile))
        else:
            ausloeser, tausch = pruef_zeilen.bauteil_zuwachs(alte_teile, teile)
            if tausch:
                hinweise.append("HINWEIS: %s: Pflicht-Bauteil ohne Kennung anders benannt - alt: %s; "
                                "neu: %s (Anzahl nicht gestiegen, haelt nicht an)."
                                % (pfad, "; ".join(tausch[0]), "; ".join(tausch[1])))
            if not ausloeser:
                continue
        try:
            frueher = _fruehere_namen(ordner, basis_sha, pfad, text)
        except (ValueError, OSError) as exc:
            maengel.append("ABBRUCH: Station %s: %s nicht pruefbar: %s" % (station, pfad, exc))
            continue
        dateinamen = {os.path.basename(p).casefold() for p in (pfad, alt, *frueher) if p}
        anzahl = Counter(s for s, _k in teile)
        bedarf = Counter({s: anzahl[s] for s in ausloeser})
        fassung = pruef_zeilen.inhalt_hash(text)
        was = "%s (%s)" % (pfad, "neuer Plan" if neu else "neues muss-Bauteil")
        alte_kennungen = Counter(s for s, kennung in alte_teile or () if kennung)

        def offen(schluessel):
            return "; ".join(
                "%s (Anzahl alt %d, neu %d)" % (s, alte_kennungen[s], anzahl[s]) if alte_kennungen[s] else s
                for s in ausloeser if s in schluessel) or "keine muss-Zeile, der Plan selbst"

        if not _kommentare_lesbar(kommentare):
            maengel.append("ABBRUCH: Station %s: Kommentar-Liste von Ticket #%s nicht lesbar - %s, "
                           "offen: %s." % (station, nr, was, offen(bedarf)))
            continue
        belege, unlesbar = _station_belege(station, kommentare, dateinamen, fassung)
        gedeckt, ohne_liste = _station_deckt(belege, fassung, bedarf, neu)
        gruende, kaputt_fremd = [], []
        if not gedeckt:
            for ticket in gate_vorflug.ticket_nummern(text):
                if ticket == int(nr):
                    continue
                if ticket not in fremde:              # hoechstens ein Abruf je Ticket
                    try:
                        daten = json.loads(_gh("issue", "view", str(ticket), "--json", "comments"))
                        liste = daten.get("comments") if isinstance(daten, dict) else None
                        fremde[ticket] = ((liste, None) if _kommentare_lesbar(liste)
                                          else (None, "Kommentar-Liste nicht lesbar"))
                    except (SystemExit, ValueError) as exc:
                        fremde[ticket] = (None, str(exc))
                liste, fehler = fremde[ticket]
                if fehler:
                    gruende.append("Ticket #%s nicht lesbar: %s" % (ticket, fehler))
                    continue
                dazu, kaputt = _station_belege(station, liste, dateinamen, fassung)
                belege += dazu
                unlesbar += kaputt
                if kaputt:
                    kaputt_fremd.append((ticket, kaputt))
            gedeckt, ohne_liste = _station_deckt(belege, fassung, bedarf, neu)
        if ohne_liste:
            hinweise.append("HINWEIS: %s: Bauteile nicht vergleichbar - der Kommentar Station %s traegt "
                            "keine Bauteil-Liste und zaehlt nur, weil der Plan neu ist." % (pfad, station))
        if gedeckt:
            # Der Beleg liegt vor: nichts geht ungeprueft durch, der kaputte Kommentar bleibt laut.
            hinweise += ["HINWEIS: %s: %d Pruef-Kommentar(e) an Ticket #%s nicht lesbar (Station %s "
                         "ist anderweitig gedeckt)." % (pfad, zahl, ticket, station)
                         for ticket, zahl in kaputt_fremd]
            continue
        if unlesbar:
            gruende.append("%d Pruef-Kommentar(e) nicht lesbar" % unlesbar)
        maengel.append(
            "ABBRUCH: Station %s fehlt: %s - offen: %s.%s Ausweg: `python scripts/%s.py run …`, dann "
            "`%s --station %s … --plan-doc %s`."
            % (station, was, offen(bedarf - _station_hoechste(belege)),
               "".join(" %s." % g for g in gruende), station, befehl, station, pfad))
    return maengel, hinweise


def _ohne_aufzaehlung(zeile):
    """Zeile ohne ein einzelnes fuehrendes Aufzaehlungszeichen (`-`, `*`, `+` plus Leerraum)."""
    text = zeile.strip()
    if len(text) > 1 and text[0] in "-*+" and text[1].isspace():
        return text[1:].lstrip()
    return text


def _vermerk_lesen(zeile):
    """(pruefung_id, platz, urteil, grund) aus einer NO-GO-Vermerk-Zeile; None = unlesbar.
    Format `<pruefung_id> <platz> stimmte|stimmte-nicht|beobachtung [Grund]`; mehrere
    Leerzeichen sind erlaubt, der Grund ist der Rest der Zeile. Ein einzelnes fuehrendes
    Aufzaehlungszeichen (`- `, `* `, `+ `) wird vorher entfernt."""
    teile = _ohne_aufzaehlung(zeile).split(None, 3)
    if len(teile) < 3:
        return None
    pruefung_id, platz_text, urteil = teile[0], teile[1], teile[2]
    if platz_text not in ("0", "1") or urteil not in NO_GO_URTEILE:
        return None
    return pruefung_id, int(platz_text), urteil, (teile[3].strip() if len(teile) > 3 else "")


def _ist_keine_no_go(zeilen):
    """True, wenn der Abschnitt nur "keine NO-GO" sagt (auch als Aufzaehlung `- keine NO-GO`)."""
    roh = [" ".join(_ohne_aufzaehlung(z).split()) for z in zeilen if z.strip()]
    return len(roh) == 1 and roh[0].lower() == NO_GO_KEINE


def _nogovermerke_lesen(zeilen):
    """([(pruefung_id, platz, urteil, grund)], [unlesbare Zeilen]); "keine NO-GO" = beides leer.
    Eine unlesbare Zeile wird laut gemeldet und uebersprungen, sie blockiert nicht
    (Router-Wahl B5 Nr. 2, "Pflicht, ohne Tor")."""
    if _ist_keine_no_go(zeilen):
        return [], []
    vermerke, unlesbar = [], []
    for zeile in zeilen:
        if not zeile.strip():
            continue
        gelesen = _vermerk_lesen(zeile)
        if gelesen is None:
            unlesbar.append(zeile.strip())
        else:
            vermerke.append(gelesen)
    return vermerke, unlesbar


_FOLGE_ZEILE = re.compile(r"^(PR|Ticket)\s*#\s*(\d+)\s+(uebersehen|umfeld)$", re.IGNORECASE)


def _folge_von_lesen(zeilen):
    """([(art "PR"|"Ticket", nummer, "uebersehen"|"umfeld")], [unlesbare Zeilen]);
    leer bei "keins". Der Rueckgabe-Vertrag bleibt fuer W2-E2 gleich."""
    roh = [" ".join(z.split()) for z in zeilen if z.strip()]
    if len(roh) == 1 and roh[0].lower() == FOLGE_KEINE:
        return [], []
    folge, unlesbar = [], []
    for zeile in roh:
        treffer = _FOLGE_ZEILE.match(zeile)
        if treffer is None:
            unlesbar.append(zeile)
        else:
            art = "PR" if treffer.group(1).upper() == "PR" else "Ticket"
            folge.append((art, int(treffer.group(2)), treffer.group(3).lower()))
    return folge, unlesbar


def _halte_zeilen_text(nr, ticket_repo=""):
    """PR-Zeile `Offene Halte-Zeilen: n` (W-HT-3, R2: nur Information, nie ein Tor). Liest das eigene Ticket
    ueber `halte_tafel.offene_links`. Nicht lesbar: nie 0 als Ersatzwert, sondern `nicht lesbar (<Grund>)`
    plus Warnung auf stderr; das Landen laeuft weiter."""
    links, grund = halte_tafel.offene_links(str(nr), ticket_repo)
    if links is None:
        print("WARNUNG Halte-Zeilen: Ticket #%s nicht lesbar: %s" % (nr, grund), file=sys.stderr)
        return "Offene Halte-Zeilen: nicht lesbar (%s)\n" % " ".join(str(grund).split())
    zeile = "Offene Halte-Zeilen: %d\n" % len(links)
    if links:
        zeile += "".join("- %s\n" % link for link in links)
        zeile += ("Rückholweg: ein Rückgängig-Antrag (Revert) im Zweig des Tickets; "
                  "Landen bleibt erlaubt (Entscheid R2).\n")
    return zeile


# Legacy seit E7.10e, nicht mehr aufgerufen (vom Landeweg).
def _abschluss_lesen(nr):
    """Eine Lesung des Schalters `abschluss` fuer Ticket `nr`: (stellung, herkunft); stellung "an" | "semi" | "aus"
    (W-HT-7). Meldungen (z. B. "Tafel nicht lesbar, alle an") gehen auf stderr; unlesbar ist immer "an"."""
    st, herkunft, meldungen = halte_tafel.stellung(str(nr), "abschluss")
    for m in meldungen:
        print("WARNUNG Halte-Tafel: %s" % m, file=sys.stderr)
    return st, herkunft


# Legacy seit E7.10e, nicht mehr aufgerufen.
def _abschluss_fuer_landung(stand, nr):
    """Entscheidung fuer `landen` (W-HT-7): (stellung, herkunft). Ist die Landung nicht abschliessend
    (`stand["abschluss"]` falsch: `--papier`, Marke fuer nicht abschliessende Landungen), wird der Schalter
    nicht gelesen: "an" (Refs), keine Protokoll-Zeile. Sonst eine Lesung der Tafel (`_abschluss_lesen`)."""
    if not stand.get("abschluss"):
        print("Schalter abschluss nicht gelesen: Landung nicht abschliessend (Refs)", file=sys.stderr)
        return "an", None
    return _abschluss_lesen(nr)


# Legacy seit E7.10e, nicht mehr aufgerufen.
def _abschluss_stellung(nr):
    """Nur die Stellung des Schalters `abschluss` (siehe `_abschluss_lesen`)."""
    return _abschluss_lesen(nr)[0]


# Legacy seit E7.10e, nicht mehr aufgerufen.
def _abschluss_protokoll(nr, stellung, ticket_repo="", herkunft=None, pr=None):
    """Nach erfolgreicher Landung: bei "aus"/"semi" eine Protokoll-Zeile am Ticket (W-HT-7); bei "an" nichts.
    `herkunft` = Herkunft aus derselben Lesung wie `stellung` (`_abschluss_lesen`); `pr` = PR-Nummer der Landung
    (`res.pr`, stabil ueber Wiederholungslaeufe, anders als der HEAD-Commit): steht als „PR #<nr>“ im Grund-Feld und
    macht einen zweiten Lauf zum No-op (kein Doppel). `pr=None` = keine Kennung angefordert (kein Doppel-Schutz);
    `pr=""` = Landung ohne lesbare PR-Nummer: nichts schreiben, laute WARNUNG mit Nachhol-Befehl, False.
    True = nichts zu schreiben oder geschrieben oder schon vorhanden; False = Schreiben gescheitert oder Lesen der
    Kommentare unmoeglich (WARNUNG mit Nachhol-Befehl, die Landung bleibt bestehen). Ist nur die Marke gescheitert,
    nennt die WARNUNG nur den Marken-Befehl, keinen zweiten `protokoll`-Befehl."""
    if stellung not in ("aus", "semi"):
        return True
    grund = "Schalter abschluss = %s" % stellung
    if herkunft:
        grund += " (%s)" % herkunft
    if pr:
        grund += ", PR #%s" % str(pr).lstrip("#")
    felder = dict(
        frage="Ticket #%s mit der Landung schließen?" % nr,
        wahl="schließen (Closes)" if stellung == "aus" else "offen bis Abhaken (Refs)",
        grund=grund,
        rueckholweg=("Ticket wieder öffnen" if stellung == "aus" else
                     "nichts zu tun, Ticket bleibt offen; Abhaken schließt über die Schließen-Option"),
        gegencheck=halte_tafel.GEGENCHECK_ENTFAELLT)
    nachholen = ("python scripts/halte_tafel.py protokoll --ticket %s --schluessel abschluss --stellung %s "
                 "--frage \"%s\" --wahl \"%s\" --grund \"%s\" --rueckholweg \"%s\" --gegencheck \"%s\""
                 % (nr, stellung, felder["frage"], felder["wahl"], felder["grund"], felder["rueckholweg"],
                    felder["gegencheck"]))
    if pr == "":
        print("WARNUNG Halte-Protokoll: Landung ohne lesbare PR-Nummer; nichts geschrieben, um kein Doppel zu "
              "erzeugen (Landung bleibt bestehen). Nachholen, falls die Zeile fehlt: %s" % nachholen, file=sys.stderr)
        return False
    if pr:
        pr = str(pr).lstrip("#")
        da, lese_grund = halte_tafel.abschluss_stand_vorhanden(nr, pr)
        if da is None:
            print("WARNUNG Halte-Protokoll: Kommentare von Ticket #%s nicht lesbar (%s); nichts geschrieben, "
                  "um kein Doppel zu erzeugen (Landung bleibt bestehen). Nachholen, falls die Zeile fehlt: %s"
                  % (nr, " ".join(str(lese_grund).split()), nachholen), file=sys.stderr)
            return False
        if da:
            print("Abschluss-Zeile für PR #%s steht schon (Ticket #%s)." % (pr, nr))
            return True
    rc = halte_tafel.protokoll_schreiben(str(nr), "abschluss", stellung, **felder)
    if rc == 0:
        return True
    if rc == halte_tafel.MARKE_FEHLT:
        print("WARNUNG Halte-Protokoll: Zeile am Ticket #%s steht, nur die Marke fehlt (Landung bleibt bestehen). "
              "Nachholen: gh issue edit %s --add-label %s" % (nr, nr, halte_tafel.MARKE), file=sys.stderr)
        return False
    print("WARNUNG Halte-Protokoll: Zeile am Ticket #%s fehlt (Landung bleibt bestehen). Nachholen: %s"
          % (nr, nachholen), file=sys.stderr)
    return False


def _pr_text(ordner, nr, uebergabe=None, ticket_repo="", abschluss="an"):
    """Kopfzeile + Halte-Block (`Offene Halte-Zeilen`, W-HT-3: Anzahl und Links, nur Information, nie ein Tor)
    + Commit-Liste + unveraenderte, gepruefte Uebergabe (E2a/E2b). `ticket_repo` = Repo des
    Tickets, wenn der PR in einem anderen Repo entsteht (Fremd-Weg); sonst leer. Die Kopfzeile ist
    immer `Refs` im Landeweg; `abschluss="aus"` bleibt nur fuer direkte Legacy-Aufrufe (W-HT-7)."""
    if uebergabe is None:
        uebergabe, meldung = _uebergabe_lesen(ordner)
        if meldung:
            raise ValueError(meldung)
    text = uebergabe
    commits = git("log", "--format=- %s", "origin/main..HEAD", cwd=str(ordner)).stdout.strip()
    if commits:
        text = re.sub(r"(^##[ \t]+Was und warum[ \t]*\r?\n)",
                      lambda m: m.group(0) + commits + "\n", text, count=1, flags=re.MULTILINE)
    # Erst den vollstaendigen Inhalt pruefen: auch Commit-Betreffzeilen und
    # Halte-Links gehen in den PR ein. Keine stille Umschreibung der Quellen.
    inhalt = f"{_halte_zeilen_text(nr, ticket_repo)}\n{text}"
    if _SCHLIESS_REFERENZ.search(inhalt):
        raise ValueError("ABBRUCH: PR-Text enthaelt eine schliessende Ticket-Referenz - "
                         "Refs statt Schliesswort in der Quelle verwenden; "
                         "nur der Delegator schliesst (E7.10e).")
    kopf = "Closes" if abschluss == "aus" else "Refs"
    return f"{kopf} {ticket_repo}#{nr}\n{inhalt}"


# 65536: GitHub Issue-/PR-Body-Grenze (GitHub API, Befunde ticketweg
# 188-t4137/193-t4646); UTF-16 konservativ zaehlen, sonst vollstaendig auslagern.
GITHUB_TEXT_GRENZE = 65536
# 512 UTF-16-Einheiten: feste Reserve laut Auftrag #5344, heutige UUID-Marke
# braucht 58. Folge: sitzungsunabhaengige Teil-Schnitte; groessere Marken
# brechen vor dem ersten Versand ab, statt fehlende Teile unversendbar zu machen.
PR_SITZUNGSMARKE_RESERVE = 512


def _github_text_laenge(text):
    # welle_merge._gh sendet input im Textmodus: unter Windows wird jedes LF
    # zu CRLF. Je LF eine weitere Einheit einplanen, auch fuer Kommentar-Budgets.
    return len(text.encode("utf-16-le")) // 2 + text.count("\n")


def _pr_abschnitt_teile(abschnitt):
    """Volle Quelle zitieren; nur ueberlange Einzelzeilen hart teilen."""
    import hashlib
    abdruck = hashlib.sha256(abschnitt.encode("utf-8")).hexdigest()
    # Hoechstens ein Teil je Quellzeichen: reserviert die benoetigten
    # Dezimalstellen ohne willkuerliche Anzahl-/Laengenbegrenzung.
    stellen = len(str(len(abschnitt)))
    def kopf(i, n):
        return "PR-Auslagerung: Teil %s von %s | SHA-256: %s" % (i, n, abdruck)
    rahmen = kopf("9" * stellen, "9" * stellen) + "\n\n"
    budget = GITHUB_TEXT_GRENZE - _github_text_laenge(rahmen) - PR_SITZUNGSMARKE_RESERVE
    if budget <= 4:
        raise ValueError("PR-Auslagerung: Abschnitt-Kopf laenger als GitHub-Grenze")
    teile, aktuell, groesse = [], "", 0
    for zeile in abschnitt.splitlines(keepends=True):
        while zeile:
            laenge = 4 + _github_text_laenge(zeile)
            if groesse + laenge <= budget:
                aktuell += "> · " + zeile
                groesse += laenge
                break
            if aktuell:
                teile.append(aktuell)
                aktuell, groesse = "", 0
                continue
            # Nur diese Einzelzeile passt nicht: groessten Unicode-sicheren
            # Praefix suchen (kein Split innerhalb eines Nicht-BMP-Zeichens).
            links, rechts = 0, len(zeile)
            while links < rechts:
                mitte = (links + rechts + 1) // 2
                if 4 + _github_text_laenge(zeile[:mitte]) <= budget:
                    links = mitte
                else:
                    rechts = mitte - 1
            if links == 0:
                raise ValueError("PR-Auslagerung: Abschnitt-Kopf laesst keinen Platz fuer Inhaltszeichen")
            teile.append("> · " + zeile[:links])
            zeile = zeile[links:]
    if aktuell:
        teile.append(aktuell)
    return [kopf(i, len(teile)) + "\n\n" + teil for i, teil in enumerate(teile, 1)]


def _pr_text_begrenzen(text, nr, stand, nur_pruefen=False):
    """Laengste ##-Abschnitte vollstaendig am Ticket sichern; niemals kuerzen."""
    if _github_text_laenge(text) <= GITHUB_TEXT_GRENZE:
        return text
    if _github_text_laenge(absender_vormerkung.sitzungsmarke()) > PR_SITZUNGSMARKE_RESERVE:
        raise ValueError("PR-Auslagerung: Sitzungsmarke laenger als Reserve von %d UTF-16-Einheiten"
                         % PR_SITZUNGSMARKE_RESERVE)
    ursprung = _github_text_laenge(text)
    treffer = list(re.finditer(r"^## [^\r\n]*(?:\r?\n|$)", text, re.MULTILINE))
    abschnitte = [(m.start(), treffer[i + 1].start() if i + 1 < len(treffer) else len(text),
                  m.group(0)) for i, m in enumerate(treffer)]
    ersetzt: dict[int, str] = {}
    namen: list[str] = []
    anzahl = 0
    def hinweis():
        if nur_pruefen:
            meldung = ("Hinweis PR-Auslagerung: %d Zeichen (UTF-16), Grenze %d; "
                       "Abschnitte: %s; %d Kommentar(e), ohne Schreiben."
                       % (ursprung, GITHUB_TEXT_GRENZE, ", ".join(namen), anzahl))
            print(meldung.encode("cp1252", errors="backslashreplace").decode("cp1252"))

    def zusammen():
        resultat, ende = "", 0
        for start, stop, _ in abschnitte:
            resultat += text[ende:start] + ersetzt.get(start, text[start:stop])
            ende = stop
        return resultat + text[ende:]
    for start, stop, ueberschrift in sorted(
            abschnitte, key=lambda a: _github_text_laenge(text[a[0]:a[1]]), reverse=True):
        titel = ueberschrift.rstrip("\r\n")[3:]
        quelle = text[start:stop]
        teile = _pr_abschnitt_teile(quelle)
        links = []
        for i, teil in enumerate(teile, 1):
            vorhanden = next((k for k in stand.get("kommentare") or []
                              if isinstance(k.get("body"), str)
                              and absender_vormerkung.marke_abtrennen(k["body"])[0].replace("\r\n", "\n")
                              == teil.replace("\r\n", "\n")
                              and k.get("url")), None)
            if vorhanden:
                link = vorhanden["url"]
            elif nur_pruefen:
                link = "https://github.com/%s/issues/%s#issuecomment-teil-%s" % (TICKET_REPO, nr, i)
            else:
                versand = absender_vormerkung.mit_sitzungsmarke(teil)
                if _github_text_laenge(versand) > GITHUB_TEXT_GRENZE:
                    raise ValueError("PR-Auslagerung: Teil samt Sitzungsmarke ueber GitHub-Grenze")
                try:
                    link = _gh_mit_datei(versand, "--body-file", "issue", "comment", str(nr)).strip()
                except (SystemExit, OSError) as exc:
                    raise ValueError("PR-Auslagerung: Kommentar gescheitert: %s" % exc) from exc
                if not link:
                    raise ValueError("PR-Auslagerung: Link zum Ticket-Kommentar fehlt")
            links.append("[Teil %d](%s)" % (i, link))
        ersetzt[start] = (ueberschrift.rstrip("\r\n") + "\n\nAbschnitt ausgelagert "
                          "(%d Zeichen, vollstaendig): %s\n\n" % (len(quelle), ", ".join(links)))
        namen.append(titel)
        anzahl += len(teile)
        ergebnis = zusammen()
        if _github_text_laenge(ergebnis) <= GITHUB_TEXT_GRENZE:
            hinweis()
            return ergebnis
    hinweis()
    raise ValueError("PR-Auslagerung: Text passt auch nach allen Abschnitten nicht in %d Zeichen"
                     % GITHUB_TEXT_GRENZE)


_WARTET_ABSCHNITT = re.compile(r"^##\s+Wartet auf Hans\s*$", re.IGNORECASE)


def _wartet_fund(body, kommentare, nr=None, historie=None):
    """Erster offener Grund der gemeinsamen Lesung, (Fundort, Inhalt) oder None.

    Pruef-Kommentare ohne Wartet-Zeile verdecken dabei keine offenen Gruende (#3187).
    """
    if nr is not None:
        historie = wartet_marke.historie_fuer(_gh, nr, body, kommentare)
    if (nr is not None and wartet_marke.widerspruch(body, kommentare)
            and wartet_marke._neuer_freier_stand(historie, kommentare) is None):
        print("WARNUNG: Wartet-Historie oder Kommentar-Zeit unbekannt/unlesbar; "
              "heutige Reihenfolge gilt (Kommentar gewinnt).", file=sys.stderr)
    gruende = wartet_marke.offene_gruende(body, kommentare, historie=historie)
    if gruende:
        _, ort, inhalt = gruende[0]
        return ort, inhalt
    return None


def _ticket_lage(wm, ordner, nr, stand=None):
    """Liest das Ticket (E2a): (abschluss, rc). rc 0 = weiter (abschluss: keine Marke, keine offenen
    Unter-Tickets = abschliessende Landung; steuert Papiere-Umzug und Aktivierungs-Marken, schliesst nichts),
    rc 2 = Halt oder nicht lesbar, Meldung steht dann auf stderr; nie ein Rueckfall.
    Reihenfolge: Marke, Wartetext, danach offene Unter-Tickets (#721): ein direktes Unter-Ticket
    mit state OPEN gibt Refs, das Ticket bleibt offen. Nur `subIssues`/`nodes` None oder fehlend
    = keine; alles andere muss Objekt bzw. Liste sein, `state` OPEN oder CLOSED. Eine unbrauchbare
    Antwort ist derselbe laute Abbruch wie unlesbares JSON und haelt immer an, auch bei gesetzter
    Marke (die Pruefung laeuft im try-Block, vor der Entscheidung). Mit `stand` traegt der Aufruf
    Projekt-Marke und Ticket-Zustand aus demselben Lesen zurueck (W-FREMDKOPIE-1).
    Aktivierungs-Fall (#1077): `wartet-auf-hans` mit genau `grund:aktivierung` als einzigem
    `grund:`-Wert nennt den Wartegrund selbst - kein Refs ueber die Marke, kein `_wartet_fund`
    (der Text haelt dann nicht an); offene Unter-Tickets halten weiter. `stand["aktivierung"]`
    traegt den Fall zurueck, `cmd_landen` nimmt danach beide Marken ab; das Ticket bleibt offen."""
    out = wm._gh(["issue", "view", nr, "--json", "labels,body,comments,subIssues,state"], str(SKRIPTE))
    try:
        if out.returncode != 0:
            raise ValueError("`gh issue view` gescheitert (Exit %s): %s"
                             % (out.returncode, (out.stderr or out.stdout or "").strip()))
        daten = json.loads(out.stdout or "")
        if not isinstance(daten, dict):
            raise ValueError("Antwort von `gh issue view` ist kein Objekt")
        if stand is not None:
            stand["kommentare"] = daten.get("comments")   # #3187: auch `_offene_marken_maengel` liest sie
        # #3187: Form VOR `_wartet_fund` pruefen; eine fehlende Liste oder ein fehlender Text bleibt leer.
        komm = daten.get("comments")
        if komm is not None and not (isinstance(komm, list) and all(
                isinstance(k, dict) and (k.get("body") is None or isinstance(k["body"], str)) for k in komm)):
            raise ValueError("`comments` ist keine lesbare Kommentar-Liste")
        namen = [l.get("name") if isinstance(l, dict) else str(l) for l in daten.get("labels") or []]
        unter = daten.get("subIssues")
        if unter is None:
            unter = {}
        if not isinstance(unter, dict):
            raise ValueError("`subIssues` ist kein Objekt")
        knoten = unter.get("nodes")
        if knoten is None:
            knoten = []
        if not isinstance(knoten, list) or not all(isinstance(k, dict) and k.get("state") in ("OPEN", "CLOSED")
                                                   for k in knoten):
            raise ValueError("`subIssues.nodes` ist nicht lesbar")
        offen = [str(k.get("number")) for k in knoten if k["state"] == "OPEN"]
        projekt = _projekt_aus_marken(namen, nr)
        if stand is not None:
            stand["projekt"], stand["zustand"] = projekt, daten.get("state")
            stand["aktivierung"] = False
    except ValueError as exc:
        print("ABBRUCH: Ticket #%s nicht lesbar - nichts gelandet (kein Rueckfall): %s"
              % (nr, exc), file=sys.stderr)
        return None, 2
    if LABEL_HALT in namen:
        gruende = [n.lower() for n in namen if n.lower().startswith("grund:")]
        aktivierung = gruende == ["grund:aktivierung"]
        if stand is not None:
            stand["aktivierung"] = aktivierung
        if aktivierung:
            print("Ticket #%s traegt %s mit grund:aktivierung: der einzige offene Punkt ist Hans' "
                  "Aktivierung der Warteschlange - die Landung erledigt sie; das Ticket bleibt bis "
                  "Hans' Wort offen." % (nr, LABEL_HALT))
            if offen:
                print("Ticket #%s hat offene Unter-Tickets (%s): der Antrag verweist mit `Refs #%s`, das "
                      "Ticket bleibt nach dem Merge offen."
                      % (nr, ", ".join("#" + n for n in offen), nr))
                return False, 0
            return True, 0
        print("Ticket #%s traegt die Marke %s: der Antrag verweist mit `Refs #%s`, das Ticket bleibt "
              "nach dem Merge offen." % (nr, LABEL_HALT, nr))
        return False, 0
    fund = _wartet_fund(daten.get("body"), daten.get("comments"), nr=nr)
    if fund:
        print("ABBRUCH: Ticket #%s wartet laut Text auf Hans (%s: %s), die Marke %s fehlt - nichts "
              "gelandet.\nAusweg 1: Marke setzen (`gh issue edit %s --add-label %s`), dann landet es "
              "mit `Refs` und bleibt offen.\nAusweg 2: die Zeile bereinigen (Abschnitt bzw. Kommentar "
              "auf 'Nichts' setzen, wenn nichts mehr wartet), dann `landen %s` erneut."
              % (nr, fund[0], fund[1], LABEL_HALT, nr, LABEL_HALT, nr), file=sys.stderr)
        return None, 2
    if offen:
        print("Ticket #%s hat offene Unter-Tickets (%s): der Antrag verweist mit `Refs #%s`, das Ticket "
              "bleibt nach dem Merge offen." % (nr, ", ".join("#" + n for n in offen), nr))
        return False, 0
    return True, 0


def _offene_prs_nachziehen(wm, ordner, zweig, text):
    """Offene PRs des Zweigs bekommen vor dem Einreihen den neuen Text (E2a). 0 = weiter,
    2 = Lesen oder Aendern gescheitert (Meldung auf stderr, nichts eingereiht, kein Rueckfall)."""
    liste = wm._gh(["pr", "list", "--head", zweig, "--state", "open", "--json", "number"], str(ordner))
    try:
        if liste.returncode != 0:
            raise ValueError("`gh pr list` gescheitert (Exit %s): %s"
                             % (liste.returncode, (liste.stderr or liste.stdout or "").strip()))
        treffer = json.loads(liste.stdout or "")
        if not isinstance(treffer, list):
            raise ValueError("Antwort von `gh pr list` ist keine Liste")
        nummern = [str(x["number"]) for x in treffer]
    except (ValueError, KeyError, TypeError) as exc:
        print("ABBRUCH: offene PRs von %s nicht lesbar - nichts eingereiht: %s" % (zweig, exc),
              file=sys.stderr)
        return 2
    for n in nummern:
        fd, pfad = tempfile.mkstemp(suffix=".md", prefix="pr_text_")
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
                fh.write(text)
            out = wm._gh(["pr", "edit", n, "--body-file", pfad], str(ordner))
        finally:
            try:
                os.remove(pfad)
            except OSError:
                pass
        if out.returncode != 0:
            print("ABBRUCH: Text des offenen PR #%s nicht nachgezogen - nichts eingereiht (Exit %s): %s"
                  % (n, out.returncode, (out.stderr or out.stdout or "").strip()), file=sys.stderr)
            return 2
        print("Offener PR #%s: Text nachgezogen." % n)
    return 0


# --- U5-2: Testlisten-Pruefung in der Reihe ----------------------------------

# Hoechstens 30 Zeilen Collect-Ausgabe im Fehlerfall. Quelle: `.github/workflows/ks-tests-pc.yml:261`
# (`Select-Object -Last 30`). Folge: laengere Ausgaben werden vorn gekuerzt, der Befehl fuer die
# Vollausgabe steht in der Meldung.
TESTLISTE_COLLECT_TAIL = 30


def _testliste_verdacht(ordner, basis):
    """U5-2 Vorfilter: (True, "") = Vergleich noetig, (False, "") = uebersprungen,
    (False, Grund) = Git-Fehler (Mangel). Die Regel steht seit GL-5 E14 einmal in
    `ci_testliste_vergleich.testliste_verdacht` (auch der Vortest nutzt sie)."""
    import ci_testliste_vergleich

    def lauf(*args):
        p = git(*args, cwd=str(ordner), check=False)
        return p.returncode, p.stdout, p.stderr
    return ci_testliste_vergleich.testliste_verdacht(lauf, basis, "HEAD")


def _testliste_pruefen(ordner):
    """Seit GL-5 Landung 3 (E10a) ohne Produktions-Aufrufer: `landen` startet den Vergleich nicht mehr, er laeuft
    in der Warteschlange (`ks-tests-pc.yml`); Rueckbau geparkt (GL-5-Plan, Fund-Triage B4), Tests rufen ihn noch.
    U5-2: Testlisten-Vergleich wie der CI-Schritt (`ks-tests-pc.yml:217-274`). Gibt den
    Mangeltext zurueck oder None. Kein Treffer im Vorfilter = Meldung, kein Wegwerf-Baum.
    Im Treffer-Fall: Wegwerf-Baum der Basis im Temp-Ordner, je Seite Auswahl + Collect, dann
    `ci_testliste_vergleich.main` im Prozess (keine neue Vergleichslogik). Der Baum wird im
    `finally` gezielt entfernt; kein `git worktree prune` (das traefe fremde Eintraege)."""
    ordner = Path(ordner)
    b = git("merge-base", "origin/main", "HEAD", cwd=str(ordner), check=False)
    if b.returncode != 0 or not b.stdout.strip():
        return "Testlisten-Pruefung: Abzweig-Basis gegen origin/main nicht bestimmbar: %s" % (
            (b.stderr or b.stdout).strip())
    basis = b.stdout.strip()
    verdacht, fehler = _testliste_verdacht(ordner, basis)
    if fehler:
        return "Testlisten-Pruefung: %s" % fehler
    if not verdacht:
        print("Testlisten-Pruefung uebersprungen: Zweig entfernt, benennt und verschiebt keine Tests")
        return None
    tmp = Path(tempfile.mkdtemp(prefix="ks-testliste-"))
    baum = tmp / "basis"
    angelegt = False
    try:
        add = git("-c", "core.longpaths=true", "worktree", "add", "--detach", str(baum), basis,
                  cwd=str(ordner), check=False)
        if add.returncode != 0:
            return "Testlisten-Pruefung: Arbeitsbaum fuer die Basis nicht anlegbar: %s" % (
                (add.stderr or add.stdout).strip())
        angelegt = True
        listen = {}
        for seite, pfad, name in (("basis", baum, "Basis"), ("kopf", ordner, "Kopf")):
            print("sammelt: %s" % name)
            try:
                auswahl = testgate_klassen.bau_auswahl(Path(pfad))
            except testgate_klassen.ListenFehler as exc:
                return ("Testlisten-Pruefung: Auswahl %s nicht bildbar (Quelle: %s): %s"
                        % (name, TESTAUSWAHL, exc))
            auswahl_datei = tmp / ("testauswahl_%s.txt" % seite)
            auswahl_datei.write_text("\n".join(auswahl) + "\n", encoding="utf-8")
            p = subprocess.run([sys.executable, "-X", "utf8", "-m", "pytest", "--collect-only", "-q",
                                "-p", "no:cacheprovider", "@%s" % auswahl_datei],
                               cwd=str(pfad), capture_output=True, text=True, encoding="utf-8",
                               errors="replace")
            liste = tmp / ("testliste_%s.txt" % seite)
            liste.write_text(p.stdout, encoding="utf-8")
            listen[seite] = liste
            if p.returncode != 0:
                aus = (p.stdout + p.stderr).splitlines()
                return ("Testlisten-Pruefung: Collect %s gescheitert (pytest Exit %d) - fail-closed.\n%s\n"
                        "Vollausgabe: python -X utf8 -m pytest --collect-only -q -p no:cacheprovider @%s"
                        % (name, p.returncode, "\n".join(aus[-TESTLISTE_COLLECT_TAIL:]), auswahl_datei))
        import ci_testliste_vergleich
        rc = ci_testliste_vergleich.main(["--repo", str(ordner), "--basis", basis, "--kopf", "HEAD",
                                          "--basis-liste", str(listen["basis"]),
                                          "--kopf-liste", str(listen["kopf"])])
        if rc != 0:
            return "Testlisten-Pruefung: Vergleich nicht bestanden (Exit %d) - fail-closed." % rc
        return None
    finally:
        if angelegt:
            weg = git("-c", "core.longpaths=true", "worktree", "remove", "--force", str(baum),
                      cwd=str(ordner), check=False)
            if weg.returncode != 0:
                print("WARNUNG: Wegwerf-Baum %s nicht entfernt (git worktree remove Exit %d): %s"
                      % (baum, weg.returncode, (weg.stderr or weg.stdout).strip()), file=sys.stderr)
        shutil.rmtree(tmp, ignore_errors=True)


def _nicht_geprueft(stand, name, grund):
    print("NICHT GEPRUEFT: %s - %s" % (name, grund))
    if name not in stand.setdefault("nicht_geprueft", []):
        stand["nicht_geprueft"].append(name)


def _gitleaks_luecke(stand, grund, pflicht):
    """gitleaks lief nicht: im Fremd-Weg (`pflicht`) ein Mangel, sonst laut "nicht geprueft"."""
    if pflicht:
        return ["gitleaks nicht geprueft (im Fremd-Weg Pflicht): %s" % grund]
    _nicht_geprueft(stand, "gitleaks", grund)
    return []


def _gitleaks_pruefen(ordner, bereich, stand, pflicht=False):
    """Geheimnis-Suche ueber <bereich>; gemeinsamer Teil von Bau-System- und Fremd-Reihe."""
    programm = shutil.which("gitleaks")
    if programm is None:
        yield from _gitleaks_luecke(stand, "Programm fehlt", pflicht)
        return
    # Exit 3 = Fund, Quelle: Plan-Probe; andere Exits sind Werkzeugfehler.
    # Nur redigierter Bericht im Temp-Ordner; rohe Programmausgabe wird NIE weitergereicht.
    with tempfile.TemporaryDirectory(prefix="ks-gitleaks-") as tmp:
        bericht = Path(tmp) / "bericht.json"
        try:
            p = subprocess.run([programm, "git", "--redact", "--no-banner", "--exit-code", "3",
                                "--report-format", "json", "--report-path", str(bericht),
                                "--log-opts=%s" % bereich, "."], cwd=str(ordner),
                               capture_output=True)
            if p.returncode not in (0, 3):
                yield from _gitleaks_luecke(stand, "Programmfehler (Exit %d), Ausgabe redigiert" % p.returncode,
                                            pflicht)
            elif p.returncode == 0:
                print("gitleaks sauber")
            else:
                daten = json.loads(bericht.read_text(encoding="utf-8"))
                if not isinstance(daten, list) or not daten or not all(
                        isinstance(f, dict) and isinstance(f.get("File"), str)
                        and isinstance(f.get("StartLine"), int) and isinstance(f.get("RuleID"), str)
                        for f in daten):
                    raise ValueError("Berichtsform unbrauchbar")
                for fund in daten:
                    yield "gitleaks Fund: %s:%d (%s)" % (fund["File"], fund["StartLine"], fund["RuleID"])
                print("Fehlalarm? Eintrag `datei:regel:zeile` in `.gitleaksignore` nur mit Hans' Bestaetigung")
        except (OSError, ValueError, UnicodeError):
            yield from _gitleaks_luecke(stand, "Programm/Bericht nicht lesbar, Ausgabe redigiert", pflicht)


def _formpruefungen(ordner, stand):
    """Seit GL-5 Landung 3 (E10a) ohne Produktions-Aufrufer: Testlisten-Waechter, Schwer-Pruefung, gitleaks,
    Schrumpf und Grossdatei laufen als GitHub-Pruefung `ks-vortest` am PR (`.pre-commit-config.yaml`, Stufe
    manual); `_gitleaks_pruefen` bleibt fuer den Fremd-Weg. Rueckbau geparkt (GL-5-Plan, Fund-Triage B4).
    U5-5: vorhandene Formpruefer lesend, ohne Zeitgrenze und ohne Index-Umbau."""
    ordner = Path(ordner)
    waechter = ordner / "scripts" / "testgate_klassen.py"
    if not waechter.is_file():
        _nicht_geprueft(stand, "Testlisten-Waechter", "Skript fehlt")
    else:
        p = subprocess.run([sys.executable, "-X", "utf8", str(waechter), "check"],
                           cwd=str(ordner), capture_output=True, text=True, encoding="utf-8", errors="replace")
        if p.returncode:
            yield "Testlisten-Waechter nicht bestanden:\n%s" % (p.stdout + p.stderr).strip()
        else:
            print("Testlisten-Waechter sauber")
        # W-TESTBAU-KRITERIUM-1: Marke `schwer` an neuen/geaenderten schweren Testdateien, vor der
        # Schlange (dieselbe Pruefung laeuft im Vorlauf von ks-tests-pc.yml). Lokal ohne Messstand:
        # die Zeit-Pruefung meldet "kein Messstand" und blockiert nichts; Kindprozesse werden geprueft.
        p = subprocess.run([sys.executable, "-X", "utf8", str(waechter), "schwer", "--gegen",
                            "origin/main", "--repo", str(ordner)], cwd=str(ordner),
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        if p.returncode:
            yield "Schwer-Pruefung nicht bestanden:\n%s" % (p.stdout + p.stderr).strip()
        else:
            print(p.stdout.strip())
    b = git("merge-base", "origin/main", "HEAD", cwd=str(ordner), check=False)
    if b.returncode != 0 or not b.stdout.strip():
        for name in ("gitleaks", "Schrumpf", "Grossdatei"):
            _nicht_geprueft(stand, name, "Abzweig-Basis gegen origin/main nicht bestimmbar")
        return
    bereich = "%s..HEAD" % b.stdout.strip()
    yield from _gitleaks_pruefen(ordner, bereich, stand)
    schrumpf = SKRIPTE / "schrumpf_pruefung.py"
    if not schrumpf.is_file():
        _nicht_geprueft(stand, "Schrumpf", "Skript fehlt")
    else:
        p = subprocess.run([sys.executable, "-X", "utf8", str(schrumpf), "--bereich", bereich,
                            "--ohne-index"], cwd=str(ordner), capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        if p.returncode:
            yield "Schrumpf-Pruefung nicht bestanden:\n%s" % (p.stdout + p.stderr).strip()
        else:
            print("Schrumpf-Pruefung sauber: %s" % p.stdout.strip())
    try:
        import yaml
        config = yaml.safe_load((ordner / ".pre-commit-config.yaml").read_text(encoding="utf-8"))
        hook, = [h for repo in config["repos"] for h in repo["hooks"]
                 if h["id"] == "check-added-large-files"]
        parser = argparse.ArgumentParser(add_help=False, exit_on_error=False)
        parser.add_argument("--maxkb", type=int, required=True)
        maxkb = parser.parse_args(hook["args"]).maxkb
        exclude = re.compile(hook.get("exclude", r"^$"))
        if maxkb < 0:
            raise ValueError("maxkb negativ")
    except (ImportError, OSError, UnicodeError, ValueError, KeyError, TypeError,
            AttributeError, re.error, argparse.ArgumentError, SystemExit) as exc:
        _nicht_geprueft(stand, "Grossdatei", "Konfiguration/yaml nicht lesbar (%s)" % type(exc).__name__)
        return
    except yaml.YAMLError:
        _nicht_geprueft(stand, "Grossdatei", "YAML unlesbar")
        return
    p = git("-c", "core.quotePath=false", "diff", "--name-only", "-z", "--diff-filter=A", bereich,
            cwd=str(ordner), check=False)
    if p.returncode:
        yield "Grossdatei-Pruefung: Git-Diff nicht lesbar"
        return
    for pfad in filter(None, p.stdout.split("\0")):
        if exclude.search(pfad):
            continue
        groesse = git("cat-file", "-s", "HEAD:%s" % pfad, cwd=str(ordner), check=False)
        try:
            if groesse.returncode:
                raise ValueError("Blob nicht lesbar")
            # Aufrunden wie check-added-large-files; Grenze aus der gemeinsamen Konfiguration.
            if (int(groesse.stdout.strip()) + 1023) // 1024 > maxkb:
                yield "Grossdatei: %s ueber %d KB" % (pfad, maxkb)
        except ValueError:
            yield "Grossdatei-Pruefung: Groesse nicht lesbar: %s" % pfad
    print("Grossdatei-Pruefung beendet (Grenze %d KB, Quelle .pre-commit-config.yaml)" % maxkb)


# Was die Fremd-Reihe weglaesst: schuetzt Dateien des Bau-Systems, die im Projekt nicht liegen.
ENTFAELLT_FREMD = ("Integritaet", "Papier", "Testlisten-Waechter", "Schrumpf", "Grossdatei", "Kern-Test",
                   "Testlisten-Vergleich")


# ANSI-Steuersequenzen (Farben, Cursor) aus der Testausgabe: vitest faerbt bei TTY, pytest bei `--color`.
ANSI_STEUER = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
# vitest-Zusammenfassung: `Tests  22 passed (22)` / `Tests  1 passed | 21 skipped (22)`.
VITEST_TESTS = re.compile(r"^Tests\s+(.*?)\((\d+)\)$")
# Die ausgezaehlten Arten; `skipped`/`todo` liefen nicht und zaehlen nicht.
TEST_ARTEN_GEZAEHLT = re.compile(r"(\d+)\s+(passed|failed|xfailed|xpassed)\b")
# pytest-Schlusszeile: `2 passed, 1 skipped in 0.10s` / `===== 3 skipped in 0.05s =====` / `no tests ran in 0.01s`.
PYTEST_SCHLUSS = re.compile(r"\bin\s+\d+(?:\.\d+)?s\b")
# Nur eine ECHTE pytest-Schlusszeile nennt ein Ergebnis-Wort; `Build fertig in 2.3s` nicht.
PYTEST_ERGEBNIS = re.compile(
    r"\b(?:passed|failed|skipped|xfailed|xpassed|errors?|deselected|no tests ran)\b")


def _fremd_anzahl_ausgabe(ausgabe):
    """Zahl AUSGEFUEHRTER Tests aus der Testausgabe, sonst None (rein, ohne Seiteneffekt).

    Nur die zwei gemessenen Formen (vitest 5.1.0, pytest; wörtliche Zeilen in der
    Etappe E7): je die LETZTE passende Zeile. `skipped`/`todo` liefen nicht.
    Unbekannte Ausgabe -> None; der Aufrufer macht daraus laut rot, nie still gruen."""
    if not ausgabe:
        return None
    text = ANSI_STEUER.sub("", ausgabe)
    zeilen = [z.strip() for z in text.splitlines() if z.strip()]
    for zeile in reversed(zeilen):
        treffer = VITEST_TESTS.match(zeile)
        if treffer:
            return sum(int(zahl) for zahl, art in TEST_ARTEN_GEZAEHLT.findall(treffer.group(1))
                       if art in ("passed", "failed"))
    for zeile in reversed(zeilen):
        # Nur die echte Schlusszeile zaehlt; `3 tests collected in 0.01s` ist kein Lauf.
        if PYTEST_SCHLUSS.search(zeile) and PYTEST_ERGEBNIS.search(zeile):
            treffer = TEST_ARTEN_GEZAEHLT.findall(zeile)
            # `3 skipped in 0.05s` nennt kein ausgefuehrtes Wort: 0, nicht None.
            return sum(int(zahl) for zahl, _art in treffer)
    return None


def _fremd_mindesttests(anzahl):
    """None = belegt (mindestens ein Test lief). Sonst der laute Mangeltext: ein gruener Exit
    ohne ausgefuehrten Test ist kein Beleg (alle uebersprungen, leere Menge, Zahl unlesbar)."""
    if isinstance(anzahl, int) and not isinstance(anzahl, bool) and anzahl > 0:
        return None
    if anzahl == 0:
        return ("ABBRUCH: Projekt-Testlauf hat 0 Tests ausgeführt (alle übersprungen oder keine) "
                "- nicht gelandet.")
    return ("ABBRUCH: Projekt-Testlauf: Zahl ausgefuehrter Tests nicht erkennbar - nicht gelandet. "
            "Das Ausgabeformat ist unbekannt; Feld `test_zaehlen` in %s setzen (Befehl, dessen "
            "letzte Ganzzahl auf stdout die Zahl ausgefuehrter Tests ist)." % PROJEKT_DATEI)


def _fremd_pruefart(ordner):
    """(lokal/gehostet, None) oder (None, Mangeltext); fehlendes Feld bleibt lokal.

    Gehostet ersetzt nur den lokalen Lauf beim Landen, nicht das Merge-Tor.
    """
    pfad = Path(ordner) / PROJEKT_DATEI
    try:
        daten = json.loads(pfad.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None, "ABBRUCH: Projekt-Datei %s fehlt - nicht gelandet." % pfad
    except (OSError, ValueError) as exc:
        return None, "ABBRUCH: Projekt-Datei %s nicht lesbar - nicht gelandet: %s" % (pfad, exc)
    if not isinstance(daten, dict):
        return None, "ABBRUCH: Projekt-Datei %s ist kein Objekt - nicht gelandet." % pfad
    art = daten.get("pruefung", "lokal")
    if art not in ("lokal", "gehostet"):
        return None, ("ABBRUCH: Projekt-Datei %s: Feld `pruefung` muss `lokal` oder `gehostet` sein "
                      "- nicht gelandet." % pfad)
    return art, None


def _fremd_gehostet_melden(ordner):
    """Sagt, was statt des lokalen Laufs prueft: in ks-bau Vortest am Antrag und volle Reihe in der
    Warteschlange, in anderen gehosteten Projekten die GitHub-Pruefung am Merge-Antrag."""
    if _ist_ks_bau_ordner(ordner):
        print("Vortest läuft als GitHub-Prüfung ks-vortest am Antrag, die volle Testreihe in der Warteschlange; "
              "kein lokaler Testlauf", flush=True)
        return
    print("Projekt-Test läuft als GitHub-Prüfung am Merge-Antrag; kein lokaler Testlauf", flush=True)


def _fremd_testbefehl(ordner):
    """Testbefehl aus der Projekt-Datei: (Befehl, None) oder (None, Mangeltext). Ein erster Eintrag `python`
    wird `sys.executable`: die Landung laeuft unter demselben Python wie das Werkzeug."""
    pfad = Path(ordner) / PROJEKT_DATEI
    try:
        daten = json.loads(pfad.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None, "ABBRUCH: Projekt-Datei %s fehlt - nicht gelandet." % pfad
    except (OSError, ValueError) as exc:             # ValueError deckt JSON- und Zeichen-Fehler
        return None, "ABBRUCH: Projekt-Datei %s nicht lesbar - nicht gelandet: %s" % (pfad, exc)
    befehl = daten.get("test") if isinstance(daten, dict) else None
    if not (isinstance(befehl, list) and befehl and all(isinstance(t, str) and t for t in befehl)):
        return None, "ABBRUCH: Projekt-Datei %s: Feld `test` fehlt oder ist keine Befehlsliste - nicht gelandet." % pfad
    return [sys.executable if befehl[0] == "python" else befehl[0], *befehl[1:]], None


def _fremd_zaehlbefehl(ordner):
    """Optionales Feld `test_zaehlen`: (Befehl, None) gesetzt, (None, None) nicht gesetzt,
    (None, Mangeltext) ungueltig. Fluchtweg fuer Testprogramme, deren Ausgabe
    `_fremd_anzahl_ausgabe` nicht erkennt. Erster Eintrag `python` wird `sys.executable`."""
    pfad = Path(ordner) / PROJEKT_DATEI
    try:
        daten = json.loads(pfad.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return None, "ABBRUCH: Projekt-Datei %s nicht lesbar - nicht gelandet: %s" % (pfad, exc)
    if not isinstance(daten, dict) or "test_zaehlen" not in daten:
        return None, None
    befehl = daten["test_zaehlen"]
    if not (isinstance(befehl, list) and befehl and all(isinstance(t, str) and t for t in befehl)):
        return None, ("ABBRUCH: Projekt-Datei %s: Feld `test_zaehlen` ist keine Befehlsliste "
                      "- nicht gelandet." % pfad)
    if any("\0" in t for t in befehl):
        return None, ("ABBRUCH: Projekt-Datei %s: Feld `test_zaehlen` enthaelt ein Nullzeichen "
                      "- nicht gelandet." % pfad)
    return [sys.executable if befehl[0] == "python" else befehl[0], *befehl[1:]], None


def _fremd_ausgabe(text):
    """Kind-Ausgabe sichtbar halten, auch an cp1252-Pipes (unkodierbar -> Escape).

    Nur die Anzeige wandeln; Parser und Zaehler behalten den dekodierten Originaltext.
    """
    encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
    sys.stdout.write(text.encode(encoding, errors="backslashreplace").decode(encoding))
    sys.stdout.flush()


def _fremd_zaehlen(befehl, ordner):
    """Faehrt `test_zaehlen` im Projektordner; (Zahl, None) aus der LETZTEN Ganzzahl auf stdout,
    sonst (None, Mangeltext). stderr bleibt sichtbar, zaehlt aber nicht mit.
    Kein Zeitlimit (wie der Testlauf)."""
    print("Test-Zaehlung: %s" % " ".join(befehl), flush=True)
    try:
        p = subprocess.run(befehl, cwd=str(ordner), capture_output=True, text=True,
                           encoding="utf-8", errors="replace",
                           env=dict(os.environ, PYTHONIOENCODING="utf-8"), **verborgen_kwargs())
    except OSError as exc:
        return None, "ABBRUCH: Zaehlbefehl aus %s nicht startbar - nicht gelandet: %s" % (PROJEKT_DATEI, exc)
    roh = "%s\n%s" % (p.stdout or "", p.stderr or "")
    for zeile in roh.splitlines():
        if zeile.strip():
            _fremd_ausgabe(zeile + "\n")
    if p.returncode != 0:
        return None, "ABBRUCH: Zaehlbefehl ist rot (Exit %d) - nicht gelandet." % p.returncode
    zahlen = re.findall(r"(?<![\w.])[+-]?\d+(?![\w.])", ANSI_STEUER.sub("", p.stdout or ""))
    if not zahlen:
        return None, ("ABBRUCH: Zaehlbefehl `test_zaehlen` nennt keine Ganzzahl auf stdout - nicht gelandet. "
                      "Die letzte Ganzzahl auf stdout muss die Zahl ausgefuehrter Tests sein.")
    return int(zahlen[-1]), None


def _fremd_mitlaufend(befehl, ordner):
    """Testbefehl live Zeile fuer Zeile weiterreichen und zugleich (rc, Ausgabe) liefern.
    Ohne Zeitlimit; stderr in denselben Strom, damit die Reihenfolge erhalten bleibt."""
    p = subprocess.Popen(befehl, cwd=str(ordner), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, encoding="utf-8", errors="replace", bufsize=1,
                         env=dict(os.environ, PYTHONIOENCODING="utf-8"), **verborgen_kwargs())
    stuecke = []
    for zeile in p.stdout:
        stuecke.append(zeile)
        _fremd_ausgabe(zeile)
    rc = p.wait()
    p.stdout.close()
    return rc, "".join(stuecke)


def _fremd_pruefe_testlauf(rc, ausgabe, zaehlbefehl, ordner):
    """Gemeinsame Auswertung EINES Projekt-Testlaufs: (Zahl oder None, Mangeltext oder None).

    Eine Quelle fuer Landung und Bau-Graph (keine zweite Parser-Kopie): jeder Exit ungleich 0
    ist rot; bei Exit 0 gilt nur eine erkannte Zahl ausgefuehrter Tests > 0 als belegt.
    `zaehlbefehl` (Feld `test_zaehlen`) laeuft nur bei unbekannter Zahl (None).
    Eine erkannte Zahl, auch 0, gilt unveraendert."""
    anzahl = _fremd_anzahl_ausgabe(ausgabe)
    if rc != 0:
        return anzahl, "ABBRUCH: Projekt-Testlauf ist rot (Exit %d) - nicht gelandet." % rc
    if anzahl is None and zaehlbefehl is not None:
        anzahl, mangel = _fremd_zaehlen(zaehlbefehl, ordner)
        if mangel:
            return None, mangel
    mangel = _fremd_mindesttests(anzahl)
    if mangel:
        return anzahl, mangel
    return anzahl, None


def _fremd_tests(ordner):
    """Projekt-Pruefung: gehostet nur auf GitHub, lokal im Werkstueck ohne Zeitlimit.

    Gehostet meldet den entfallenden lokalen Lauf (`_fremd_gehostet_melden`); das Merge-Tor entscheidet.
    Rueckgabe: Mangeltext oder None. Lokal gilt:
    Sperr-Exit (-4048 / 4294963248, #3236 E22) ist INFRA; sonst ist jeder Exit ungleich 0 rot, auch pytest 5 (keine Tests gesammelt). Exit 0 allein
    genuegt NICHT: erst eine erkannte Zahl ausgefuehrter Tests > 0 ist gruen (alle
    uebersprungen / leere Menge / unlesbare Zahl sind rot). Ist die Zahl unlesbar und
    steht im Projekt-Feld `test_zaehlen` ein Befehl, liefert dessen letzte Ganzzahl auf stdout sie
    (Auswertung in `_fremd_pruefe_testlauf`, dieselbe fuer den Bau-Graph-Knoten)."""
    art, mangel = _fremd_pruefart(ordner)
    if mangel:
        return mangel
    if art == "gehostet":
        _fremd_gehostet_melden(ordner)
        return None
    befehl, mangel = _fremd_testbefehl(ordner)
    if mangel:
        return mangel
    zaehlbefehl, mangel = _fremd_zaehlbefehl(ordner)
    if mangel:
        return mangel
    print("Projekt-Testlauf: %s" % " ".join(befehl), flush=True)
    try:
        with startkoordination.einlass("landen", None, set_ordner=str(ordner)):
            rc, ausgabe = _fremd_mitlaufend(befehl, ordner)
    except OSError as exc:
        return "ABBRUCH: Testbefehl aus %s nicht startbar - nicht gelandet: %s" % (PROJEKT_DATEI, exc)
    # #3236 E22, Befund 140: libuv EPERM=-4048 bzw. Windows-DWORD 4294963248.
    # Ausgabe bleibt live; dieselben Codes wie eskalation.TEST_INFRA_CODES.
    if rc in (-4048, 4294963248):
        return ("ABBRUCH (INFRA): Datei-Sperre im Werkstueck (Exit %d), kein Code-Fehler; "
                "uebrig gebliebene Prozesse pruefen - nicht gelandet." % rc)
    anzahl, mangel = _fremd_pruefe_testlauf(rc, ausgabe, zaehlbefehl, ordner)
    if mangel:
        return mangel
    print("Projekt-Testlauf: %d Tests ausgeführt" % anzahl, flush=True)
    return None


def _fremd_nach_landen_befehl(ordner):
    """Feld `nach_landen` aus der Projekt-Datei des Werkstuecks (gelandeter Stand):
    (Befehl, None) bei gueltiger Liste, (None, None) bei fehlendem Feld, (None, Mangeltext) sonst.
    Ein erster Eintrag `python` wird `sys.executable`."""
    pfad = Path(ordner) / PROJEKT_DATEI
    try:
        daten = json.loads(pfad.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return None, "WARNUNG nach_landen: Projekt-Datei %s nicht lesbar: %s" % (pfad, exc)
    if not isinstance(daten, dict):
        return None, "WARNUNG nach_landen: Projekt-Datei %s ist kein Objekt." % pfad
    if "nach_landen" not in daten:
        return None, None
    befehl = daten["nach_landen"]
    if not (isinstance(befehl, list) and befehl and all(isinstance(t, str) and t and "\0" not in t for t in befehl)):
        return None, "WARNUNG nach_landen: Projekt-Datei %s: Feld `nach_landen` ist keine nichtleere Liste von Texten." % pfad
    return [sys.executable if befehl[0] == "python" else befehl[0], *befehl[1:]], None


def _messdaten_pfade(pfade):
    """Externe Projekt-/CLI-Eingabe: nur echte relative Unterpfade, keine Git-Pathspecs."""
    if not isinstance(pfade, list) or not pfade:
        raise ValueError("nach_landen_raeumen.pfade braucht eine nichtleere Liste")
    sauber = []
    for pfad in pfade:
        if not isinstance(pfad, str) or not pfad or "\0" in pfad:
            raise ValueError("nach_landen_raeumen.pfade: ungueltiger Pfad")
        pfad = pfad.replace("\\", "/")
        win = PureWindowsPath(pfad)
        if win.drive or win.root or any(t in ("", ".", "..") for t in pfad.split("/")):
            raise ValueError("nach_landen_raeumen.pfade: absolut, Wurzel oder .. verboten: %s" % pfad)
        sauber.append(pfad)
    return sorted(set(sauber))


def _messdaten_einstellung(ordner, pfade=None):
    """Fehlendes Feld ist beim Landen aus; CLI-Pfade erlauben den Abruf vor E2-Projekt.

    E3a hat eine feste 10-MB-Regel; abweichende Projekt-Werte sind kein Loeschauftrag.
    E4: fehlende Datei/Feld und false aktivieren keinen Landungs-Nachlauf;
    explizite Listenpfade funktionieren dennoch fuer jedes Projekt.
    """
    try:
        with (Path(ordner) / PROJEKT_DATEI).open(encoding="utf-8") as f:
            daten = json.load(f)
    except FileNotFoundError:
        return (_messdaten_pfade(pfade), 10) if pfade else None
    if not isinstance(daten, dict):
        raise ValueError("nach_landen_raeumen: Projekt-Datei ist kein Objekt")
    if "nach_landen_raeumen" not in daten:
        if pfade:
            return _messdaten_pfade(pfade), 10
        return None
    feld = daten["nach_landen_raeumen"]
    if feld is False:
        return (_messdaten_pfade(pfade), 10) if pfade else None
    if not isinstance(feld, dict) or "pfade" not in feld or "ab_mb" not in feld:
        raise ValueError("nach_landen_raeumen braucht pfade und ab_mb")
    projekt_pfade = _messdaten_pfade(feld["pfade"])
    ab = feld["ab_mb"]
    if isinstance(ab, bool) or not isinstance(ab, (int, float)) or not 0 < ab < float("inf"):
        raise ValueError("nach_landen_raeumen.ab_mb muss eine endliche positive Zahl sein")
    if ab != 10:
        raise ValueError("E3a verlangt die feste Grenze ab_mb=10")
    return (_messdaten_pfade(pfade) if pfade else projekt_pfade), ab


def _messdaten_kontext(ordner, steuer):
    """Produktionsorte; Tests reichen systemorte mit Wegwerf-Orten hinein."""
    orte = wurzeln.systemorte()
    runtime = Path(orte.hauptordner) / "_runtime/messdaten_raeumen"
    wurzeln_ticket = [Path(ordner)]
    steuer_runtime = Path(steuer) / "_runtime"
    if (os.path.lexists(steuer_runtime)
            and not steuer_runtime.absolute().is_relative_to(Path(ordner).absolute())):
        wurzeln_ticket.append(steuer_runtime)
    return wurzeln_ticket, runtime


def _messdaten_ausgeben(liste, *, dateien=False):
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    if liste["obergrenze"]:
        if liste["belege_geprueft"]:
            print("Messdaten: Obergrenze; Beleg-Verzeichnis %.0f s alt; lokale Zweige nicht aktualisiert."
                  % liste["beleg_alter_s"])
        else:
            print("Messdaten: Obergrenze; Belege nicht geprueft (kein Beleg-Verzeichnis).")
    for grund in liste["uebersprungen"]:
        if isinstance(grund, dict):
            print(f"uebersprungen: {grund['pfad']} ({grund['grund']})")
        else:
            print("uebersprungen: %s" % grund)
    for grund, gruppe in liste["schutz"].items():
        print("behalten: %s: %d (%.6f GB belegt)" % (grund, gruppe["anzahl"], gruppe["bytes"] / 1e9))
    if dateien:
        for eintrag in liste["entfernbar"]:
            print("%s %d Byte belegt" % (eintrag["pfad"], eintrag["bytes"]))
    print("Messdaten: entfernbar %d (%.6f GB belegt), Fehler %d%s"
          % (liste["anzahl"], liste["bytes"] / 1e9, len(liste["fehler"]),
             "; nur Liste, nichts geloescht." if liste["obergrenze"] else "; gepruefte Auswahl."), flush=True)
    for fehler in liste["fehler"]:
        print("WARNUNG nach_landen_raeumen: %s" % fehler, file=sys.stderr)


def _nach_landen_raeumen(ordner, steuer, nr, res, *, projekt):
    """Nur Objekt/LANDED. Ohne M1 strikt lesend; Nachlauf kippt nie die Landung."""
    if res.status != "LANDED" or projekt == "kalter-stern":
        return
    try:
        einstellung = _messdaten_einstellung(ordner)
        if einstellung is None:
            return
        ws, runtime = _messdaten_kontext(ordner, steuer)
        from orca_ticket import kern_raeum_orte_eingebaut, raeum_liste_lesen
        orte = raeum_liste_lesen()
        erlaubt = messdaten_raeumen.projekt_freigegeben(orte, kern_raeum_orte_eingebaut(), projekt)
        if not erlaubt:
            _messdaten_ausgeben(messdaten_raeumen.messdaten_liste(nr, ws, runtime))
            return
        # Wie worker_start._abgekoppelt_starten: eigene verborgene
        # Prozessgruppe, geerbtes Log-Handle; kein zweiter Loeschweg im Elternteil.
        systemorte = wurzeln.systemorte()
        haupt = Path(systemorte.hauptordner)
        skript = Path(systemorte.installierte_kopie) / "scripts/messdaten_raeumen.py"
        if not skript.is_file():
            print(f"Messdaten: Hintergrund-Nachlauf nicht gestartet; Skript fehlt: {skript}", flush=True)
            return
        runtime.mkdir(parents=True, exist_ok=True)
        stempel = datetime.datetime.now().strftime("%Y%m%dT%H%M%S_%f")
        log = runtime / f"landung_{nr}_{stempel}.log"
        with log.open("x", encoding="utf-8") as ausgabe:
            subprocess.Popen(
                [sys.executable, str(skript),
                 "--nr", str(nr), "--ausfuehren", "--json"],
                cwd=str(haupt), stdin=subprocess.DEVNULL,
                stdout=ausgabe, stderr=subprocess.STDOUT,
                env=dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8",
                         KS_SYSTEM_ORT=str(systemorte.system_ort),
                         KS_MAIN_ROOT=str(systemorte.hauptordner),
                         KS_WORKTREES_ROOT=str(systemorte.arbeitsordner_dach),
                         KS_FREMD_ABLAGE=str(systemorte.fremd_ordner)),
                start_new_session=os.name != "nt",
                **verborgen_kwargs(getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)))
        print(f"Messdaten: Hintergrund-Nachlauf gestartet; Ausgabe: {log}", flush=True)
    except (Exception, KeyboardInterrupt, SystemExit) as exc:  # noqa: BLE001 -- Total-Guard: Landeerfolg bleibt.
        # Nachlauf-Systemgrenze; auch defektes stderr/__str__ kippt keine Landung.
        try:
            print("WARNUNG nach_landen_raeumen: nicht vollstaendig - Landung steht.", file=sys.stderr)
            print("Ursache: %s" % exc, file=sys.stderr)
        except (Exception, KeyboardInterrupt, SystemExit):  # noqa: BLE001, S110 -- Auch Fehlerausgabe darf nie werfen.
            pass


def _messdaten_liste(args):
    """Jedes Projekt, auch ohne Feld: vor Lande-Pruefungen ausschliesslich lesen."""
    nr = nr_pruefen(args.nr)
    try:
        if args.papier:
            raise ValueError("--messdaten-liste gilt nur dem Fremd-Werkstueck, nicht --papier")
        ordner = _landeordner_suchen(args, nr)
        projekt = _ticket_projekt(nr)
        if projekt is None:
            raise ValueError("--messdaten-liste braucht eine Projekt-Marke projekt:<name> am Ticket")
        werk, steuer = _fremd_orte(args, nr, projekt, ordner)
        if not Path(werk).is_dir():
            raise ValueError(f"Werkstueck-Ordner fehlt oder ist kein Ordner: {werk}")
        einstellung = _messdaten_einstellung(werk, args.messdaten_liste)
        ws, runtime = _messdaten_kontext(werk, steuer)
        pfade = einstellung[0] if args.messdaten_liste else None
        if pfade is not None:
            print(f"Messdaten: Anzeige ausdruecklich eingeschraenkt auf Werkstueck-Pfade: {', '.join(pfade)}")
        liste = messdaten_raeumen.messdaten_liste(nr, ws, runtime, pfade=pfade)
        _messdaten_ausgeben(liste, dateien=True)
        return 2 if liste["fehler"] else 0
    except (OSError, ValueError, messdaten_raeumen.NichtPruefbar, wurzeln.WurzelFehler) as exc:
        print("ABBRUCH nach_landen_raeumen: %s" % exc, file=sys.stderr)
        return 2


def _nach_landen(ordner, hauptordner, res):
    """Nachlauf des Projekts nach der Landung (nur Fremd-Weg). Rueckgabe 0 oder EXIT_NACHZUG_OFFEN."""
    befehl, mangel = _fremd_nach_landen_befehl(ordner)
    if mangel:
        print(mangel, file=sys.stderr)
        return EXIT_NACHZUG_OFFEN
    if befehl is None:
        return 0
    # Argumentgrenzen erhalten: Windows-Quoting bzw. POSIX-Shell-Quoting
    text = subprocess.list2cmdline(befehl) if os.name == "nt" else shlex.join(befehl)
    if res.status != "LANDED":
        print("nach_landen uebersprungen: Nachzug offen - selbst ausfuehren: %s in %s" % (text, hauptordner),
              flush=True)
        return 0
    print("nach_landen: %s" % text, flush=True)
    try:
        with startkoordination.einlass("landen", None, set_ordner=str(ordner)):
            # Ohne stdin erbt das Kind die Eingabe der Sitzung; unter CREATE_NO_WINDOW scheiterte so
            # `git pull` (Fetch Exit 128, Nachlauf Exit 1, #4329). Nachlauf liest nie Eingabe.
            rc = subprocess.run(befehl, cwd=str(hauptordner), stdin=subprocess.DEVNULL,
                                **verborgen_kwargs()).returncode
    except (OSError, ValueError) as exc:
        print("nach_landen: nicht startbar: %s - Landung steht." % exc, file=sys.stderr, flush=True)
        return EXIT_NACHZUG_OFFEN
    print("nach_landen: Exit %d" % rc, flush=True)
    return 0 if rc == 0 else EXIT_NACHZUG_OFFEN


FORM_ENDE = object()                 # U5-6: Grenze zwischen gesammeltem Formblock und Landung


def _landen_tests_wert(nr, ergebnis, stand):
    """W1a-E2: `landen_tests_gruen` nach dem Pflicht-Testlauf schreiben (Aufruf in
    `_pruefreihe`, vor dem Abbruch bei Rot). Tor wie am Welle-Abschluss:
    `KS_SPUREN_AN` (ohne ihn gibt es keine Huelle, also nichts zu schreiben);
    jeder Fehler an der Systemgrenze Langfuse ist eine laute Zeile, die Landung
    laeuft weiter (fail-open, Muster `pruefvorgang_zaehler._bewertung_nach_zaehlung`).
    Der Testergebnis-Text steht in `stand["tests_zeile"]` fuer die Lande-
    Telemetrie-Zeile (auch wenn das Schreiben scheitert — das Ergebnis ist
    bekannt). Rueckgabe: True = gesendet. E15: jeder Grund eines Nicht-Schreibens
    steht in `stand["landen_tests_grund"]` (die Zeile nennt ihn); bei „keine
    Bau-Huelle“ + Zweig mit Commits + Claude-Trailer lautet er „keine Bau-Hülle:
    nativer Bau (<modelle>)“."""
    stand.pop("landen_tests_grund", None)
    try:
        import langfuse_bewertung as lb        # Systemgrenze: bewertungsseitiger Import nur hier
    except ImportError as exc:
        grund = " ".join(str(exc).split()) or type(exc).__name__
        print("[landen] landen_tests_gruen nicht geschrieben (Import): %s" % grund,
              file=sys.stderr)
        stand["landen_tests_grund"] = "Import: %s" % grund
        return False
    stand["tests_zeile"] = "Tests %s (%s, %.1f s)" % (
        "gruen" if ergebnis.gruen else "rot",
        lb.testanzahl_text(ergebnis.anzahl), ergebnis.dauer_s)
    if not lb.pruefvorgang_zaehler._spuren_an():
        print("Mitschrift aus (KS_SPUREN_AN nicht an) — landen_tests_gruen nicht "
              "geschrieben", file=sys.stderr)
        stand["landen_tests_grund"] = "Mitschrift aus (KS_SPUREN_AN nicht an)"
        return False
    try:
        gesendet, grund = lb.schreibe_landen_tests_gruen_mit_grund(
            "ticket-%s" % nr, nr, gruen=ergebnis.gruen, testanzahl=ergebnis.anzahl,
            dauer_s=ergebnis.dauer_s)
    except lb.spuren_backend.SpurenBackendFehler as exc:
        grund = "Spuren-Backend: %s" % (" ".join(str(exc).split()) or type(exc).__name__)
        print("[landen] landen_tests_gruen nicht geschrieben (%s)" % grund, file=sys.stderr)
        stand["landen_tests_grund"] = grund
        return False
    if gesendet:
        return True
    if grund.startswith(lb.GRUND_KEINE_BAU_HUELLE):
        nativ = _nativer_bau_text("HEAD")
        if nativ:
            grund = nativ
    stand["landen_tests_grund"] = grund or "Grund nicht gemeldet"
    return False


def _nativer_bau_text(zweig, commits=None):
    """E15: „keine Bau-Hülle: nativer Bau (<modelle>)“, wenn der Zweig >=1 Commit vor main hat
    und `bilanz_belege.bau_modelle` Claude-Modelle aus den Trailern findet; sonst "".
    Eine nicht lesbare Commit-Zahl oder eine Ausnahme beim Trailer-Lesen ist laut (stderr)
    und liefert "". Ein git-Fehler innerhalb von `bau_modelle` kommt dort nach dessen
    Vertrag still als `[]` zurueck (bilanz_belege.py, fail-soft) und liefert hier ebenfalls
    "" — in beiden Faellen behaelt der Aufrufer den ehrlichen Grund aus der Bewertung."""
    try:
        import bilanz_belege                   # Systemgrenze: Beleg nur hier
        if commits is None:
            commits = _commits_vor_main(zweig)
        if commits is None:
            print("[landen] nativer Bau nicht pruefbar: Commit-Zahl nicht bestimmbar",
                  file=sys.stderr)
            return ""
        if commits < 1:
            return ""
        modelle = bilanz_belege.bau_modelle("origin/main", zweig, os.getcwd())
    except Exception as exc:                   # noqa: BLE001 — Melder, Landung bleibt fail-open
        print("[landen] nativer Bau nicht pruefbar (%s): %s"
              % (type(exc).__name__, " ".join(str(exc).split())), file=sys.stderr)
        return ""
    if not modelle:
        return ""
    return "keine Bau-Hülle: nativer Bau (%s)" % ", ".join(modelle)


def _ist_abgeloester_versuch(pruefung_id):
    """Kennung der Uebergabe fuer einen ersetzten Versuch (auch fehlende Nummer)."""
    return re.search(r"~v(?:[0-9]+|fehlt)$", pruefung_id) is not None


def _vermerke_schreiben(vermerke, schreiben):
    """W1b-E1: die zwei schreibenden NO-GO-Vermerke als `fund_bestaetigt` senden.
    `stimmte` -> 1, `stimmte-nicht` -> 0, `beobachtung` -> kein Wert (W-BEWERTUNG B1).
    Tor wie `_landen_tests_wert`: `KS_SPUREN_AN` (ohne Mitschrift nichts zu schreiben);
    jeder Fehler an der Systemgrenze Langfuse ist eine laute Zeile, die Landung laeuft
    weiter. Im Probelauf (`schreiben=False`) wird nie geschrieben.
    Rueckgabe: die Huellen-IDs, deren Wert dieser Aufruf erfolgreich geschrieben hat."""
    bewertet = set()
    if not vermerke:
        return bewertet
    try:
        import langfuse_bewertung as lb        # Systemgrenze: bewertungsseitiger Import nur hier
    except ImportError as exc:
        print("[landen] NO-GO-Vermerke nicht geschrieben (Import): %s"
              % " ".join(str(exc).split()), file=sys.stderr)
        return bewertet
    if not schreiben:
        print("NO-GO-Vermerke: %d Zeilen gelesen (Probelauf, kein Wert geschrieben)"
              % len(vermerke))
        return bewertet
    if not lb.pruefvorgang_zaehler._spuren_an():
        print("[landen] NO-GO-Vermerke nicht geschrieben (Mitschrift aus, KS_SPUREN_AN nicht an)",
              file=sys.stderr)
        return bewertet
    for pruefung_id, platz, urteil, grund in vermerke:
        if _ist_abgeloester_versuch(pruefung_id):
            print("NO-GO-Vermerk %s Platz %d: abgelöster Versuch, kein Wert; "
                  "Router-Urteil im Grund vermerkt" % (pruefung_id, platz))
            continue
        if urteil == "beobachtung":
            print("NO-GO-Vermerk %s Platz %d: beobachtung, kein Wert"
                  % (pruefung_id, platz))
            continue
        try:
            huelle_id, zeile = lb.fund_schreiben(pruefung_id, platz, NO_GO_FUND[urteil], grund)
        except lb.spuren_backend.SpurenBackendFehler as exc:
            print("[landen] NO-GO-Vermerk %s Platz %d nicht geschrieben: %s"
                  % (pruefung_id, platz, " ".join(str(exc).split())), file=sys.stderr)
            continue
        bewertet.add(huelle_id)
        print(zeile)
        if urteil == "stimmte":
            try:
                print(lb.paar_signal(pruefung_id))
            except lb.spuren_backend.SpurenBackendFehler as exc:
                print("[landen] paar_signal %s nicht geschrieben: %s"
                      % (pruefung_id, " ".join(str(exc).split())), file=sys.stderr)
    return bewertet


def _fehlende_vermerke(nr, vermerke):
    """W1b-E1: NO-GO-Pruefer-Laeufe des Tickets (Kennung `ticket-<nr>`) ohne Vermerk als
    Einfuege-Zeilen auf stderr. Lese-Weg ist der vorhandene: `spuren_backend.laeufe_der_welle`
    (Huellen samt `pruef_urteil`), das Urteil liest `langfuse_bewertung._auswertbares_urteil`;
    Grenze `spuren_backend.LANGFUSE_MAX_LAUFE` (Wert 1000, Quelle dort; erreicht = laut
    "unvollstaendig"), keine eigene Abfrage. Fail-soft: Langfuse aus oder fehlerhaft ist eine
    laute Zeile, die Landung laeuft weiter; fehlende Einzelvermerke blockieren nicht
    (Router-Wahl B5 Nr. 2). Nach erfolgreicher Abfrage immer eine Zaehlzeile (Laeufe, NO-GO,
    ohne Vermerk, ohne Kennung), damit eine leere Kennung nicht stumm bleibt. Invariante: K
    (ohne Vermerk) zaehlt (pruefung_id, platz)-Paare, U (ohne Kennung) uebersprungene NO-GO-Laeufe
    ohne pruefung_id/pruef_platz, also Laeufe."""
    try:
        import langfuse_bewertung as lb       # Systemgrenze: Lese-Weg nur hier
        import spuren_backend as sb
    except ImportError as exc:
        print("[landen] NO-GO-Abgleich nicht ausgefuehrt (Import): %s"
              % " ".join(str(exc).split()), file=sys.stderr)
        return
    if not lb.pruefvorgang_zaehler._spuren_an():
        print("[landen] NO-GO-Abgleich nicht ausgefuehrt (Mitschrift aus, KS_SPUREN_AN nicht an)",
              file=sys.stderr)
        return
    try:
        huellen, abgeschnitten = sb.laeufe_der_welle("ticket-%s" % nr)
    except sb.SpurenBackendFehler as exc:
        print("[landen] NO-GO-Abgleich nicht moeglich: %s"
              % " ".join(str(exc).split()), file=sys.stderr)
        return
    if abgeschnitten:
        print("[landen] NO-GO-Abgleich unvollstaendig: Huellen-Abfrage an der Grenze %d "
              "abgeschnitten - die Liste kann Luecken uebersehen" % sb.LANGFUSE_MAX_LAUFE,
              file=sys.stderr)
    vorhanden = {(pruefung_id, platz) for pruefung_id, platz, _u, _g in vermerke}
    hoechste_versuche = {}
    for huelle in huellen:
        meta = lb._metadaten(huelle)
        roh_id = meta.get(sb.MERKMAL_PRUEFUNG)
        roh_platz = meta.get(sb.MERKMAL_PRUEF_PLATZ)
        if isinstance(roh_id, str) and roh_id.strip() and str(roh_platz) in ("0", "1"):
            paar = (roh_id.strip(), int(str(roh_platz)))
            hoechste_versuche[paar] = max(hoechste_versuche.get(paar, lb._versuch(meta)),
                                         lb._versuch(meta))
    fehlend = set()
    ohne_kennung = 0
    for huelle in huellen:
        if lb._auswertbares_urteil(huelle) != lb.NO_GO:
            continue
        meta = lb._metadaten(huelle)
        roh_id = meta.get(sb.MERKMAL_PRUEFUNG)
        roh_platz = meta.get(sb.MERKMAL_PRUEF_PLATZ)
        if not (isinstance(roh_id, str) and roh_id.strip() and str(roh_platz) in ("0", "1")):
            print("[landen] NO-GO-Lauf ohne pruefung_id/pruef_platz uebersprungen: %s"
                  % lb._huellen_id(huelle), file=sys.stderr)
            ohne_kennung += 1
            continue
        pruefung_id = roh_id.strip()
        platz = int(str(roh_platz))
        if lb._versuch(meta) < hoechste_versuche[(pruefung_id, platz)]:
            versuch = meta.get(sb.MERKMAL_PRUEF_VERSUCH)
            pruefung_id += "~v%s" % (versuch if versuch is not None else "fehlt")
        if (pruefung_id, platz) not in vorhanden:
            fehlend.add((pruefung_id, platz))
    for pruefung_id, platz in sorted(fehlend):
        if _ist_abgeloester_versuch(pruefung_id):
            print("FEHLENDER NO-GO-VERMERK Ticket #%s: %s %d beobachtung <Grund>"
                  % (nr, pruefung_id, platz), file=sys.stderr)
            continue
        print("FEHLENDER NO-GO-VERMERK Ticket #%s: %s %d stimmte|stimmte-nicht|beobachtung "
              "<Grund>" % (nr, pruefung_id, platz), file=sys.stderr)
    nogo = sum(1 for h in huellen if lb._auswertbares_urteil(h) == lb.NO_GO)
    zeile = ("NO-GO-Abgleich ticket-%s: %d Laeufe, %d NO-GO, %d ohne Vermerk, "
             "%d ohne Kennung" % (nr, len(huellen), nogo, len(fehlend), ohne_kennung))
    if not huellen:
        zeile += (" - keine Laeufe unter dieser welle_id; liefen Pruefungen mit eigener "
                  "--welle-id, fehlen sie hier")
    print(zeile, file=sys.stderr)


def _pr_landung(pr_nr, ordner=None):
    """W2-E2: Ticket und Landungs-Fenster zu einem PR: (ticket_nr, merged_at,
    vorgaenger_merged_at, "") oder (None, None, None, Grund). Abbildung in
    `langfuse_bewertung.pr_landung` (Naht `welle_merge._gh_json`)."""
    import langfuse_bewertung as lb
    return lb.pr_landung(pr_nr, str(ordner or SKRIPTE))


def _sitzungs_verbrauch(nr, ziel):
    """W-MW-1a: Steuer-Ticket auch nach Papier-/Werkstueck-Landung lesen."""
    nachholen = None
    try:
        import cli_adapter
        if not cli_adapter._trace_an():
            return None
        steuer = str(Path(ziel.steuer).resolve())
        # Die Grundkopie ueberlebt den Ticket-Ordner; CWD-unabhaengig.
        skript = Path(wurzeln.DEFAULT_MAIN_ROOT).resolve() / "scripts/sitzungs_verbrauch.py"
        nachholen = "python " + subprocess.list2cmdline(
            [str(skript), str(nr), "--schreiben", "--steuer-ordner", steuer])
        befehl = [sys.executable, str(SKRIPTE / "sitzungs_verbrauch.py"),
                  str(nr), "--schreiben", "--steuer-ordner", steuer]
        # Eigener Prozess: _mit_trace darf die Umgebung der Landung nicht aendern.
        erg = subprocess.run(befehl, stdin=subprocess.DEVNULL, check=False,
                             **verborgen_kwargs())
        if erg.returncode == 3:  # sitzungs_verbrauch: nur unlesbare Zeilen uebrig
            print("[landen] Sitzungs-Verbrauch: Zahl-Luecke durch unlesbare Zeilen; "
                  "alles Lesbare geschrieben.", file=sys.stderr)
        elif erg.returncode:
            print("[landen] Sitzungs-Verbrauch nicht vollstaendig geschrieben; "
                  "Nachholen: " + nachholen, file=sys.stderr)
        return None
    except Exception:  # Telemetrie-Grenze; keine Mitschrift-/Exception-Inhalte ausgeben
        if nachholen is None:
            print("[landen] Sitzungs-Verbrauch nicht geschrieben; "
                  "Ordner/Pfade nicht bestimmbar.", file=sys.stderr)
        else:
            print("[landen] Sitzungs-Verbrauch nicht geschrieben; Nachholen: " + nachholen,
                  file=sys.stderr)
        return None


def _merge_nachlese(ordner=None):
    """W2-E1: am Ende von `landen` das Merge-Ergebnis frueherer Tickets nachlesen
    (`langfuse_bewertung.nachlese`, Wert `merge_tests_gruen`). Tor `KS_SPUREN_AN`; fail-soft
    an der Systemgrenze gh/Langfuse: jede Ausnahme und jeder Einzelfehler ist eine laute
    stderr-Zeile, die Landung ist da schon gelaufen und bleibt unberuehrt. Nur lesende gh-Befehle,
    kein Warten auf laufende Merge-Laeufe (der naechste `landen` holt sie nach)."""
    try:
        import langfuse_bewertung as lb
        if not lb.pruefvorgang_zaehler._spuren_an():
            print("[landen] merge_tests_gruen: Nachlese uebersprungen (Mitschrift aus, "
                  "KS_SPUREN_AN nicht an)", file=sys.stderr)
            return None
        erg = lb.nachlese(ordner=str(ordner or SKRIPTE))
    except Exception as exc:                   # noqa: BLE001 — Melder, kein Tor
        print("[landen] merge_tests_gruen: Nachlese nicht ausgefuehrt (%s): %s"
              % (type(exc).__name__, " ".join(str(exc).split())), file=sys.stderr)
        return None
    print("[landen] " + erg.zeile())
    for warnung in erg.warnungen:
        print("[landen] merge_tests_gruen: Warnung: %s" % " ".join(warnung.split()), file=sys.stderr)
    for fehler in erg.fehler:
        print("[landen] merge_tests_gruen: %s" % " ".join(fehler.split()), file=sys.stderr)
    return erg


def _fund_einordnungen_schreiben(nr, funde, ordner):
    """Nur nach echter eigener Landung; Spuren aus = kein Netz/Schreiben."""
    try:
        import langfuse_bewertung as lb
        if not lb.pruefvorgang_zaehler._spuren_an():
            if funde:
                print("[landen] fund_einordnung nicht geschrieben (Mitschrift aus, "
                      "KS_SPUREN_AN nicht an)", file=sys.stderr)
            return
        lb.schreibe_fund_einordnungen(funde, nr, ordner)
    except Exception as exc:  # Telemetrie-Grenze darf eine Landung nie zuruecknehmen
        print("[landen] fund_einordnung nicht geschrieben: %s" %
              (" ".join(str(exc).split()) or type(exc).__name__), file=sys.stderr)


def _folge_uebersehen_schreiben(nr, folge, ordner=None):
    """W2-E2: je `uebersehen`-Eintrag aus `Folge von` den Wert `fehler_uebersehen` an die
    GO-Plaetze eines Audits schreiben (`langfuse_bewertung.fehler_uebersehen`): bei `PR #N`
    das letzte Audit vor der Landung von PR #N (nach der des Vorgaenger-PR desselben Zweigs),
    bei `Ticket #N` das letzte Audit des Tickets; `umfeld` schreibt nichts (Kontra Lauf 20261104T135058: ein GO-Pruefer
    wird nicht fuer einen Fehler belastet, den es beim Audit noch nicht gab). Je Eintrag EINE
    Zeile, was geschah. Tor wie `_vermerke_schreiben` (`KS_SPUREN_AN`); jeder Fehler an der
    Systemgrenze Langfuse/gh ist eine laute stderr-Zeile. Aufruf nur in `cmd_landen` NACH der
    echten Landung (Konzept: die Pruefer werden belastet, weil der Folge-Fix gelandet ist; nie im
    Probelauf, nie bei gescheiterter Landung)."""
    if not folge:
        return
    try:
        import langfuse_bewertung as lb        # Systemgrenze: bewertungsseitiger Import nur hier
    except ImportError as exc:
        print("[landen] fehler_uebersehen nicht geschrieben (Import): %s"
              % " ".join(str(exc).split()), file=sys.stderr)
        return
    spuren_an = lb.pruefvorgang_zaehler._spuren_an()
    for art, nummer, folgeart in folge:
        if folgeart != "uebersehen":
            print("Folge von %s #%d umfeld: kein Wert" % (art, nummer))
            continue
        if not spuren_an:
            print("[landen] fehler_uebersehen fuer %s #%d nicht geschrieben (Mitschrift aus, "
                  "KS_SPUREN_AN nicht an)" % (art, nummer), file=sys.stderr)
            continue
        fenster = {}
        if art == "PR":
            frueher, bis, ab, grund = _pr_landung(nummer, ordner)
            if frueher is None:
                print("[landen] fehler_uebersehen: PR #%d nicht auf ein Ticket abbildbar (%s)"
                      % (nummer, " ".join(grund.split()).encode("ascii", "replace").decode()),
                      file=sys.stderr)
                continue
            fenster = {"bis": bis, "ab": ab}
        else:
            frueher = str(nummer)
        try:
            erg = lb.fehler_uebersehen(frueher, art, nummer, nr, **fenster)
        except lb.spuren_backend.SpurenBackendFehler as exc:
            print("[landen] fehler_uebersehen: Langfuse nicht erreichbar fuer ticket-%s: %s"
                  % (frueher, " ".join(str(exc).split())), file=sys.stderr)
            continue
        if erg.abgeschnitten:
            print("[landen] fehler_uebersehen ticket-%s nicht geschrieben: Huellen-Liste "
                  "abgeschnitten (Grenze %d), Ziel ungewiss"
                  % (frueher, lb.spuren_backend.LANGFUSE_MAX_LAUFE), file=sys.stderr)
            continue
        if not erg.pruefung_id:
            if art == "PR":
                print("[landen] fehler_uebersehen: keine Audit-Pruefung zu PR #%d (ticket-%s) "
                      "vor dessen Landung gefunden" % (nummer, frueher), file=sys.stderr)
            else:
                print("[landen] fehler_uebersehen: keine Audit-Pruefung zu ticket-%s in "
                      "Langfuse gefunden" % frueher, file=sys.stderr)
            continue
        for zeile in erg.fehler:
            print("[landen] fehler_uebersehen ticket-%s nicht geschrieben: %s"
                  % (frueher, zeile), file=sys.stderr)
        print("fehler_uebersehen an %d GO-Plaetze von ticket-%s (Pruefung %s)%s"
              % (len(erg.geschrieben), frueher, erg.pruefung_id,
                 ", %d Platz/Plaetze ohne GO uebersprungen" % erg.uebersprungen
                 if erg.uebersprungen else ""))


def _landen_sichtung(nr, ordner, schreiben=True):
    """Einzige fail-soft-Systemgrenze: Sichtung ist niemals ein Lande-Gate."""
    if not schreiben:
        return
    import befunde
    # Der Schreiber ist an das Bau-System gebunden, NICHT an das landende
    # Werkstueck. Auch im Fremd-Weg im tatsaechlichen Akten-Repo sichern.
    akte = befunde.AUSFALL.resolve()
    akten_git = git("rev-parse", "--show-toplevel", cwd=str(befunde.REPO), check=False)
    if akten_git.returncode:
        print("[landen] Sichtung: Akten-Repo nicht ermittelbar: %s; Sichtung "
              "ausgelassen, Landung laeuft weiter" % akten_git.stderr.strip(), file=sys.stderr)
        return
    akten_repo = Path(akten_git.stdout.strip())
    akten_pfad = akte.relative_to(akten_repo).as_posix()

    def akten_pfade():
        # Ticket #2019: neue Ausfall-Zeilen liegen als Einzeldateien im Ordner neben der Hauptdatei
        # (der Ordner entsteht erst mit der ersten Zeile; ein fehlender Pfad liesse `git add` scheitern).
        ordner = befunde.einzel_ordner("ausfall")
        if ordner.is_dir():
            return [akten_pfad, ordner.resolve().relative_to(akten_repo).as_posix()]
        return [akten_pfad]

    if git("status", "--porcelain", "--", *akten_pfade(),
           cwd=str(akten_repo)).stdout.strip():
        print("[landen] Sichtung: Ausfall-Akte bereits uncommittet: %s; "
              "Sichtung ausgelassen, keine fremden Aenderungen committet; "
              "Landung laeuft weiter" % akte, file=sys.stderr)
        return
    try:
        import go_sichtung_lauf
        go_sichtung_lauf.sichten(nr)
    except Exception as exc:
        import traceback
        print("[landen] Sichtung: %s: %s; Landung laeuft weiter (Ordner %s)" %
              (type(exc).__name__, exc, ordner), file=sys.stderr)
        traceback.print_exc()
        print("[landen] Sichtung: nicht abgeschlossen; fehlende Zahlen sind nicht ermittelbar, "
              "kein Nullwert; siehe Fehler/gegebenenfalls Teilbilanz oben", file=sys.stderr)
    # Auch Teilbefunde eines ausgefallenen Laufs vor dem Push sichern. Nur die
    # Ausfall-Akte gehoert diesem Schritt, niemals fremde Aenderungen mitnehmen.
    pfade = akten_pfade()
    if git("status", "--porcelain", "--", *pfade, cwd=str(akten_repo)).stdout.strip():
        git("add", "--", *pfade, cwd=str(akten_repo))
        git("commit", "--only", "-m",
            "Ticket #%s: Pruefer-Ausfaelle der Sichtung, Refs #%s" % (nr, nr),
            "--", *pfade, cwd=str(akten_repo))
        if akten_repo.resolve() != Path(ordner).resolve():
            print("[landen] Sichtung: Ausfall-Akte im Bau-System %s committet; "
                  "nicht Teil des Fremdprojekt-Pushs, dort regulaer landen." % akten_repo)


def _landen_vermerke(nr, uebergabe, schreiben=True, ordner=None, bewertet=None):
    """W1b-E1: die zwei Uebergabe-Abschnitte lesen und ausgeben (Aufruf in `_pruefreihe`
    nach der Formpruefung, vor Rebase und Testlauf).

    - `NO-GO-Vermerke`: je Zeile `<pruefung_id> <platz> stimmte|stimmte-nicht|beobachtung
      [Grund]`; stimmte/stimmte-nicht schreiben `fund_bestaetigt` 1/0 (nur echte Landung),
      beobachtung schreibt nichts; oder "keine NO-GO".
    - `Folge von`: `PR #N uebersehen|umfeld` / `Ticket #N uebersehen|umfeld` oder "keins";
      gelesen und ausgegeben und zurueckgegeben; das Schreiben von `fehler_uebersehen` (W2-E2)
      folgt erst nach der Landung in `cmd_landen` (`_folge_uebersehen_schreiben`).
    - Fehlende Vermerke zu NO-GO-Laeufen des Tickets: je Luecke eine Einfuege-Zeile (auch
      im Probelauf), kein Abbruch.
    `bewertet` (Menge des Aufrufers) nimmt die Huellen-IDs der geschriebenen Vermerke auf.
    Alles an der Systemgrenze Langfuse fail-soft. Rueckgabe: die gelesene `Folge von`-Liste
    `[(art, nummer, folgeart)]` (leer ohne Uebergabe)."""
    if not uebergabe:
        return []
    abschnitte = _abschnitte_zerlegen(uebergabe)
    vermerke, unlesbar = _nogovermerke_lesen(abschnitte.get(NO_GO_UEBERSCHRIFT, []))
    for zeile in unlesbar:
        print("[landen] NO-GO-Vermerk nicht lesbar (Format `<pruefung_id> <platz> "
              "stimmte|stimmte-nicht|beobachtung [Grund]`, optional mit `- `): %s" % zeile, file=sys.stderr)
    folge, folge_unlesbar = _folge_von_lesen(abschnitte.get(FOLGE_UEBERSCHRIFT, []))
    for zeile in folge_unlesbar:
        print("[landen] Folge-von-Zeile nicht lesbar (Format `PR #N|Ticket #N "
              "uebersehen|umfeld`): %s" % zeile, file=sys.stderr)
    geschrieben = _vermerke_schreiben(vermerke, schreiben)
    if bewertet is not None:
        bewertet.update(geschrieben)
    print("Folge von: %s" % (
        "; ".join("%s #%d %s" % (art, nummer, folgeart) for art, nummer, folgeart in folge)
        or FOLGE_KEINE))
    _fehlende_vermerke(nr, vermerke)
    return folge


def _abschluss_stand(zaehlung, anlass_aus, anlass_ausfall, nativ=""):
    """W1a (R5, Audit-1): der Sendestand des Bausteins fuer die Lande-
    Telemetrie-Zeile — aus dem strukturierten Schreibstand am Rueckgabewert
    (`PruefvorgangZaehlung.wellen_werte_*`), nicht aus einer Textsuche in der
    Ausgabe: die Summenzeile enthaelt „übersprungene Werte: 0“ auch bei
    vollstaendigem Schreiben. Vollstaendig heisst: alle drei Werte geschrieben
    (uebersprungen == 0, ohne abgeschnittene Abfrage, ohne Schreibfehler und
    ohne Ausfaelle); jede andere Zahl ist unvollstaendig und nennt es.
    `anlass_aus`/`anlass_ausfall` sind die Anlass-Konstanten
    (`pruefvorgang_zaehler.WELLEN_WERTE_ANLASS_*`) — der Import liegt im
    Baustein-Aufruf, hier reicht das Objekt."""
    if anlass_aus == getattr(zaehlung, "wellen_werte_anlass", None):
        return "nicht geschrieben (Tracing aus)"
    if anlass_ausfall == getattr(zaehlung, "wellen_werte_anlass", None):
        grund = " ".join(str(getattr(zaehlung, "wellen_werte_ausfall_grund", "")).split())
        if not grund:
            return "nicht geschrieben (Bewertung fehlgeschlagen)"
        return "nicht geschrieben (%s)" % grund
    bewertung = getattr(zaehlung, "wellen_werte_bewertung", None)
    if bewertung is None:
        # Kein belastbarer Stand: nicht als Erfolg ausweisen, sondern laut nennen.
        return "nicht geschrieben (kein Schreibstand)"
    if (getattr(bewertung, "uebersprungen", None) == 0
            and not getattr(bewertung, "abgeschnitten", False)
            and not getattr(bewertung, "fehler", None)
            and not getattr(bewertung, "ausfaelle", None)):
        return "geschrieben"
    gruende = _abschluss_gruende(bewertung, nativ)
    if not gruende:
        gruende = ["%s \u00fcbersprungene(r) Wert(e) ohne ausgewiesenen Grund"
                   % getattr(bewertung, "uebersprungen", "?")]
    return "unvollst\u00e4ndig (%s)" % "; ".join(gruende)


_UEBERSPRUNGEN_ZEILE = re.compile(r"^\S+ \u00fcbersprungen \((.*)\)$")


def _abschluss_gruende(bewertung, nativ=""):
    """E15: die Gruende eines unvollstaendigen Bausteins aus der Bewertung \u2014 \u201e<name>
    \u00fcbersprungen (<grund>)\u201c-Zeilen, `fehler`, `ausfaelle`, `abgeschnitten`. Gleiche Gruende
    werden mit Anzahl zusammengefasst (\u201e2\u00d7 \u2026\u201c), ohne Abschneiden. Bei `ohne_bau_huelle` und
    `nativ` (Text \u201ekeine Bau-H\u00fclle: nativer Bau (\u2026)\u201c) ersetzt `nativ` den Grund \u201ekeine Bau-H\u00fclle\u201c."""
    zaehler = {}                                  # dict behaelt die Reihenfolge des ersten Auftretens

    def ein(grund):
        grund = " ".join(str(grund).split())
        if grund:
            zaehler[grund] = zaehler.get(grund, 0) + 1

    for zeile in getattr(bewertung, "zeilen", None) or []:
        treffer = _UEBERSPRUNGEN_ZEILE.match(str(zeile).strip())
        if not treffer:
            continue
        grund = treffer.group(1)
        if nativ and getattr(bewertung, "ohne_bau_huelle", False) and grund.startswith("keine Bau-H\u00fclle"):
            grund = nativ
        ein(grund)
    for fehler in getattr(bewertung, "fehler", None) or []:
        ein("Fehler: %s" % fehler)
    for ausfall in getattr(bewertung, "ausfaelle", None) or []:
        ein("Ausfall: %s" % ausfall)
    if getattr(bewertung, "abgeschnitten", False):
        ein("Abfrage abgeschnitten")
    return ["%d\u00d7 %s" % (n, g) if n > 1 else g for g, n in zaehler.items()]


def _abschluss_baustein(nr, stand, zweig="HEAD"):
    """W1a-E1: den Abschluss-Baustein aufrufen (Welle `ticket-<nr>`, Aufruf in
    `cmd_landen` nach dem Pflicht-Testlauf, vor dem PR): Zaehlung, „Modelle je
    Rolle" und die drei Wellen-Werte samt Luecken-Zeile — Pflicht, ohne Tor.
    Fail-open an der Systemgrenze Langfuse: jeder Fehler ist eine laute Zeile,
    die Landung laeuft weiter; Zeitgrenze `spuren_backend.HTTP_TIMEOUT_S` (10 s).
    Die Baustein-Ausgabe wird 1:1 durchgeleitet; den Sendestand fuer die Lande-
    Telemetrie-Zeile am Issue liefert der strukturierte Schreibstand am
    Rueckgabewert (`PruefvorgangZaehlung.wellen_werte_*`, `_abschluss_stand`,
    R5 Audit 1) — keine Textsuche in der Ausgabe. Der Baustein laeuft IMMER
    (Audit Runde 2): er druckt Zaehlung und „Modelle je Rolle" auch ohne
    `KS_SPUREN_AN`; erst der Schreibteil der Wellen-Werte ist schalterabhaengig
    (`pruefvorgang_zaehler.drucke_abschluss_baustein` sperrt ihn selbst). Der
    Stand meldet dann sichtbar „nicht geschrieben (Tracing aus)"."""
    try:
        import pruefvorgang_zaehler           # Systemgrenze: Import + Abfrage nur hier
    except ImportError as exc:                # R5 (Audit 3): laut, kein Abbruch der Landung
        grund = " ".join(str(exc).split()) or type(exc).__name__
        print("[landen] Abschluss-Baustein nicht ausgefuehrt (Import): %s" % grund, file=sys.stderr)
        stand["abschluss_baustein"] = "nicht geschrieben (Import: %s)" % grund
        return
    aus, fehl = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(aus), contextlib.redirect_stderr(fehl):
            # `bewertete_huellen` fehlt, wenn dieser Lauf keine Vermerke gelesen hat.
            zaehlung = pruefvorgang_zaehler.drucke_abschluss_baustein(
                "ticket-%s" % nr, bewertete_huellen=stand.get("bewertete_huellen", frozenset()))
    except Exception as exc:                   # noqa: BLE001 — Melder, kein Tor
        grund = " ".join(str(exc).split()) or type(exc).__name__
        print("[landen] Abschluss-Baustein nicht ausgefuehrt (%s): %s"
              % (type(exc).__name__, grund), file=sys.stderr)
        stand["abschluss_baustein"] = "Fehler: %s" % grund
        return
    sys.stdout.write(aus.getvalue())
    sys.stderr.write(fehl.getvalue())
    bewertung = zaehlung.wellen_werte_bewertung
    ohne_bau = bewertung is not None and bewertung.ohne_bau_huelle
    mitschrift_aus = (
        zaehlung.wellen_werte_anlass == pruefvorgang_zaehler.WELLEN_WERTE_ANLASS_AUS
        and not zaehlung.gruende and zaehlung.bau_huellen == 0)
    nativ = ""
    if ohne_bau or mitschrift_aus:
        commits = _commits_vor_main(zweig)
        if ohne_bau and commits is not None and commits >= 1:
            nativ = _nativer_bau_text(zweig, commits)
        if commits is None:
            print("[landen] Abschluss-Baustein: Commit-Zahl nicht bestimmbar", file=sys.stderr)
        elif commits >= 1:
            if ohne_bau:
                text = ("keine Bau-Hülle für ticket-%s gefunden, obwohl der Zweig %d Commit(s) "
                        "vor main hat — Läufe unter anderer Kennung?" % (nr, commits))
            else:
                text = ("Mitschrift aus und keine Bau-Hülle für ticket-%s gefunden, obwohl der "
                        "Zweig %d Commit(s) vor main hat — Bau-Läufe nicht mitgeschrieben"
                        % (nr, commits))
            print("[landen] Abschluss-Baustein: " + text, file=sys.stderr)
    stand["abschluss_baustein"] = _abschluss_stand(
        zaehlung, pruefvorgang_zaehler.WELLEN_WERTE_ANLASS_AUS,
        pruefvorgang_zaehler.WELLEN_WERTE_ANLASS_AUSFALL, nativ)


def _zustand_lesen(kommentare):
    """Jüngste Zustandszeile je Plan; Stand-Notizen sind ausdrücklich keine Quelle."""
    ergebnis = {}
    for k in kommentare:
        text = k.get("body", "")
        erste = _erste_zeile(text)
        if not erste.startswith(("LANDE-TELEMETRIE", "Zustand: BAUPLAN_")):
            continue
        for zeile in text.splitlines():
            m = re.fullmatch(r"Zustand: (BAUPLAN_[^/\\\s]+\.md) · (offen|gebaut|ersetzt durch .+)", zeile.strip())
            if m:
                ergebnis[m[1]] = m[2]
    return ergebnis


def _zustand_optionen(werte, plaene):
    """Explizite Zustände sind je eigenem Plan gebunden; ungültige Eingabe schreibt nie."""
    ergebnis = {}
    for wert in werte:
        pfad, trenner, zustand = wert.rpartition("=")
        pfad = pfad.replace("\\", "/")
        if not trenner or zustand not in ("gebaut", "offen") or pfad not in plaene:
            raise ValueError(f"--zustand erwartet <eigener Plan-Pfad>=gebaut|offen: {wert}")
        ergebnis[pfad] = zustand
    return ergebnis


def _zustand_landen(ordner, nr, stand):
    """Automatisch nur vorwärts; ein Netz-Ausfall ist laut und hält die Landung nie an."""
    if stand["fremd"]:
        return []
    if not stand["plaene"]:
        return []
    daten, grund = _wieder_ticket_lesen(str(nr), False)
    if daten is None:
        print(f"Zustand nicht gesetzt: Ticket nicht lesbar ({grund}); von Hand nachtragen.")
        return []
    vorher = _zustand_lesen(daten["comments"])
    zeilen = []
    for pfad in stand["plaene"]:
        name = Path(pfad).name
        if pfad in stand["zustand_optionen"]:
            zustand = stand["zustand_optionen"][pfad]
        else:
            if vorher.get(name, "").startswith(("gebaut", "ersetzt durch ")):
                continue
            # Nach Rebase/Umzug den tatsächlich landenden Inhalt auswerten.
            import papier_check
            ziel = stand["papiere"].get(pfad, pfad)  # Mapping ist bewusst partiell: nur Umzüge.
            datei = Path(ordner) / ziel
            try:
                text = datei.read_text(encoding="utf-8")
            except (OSError, UnicodeError) as exc:
                print(f"Zustand nicht gesetzt: {pfad} nicht lesbar ({exc}); von Hand nachtragen.")
                continue
            plan = {"zeichen": papier_check.etappen_zeichen(text),
                    "offen": papier_check.offene_etappen(text)}
            if "⭕" in plan["zeichen"]:
                print(f"Zustand nicht automatisch gesetzt: {pfad} hat eine Etappe auf ⭕; "
                      f"von Hand: --zustand {pfad}=gebaut|offen")
                continue
            zustand = "gebaut" if not plan["offen"] and "✅" in plan["zeichen"] else "offen"
        if vorher.get(name) != zustand:
            zeilen.append(f"Zustand: {name} · {zustand}")
    return zeilen


def _landen_zeile(nr, res, stand, fremd_link=None, landestand=None):
    """W1a-E1/E2: die Zeile am Issue — Testergebnis (gruen/rot, Testanzahl, Dauer), PR
    (normaler Weg; im Fremd-Weg traegt die Zeile den Link selbst ueber `fremd_link`) und der
    Stand beider Werte-Schreibungen (Abschluss-Baustein, `landen_tests_gruen`).
    Fehlende Schlüssel im `stand` sind hier Teil der Sprache (kein Testlauf /
    nichts geschrieben), DRUCKEN laut, ersetzen nichts."""
    test = stand.get("tests_zeile") if "tests_zeile" in stand else None
    if test is None:
        test = ("kein Bau-System-Testlauf (Fremd-Reihe)" if stand["fremd"]
                else "kein Pflicht-Testlauf (leere Testauswahl)")
    gesendet = "landen_tests_gruen_gesendet" in stand and stand["landen_tests_gruen_gesendet"]
    if gesendet:
        tests_stand = "geschrieben"
    elif stand.get("landen_tests_grund"):
        tests_stand = "nicht geschrieben (%s)" % stand["landen_tests_grund"]
    else:
        tests_stand = "nicht geschrieben"
    zeile = ("LANDE-TELEMETRIE Ticket #%s: %s. Werte: Abschluss-Baustein %s, "
             "landen_tests_gruen %s."
             % (nr, test, stand["abschluss_baustein"], tests_stand))
    pr = " PR #%s." % res.pr if res.pr else " Kein neuer PR (Commit war schon gelandet)."
    if stand["fremd"]:
        zeile += (" PR/Landung: %s." % fremd_link if fremd_link else "")
    else:
        zeile += pr
    if landestand is not None:
        zeile += "\nSeite %s\n%s" % (stand["rolle"], landestand)
    return zeile


def _eigene_papiere(ordner, nr, plaene=None):
    """A1: Zuordnung eigener aktiver Papiere; fremde Ticket-Zustaende einzeln, ohne Listen-Cut.
    E-3: F6s Listen-Abruf hat ein Limit und eine feste Repo-Wurzel. Hier stattdessen
    issue view je benoetigter Nummer im Landeordner; Fehler sind nie 'geschlossen'.
    E7.11l: liefert (Zuordnung, Bleibt-Zeilen) - ein Papier mit offenen Etappen in der
    Hans-Uebersicht zieht nicht um und steht dafuer in den Bleibt-Zeilen."""
    import gate_vorflug
    import papier_check
    import papier_pfade
    import papier_umzug as pu
    import welle_merge as wm
    root = Path(ordner)
    kandidaten = []
    for rel in sorted(pu._tracked(root)):
        if not papier_pfade.ist_aktive_papier_doc(rel):
            continue
        nummern = gate_vorflug.ticket_nummern((root / rel).read_text(encoding="utf-8"))
        # WG-4: Plan A1/KA-1: eigenes #N MUSS vorkommen; Altbestand bleibt A6.
        if int(nr) in nummern:
            kandidaten.append((rel, nummern))
            if plaene is not None and papier_pfade.doc_typ(rel) == "bauplan":
                text = (root / rel).read_text(encoding="utf-8")
                plaene[rel] = {"text": text, "offen": papier_check.offene_etappen(text),
                               "zeichen": papier_check.etappen_zeichen(text)}
    zustaende = {}
    for n in sorted({n for _, ns in kandidaten for n in ns if n != int(nr)}):
        # WG-1: Plan WG-1: keine Frist und kein Zaehllimit; Prozessende ist die Grenze.
        args = ["issue", "view", str(n), "--json", "state"]
        p = subprocess.run(wm._gh_befehl() + args,
                           cwd=str(root), capture_output=True, text=True, encoding="utf-8",
                           errors="replace", stdin=subprocess.DEVNULL, env=wm.gh_umgebung(args),
                           **verborgen_kwargs())
        if p.returncode != 0:
            raise ValueError("Ticket #%s nicht abfragbar: %s" % (n, (p.stderr + p.stdout).strip()))
        antwort = json.loads(p.stdout)
        if not isinstance(antwort, dict) or antwort.get("state") not in ("OPEN", "CLOSED"):
            raise ValueError("Ticket #%s: Zustand nicht lesbar" % n)
        zustaende[n] = antwort["state"]
    # WG-5: Plan A1/A2: fester Archiv-Ordner und Dateiname; Kollision prueft papier_umzug.
    # E5e-0 #1399: Landen-Ziel ist das eine Vorhaben-Archiv ARCHIV_VORHABEN_REL (Hans-Wort, Posten 1)
    # https://github.com/Hans-Henschel/kalter-stern/issues/1399#issuecomment-7016976875
    mapping, bleibt = {}, []
    for rel, ns in kandidaten:
        if not all(n == int(nr) or zustaende[n] == "CLOSED" for n in ns):
            continue
        offen = papier_check.offene_etappen((root / rel).read_text(encoding="utf-8"))
        if offen:
            bleibt.append(f"Plan bleibt aktiv (offene Etappen: {', '.join(offen)}): {rel}")
        else:
            mapping[rel] = ARCHIV_VORHABEN_REL + "/" + Path(rel).name
    return mapping, bleibt


def _dauerwissen_pruefen(ordner, uebergabe, mapping):
    """A3: bedingter Abschnitt, nicht achter unbedingter Pflichtabschnitt."""
    if not mapping:
        return None
    # WG-3: Plan A3/Konzept §3: nur Form + Existenz, kein Urteil ueber den Inhalt.
    text = re.sub(r"<!--.*?-->", "", uebergabe if uebergabe is not None else "", flags=re.DOTALL)
    m = re.search(r"^##[ \t]+Dauerwissen[ \t]*\r?\n(.*?)(?=^##[ \t]+|\Z)",
                  text, flags=re.MULTILINE | re.DOTALL)
    wert = m.group(1).strip() if m else ""
    if not wert:
        return "Dauerwissen fehlt: %s" % ", ".join(mapping)
    if wert == "keins":
        return None
    pfad = wert.strip("`")
    if (not re.fullmatch(r"(?:[\w.-]+/)*REFERENZ_[^/\s]+\.md", pfad)
            or ".." in pfad.split("/")):
        return "Dauerwissen: erwartet Pfad eines REFERENZ_*.md oder keins: %s" % wert
    if not (Path(ordner) / pfad).is_file():
        return "genanntes Referenz-Papier fehlt: %s" % pfad
    return None


def _papiere_aufruf(ordner, mapping, trocken=False):
    """Vorhandener CLI-Baustein, dieselbe Zuordnungs-Liste fuer Vorschau und Bau."""
    import pfadliste
    zeilen = [q + "\t" + z for q, z in mapping.items()]
    cmd = [sys.executable, str(SKRIPTE / "papier_umzug.py"), "archivieren",
           "--root", str(ordner), "--mit-archiv-verweisen"]
    if trocken:
        # A4: 'schreibt nichts' gilt auch fuer kurzlebige Listen ausserhalb des Repos.
        # Dieselbe Liste per stdin; der Kindprozess schreibt auch keine .pyc-Dateien.
        rc, text = _papier_lauf(cmd + ["--liste", "-", "--trocken"], ordner,
                                eingabe="\n".join(zeilen) + "\n")
    else:
        with pfadliste.temp_liste(zeilen) as liste:
            rc, text = _papier_lauf(cmd + ["--liste", liste], ordner)
    if text:
        print(text)
    if rc != 0:
        return "ABBRUCH: Papiere-Umzug (Exit %s) - nicht gelandet.\n%s" % (rc, text)
    return None


def _papiere_form(ordner, nr, stand, nur_pruefen):
    """A1/A3/A4 vor FORM_ENDE, auch der Probelauf meldet alle Fundstellen."""
    stand["papiere"] = {}
    stand["plaene"] = {}
    if stand["fremd"] or stand["lage_rc"] != 0:
        return
    try:
        mapping, bleibt = _eigene_papiere(ordner, nr, stand["plaene"])
        if not stand["abschluss"]:
            return
        stand["papiere"] = mapping
        mangel = _dauerwissen_pruefen(ordner, stand["uebergabe"], mapping)
        if nur_pruefen:
            for zeile in bleibt:
                print(zeile)
            print("Papiere-Umzugs-Liste:")
            for q, z in mapping.items():
                print("  %s -> %s" % (q, z))
            print("Dauerwissen: %s" % (mangel if mangel else "erfuellt" if mapping else "keine Pflicht"))
            if mapping:
                vorschau = _papiere_aufruf(ordner, mapping, trocken=True)
                if vorschau:
                    yield vorschau
        if mangel:
            yield "ABBRUCH: %s - nicht gelandet." % mangel
    except (OSError, ValueError) as exc:
        yield "ABBRUCH: Eigene Papiere nicht bestimmbar: %s - nicht gelandet." % exc


def _papiere_landen(ordner, nr, stand):
    """A2 nach Rebase/Testlauf, vor PR; nur Umzugsgut des frisch geprueften Stands."""
    import papier_umzug as pu
    if stand["fremd"] or not stand["abschluss"]:
        return None
    try:
        # Rebase kann die Papier-Lage aendern; unmittelbar vor dem Zug erneut lesen.
        mapping, bleibt = _eigene_papiere(ordner, nr)
        stand["papiere"] = mapping
        for zeile in bleibt:
            print(zeile)
        mangel = _dauerwissen_pruefen(ordner, stand["uebergabe"], mapping)
        if mangel:
            return "ABBRUCH: %s - nicht gelandet." % mangel
        if not mapping:
            return None
        mangel = _papiere_aufruf(ordner, mapping)
        if mangel:
            return mangel
        rc, text = _papier_lauf([sys.executable, str(SKRIPTE / "papier_umzug.py"),
                                 "tote-links", "--root", str(ordner), "--mit-archiv"], ordner)
        print(text)
        if rc != 0:
            return "ABBRUCH: Verweis-Pruefung nach Papiere-Umzug fehlgeschlagen - nicht gelandet."
        # WG-2: versionierte Markdown-Dateien einschliesslich Archiv; fremde alte
        # tote Links blockieren nicht, wohl aber jeder alte oder nicht aufloesende Umzugs-Verweis.
        befunde = []
        for rel in pu.zaehl_dateien(ordner, mit_archiv=True):
            text = (Path(ordner) / rel).read_text(encoding="utf-8")
            for zeile, roh in pu._link_ziele(rel, text):
                pfad = pu._ziel_pfad(roh)
                if pfad is None:
                    continue
                ziel = pu.posixpath.normpath(pu.posixpath.join(pu.posixpath.dirname(rel), pfad))
                if ziel in mapping or (ziel in mapping.values() and not (Path(ordner) / ziel).is_file()):
                    befunde.append("%s:%s -> %s" % (rel, zeile, roh))
        if befunde:
            return "ABBRUCH: Verweis auf umgezogenes Papier nicht aufgeloest - nicht gelandet:\n" + "\n".join(befunde)
        # WG-5: Plan A2: fester Commit-Text; Baustein hat nur eigene Aenderungen gestaget.
        git("commit", "-m", "Ticket #%s: Papiere-Umzug (landen)" % nr, cwd=str(ordner))
    except (OSError, ValueError, pu.Abbruch) as exc:
        return "ABBRUCH: Papiere-Umzug nicht pruefbar: %s - nicht gelandet." % exc
    return None


def _ersatz_landen(ordner, nr, stand, nur_pruefen=False):
    """Nur die eine Ersatz-Zeile am alten Papier; Zustands-Kommentare erst nach Merge.

    Systemgrenzen (Datei/Git): laut ohne neuen Halt. Der übrige Plan wird bytegleich
    erhalten, auch bei CRLF. Nur eigene Hinweis-Dateien werden gestaget.
    """
    import docwacht_bauplan_waechter as dw
    import gate_vorflug
    import papier_check
    from projekt_einrichten import BAUSYSTEM_REPO

    from utils import atomic_write_text, validate_code_write

    if stand["fremd"]:
        return []
    root = Path(ordner).resolve()
    auftraege, geaendert = [], []
    mapping = stand["papiere"]
    for quelle in stand["plaene"]:
        neu = mapping.get(quelle, quelle)
        aktuell = quelle if nur_pruefen else neu
        try:
            text = (root / aktuell).read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            print(f"Ersatz-Hinweis nicht gesetzt: {aktuell} nicht lesbar ({exc}); "
                  "von Hand nachtragen: Ersetzt:-Feld prüfen und Landen wiederholen")
            continue
        kopf = next((z for z in text.splitlines() if z.startswith("**Stand:**")), "")
        felder = [roh.split(":", 1)[1] for label, roh in papier_check._kopfzeile_zellen(kopf)
                  if label.lower() == "ersetzt"]
        if not felder:
            try:
                with git_lesen.mit_index_kopie(root) as env:
                    diff = git("diff", "--name-only", "--diff-filter=A", "origin/main", "--", quelle, neu,
                               cwd=str(root), check=False, env=env)
            except git_lesen.IndexKopieFehler as exc:
                print(f"Ersatz: neue Pläne nicht bestimmbar ({exc})")
                continue
            if diff.returncode != 0:
                print(f"Ersatz: neue Pläne nicht bestimmbar ({diff.stderr.strip()})")
            elif diff.stdout.strip():
                print(f"Ersatz: kein `Ersetzt:` im Kopf von {quelle}; ersetzt dieser Plan einen älteren, "
                      "Feld nachtragen oder Hinweis von Hand setzen")
            continue
        for roh in ",".join(felder).split(","):
            alt_rel = roh.strip().strip("*` ")
            alt_rel = mapping.get(alt_rel, alt_rel)
            alt = (root / alt_rel).resolve()
            handgriff = f"Ersetzt:-Feld in {quelle} berichtigen und landen erneut ausführen"
            try:
                rel = alt.relative_to(root).as_posix()
                if (not rel.startswith((wurzeln.REL_VORHABEN + "/", ARCHIV_VORHABEN_REL + "/"))
                        or not alt.name.startswith("BAUPLAN_") or alt.suffix != ".md"
                        or alt == (root / neu).resolve() or not alt.is_file()):
                    raise ValueError(f"kein vorhandener fremder Bauplan: {alt_rel}")
                original = alt.read_bytes().decode("utf-8")
                link = os.path.relpath(root / neu, alt.parent).replace("\\", "/")
                hinweis = (f"> ⚠ **Ersetzt durch:** [{Path(neu).name}]({link}) (Ticket #{nr}) "
                           "— dieses Papier ist eine Momentaufnahme und wird nicht mehr nachgezogen.")
                gleicher_link = re.compile(r"^> ⚠ \*\*Ersetzt durch:\*\* \[[^\]\n]+\]\("
                                            + re.escape(link) + r"\)", re.MULTILINE)
                if not gleicher_link.search(original):
                    for befund in dw.pruefe_plan(original, str(alt)):
                        print(f"Ersatz: Altbefund {rel}: {befund['regel']} {befund['detail']}")
                    zeilen = original.splitlines(keepends=True)
                    ende = 0
                    while ende < len(zeilen) and zeilen[ende].startswith(">"):
                        ende += 1
                    newline = "\r\n" if "\r\n" in original else "\n"
                    if ende and not zeilen[ende-1].endswith("\n"):
                        raise ValueError("Navigationsblock ohne abschließenden Zeilenumbruch")
                    zeilen.insert(ende, hinweis + newline)
                    print(f"Ersatz-Hinweis {'würde gesetzt' if nur_pruefen else 'gesetzt'}: {rel}")
                    if not nur_pruefen:
                        atomic_write_text(str(alt), "".join(zeilen), caller_hint="ersatz-landen")
                        validierung = validate_code_write(str(alt))
                        print(validierung)
                        if not validierung["ok"]:
                            raise ValueError(f"Hinweis-Datei nicht valide: {validierung}")
                        geaendert.append(rel)
                blob = f"https://github.com/{BAUSYSTEM_REPO}/blob/main/{neu}"
                for ticket in gate_vorflug.ticket_nummern(original):
                    auftraege.append((ticket, alt.name, blob))
            except (OSError, UnicodeError, ValueError) as exc:
                print(f"Ersatz-Hinweis nicht gesetzt: {exc}; von Hand nachtragen: {handgriff}")
    if geaendert:
        # Standard-Git-Naht dieses Landen-Skripts, keine fremden Dateien ins Commit.
        p = git("add", "--", *geaendert, cwd=str(root), check=False)
        if p.returncode == 0:
            p = git("commit", "--only", "-m", f"Ticket #{nr}: Ersatz-Hinweis (landen)",
                    "--", *geaendert, cwd=str(root), check=False)
        if p.returncode != 0:
            print(f"Ersatz-Hinweis nicht committed: {p.stderr.strip()}; von Hand nachtragen: "
                  f"git add -- {' '.join(geaendert)} und Commit prüfen")
            return []
    return auftraege


def _ersatz_kommentare(auftraege):
    """Nach LANDED/NACHZUG_OFFEN; auch dasselbe Ticket, gleicher Blob-Link nur einmal."""
    gelesen = {}
    for nr, datei, blob in auftraege:
        if nr not in gelesen:
            daten, grund = _wieder_ticket_lesen(str(nr), False)
            if daten is None:
                print(f"Ersatz-Kommentar nicht gesetzt: #{nr} nicht lesbar ({grund}); "
                      f"von Hand: Zustand: {datei} · ersetzt durch {blob}")
                gelesen[nr] = None
            else:
                gelesen[nr] = _zustand_lesen(daten["comments"])
        zustaende = gelesen[nr]
        wert = f"ersetzt durch {blob}"
        if (zustaende is not None and zustaende.get(datei) != wert
                and _issue_kommentar(nr, f"Zustand: {datei} · {wert}", kopf="", name="ersatz")):
            zustaende[datei] = wert


def _landen_park_hinweis(ordner):
    """R17 nur fuer geaenderte Bauplaene; kein Mangel und kein Landungs-Halt."""
    try:
        # Drei-Punkt-Bereich = Diff ab der Abzweig-Basis gegen origin/main (merge-base)
        diff = git("-c", "core.quotePath=false", "diff", "--name-status",
                   "--find-renames=100%", "--diff-filter=ACMR",
                   "origin/main...HEAD", cwd=str(ordner), check=False)
        if diff.returncode != 0:
            raise ValueError("Abzweig-Basis oder Diff gegen origin/main nicht lesbar: %s"
                             % diff.stderr.strip())
        pfade = []
        for zeile in diff.stdout.splitlines():
            status, rel = zeile.split("\t", 1)
            if status.startswith("R"):
                continue
            if rel.endswith(".md") and _bauplan_papier(rel):
                pfade.append(rel)
        if not pfade:
            return []
        from docwacht_bauplan_waechter import park_datum_hinweise
        return park_datum_hinweise(pfade, root=str(ordner))
    except Exception as exc:  # noqa: BLE001 -- E8: Git-/Dateisystemgrenze, Hinweis haelt nie
        try:
            grund = " ".join(str(exc).split())
        except Exception:  # noqa: BLE001 -- auch Fehlertexte sind Teil der Systemgrenze
            grund = type(exc).__name__
        return [f"Park-Datum nicht geprüft: {grund} (ungemessen)"]


def _landen_sortierregeln(ordner):
    """Ein Leseweg fuer Werkzeug-Pruefung und unverbindlichen Umzug-Hinweis."""
    from ks_bau_sortierung import REGEL_DATEI, _validiere
    regeln = json.loads((ordner / REGEL_DATEI).read_text(encoding="utf-8"))
    _validiere(regeln)
    return regeln


def _landen_umzug_hinweis(ordner):
    """U6c: Doppelbestand im laufenden Werkzeug-Repo, niemals ein Formmangel."""
    try:
        from ks_bau_sortierung import art_von
        regeln = _landen_sortierregeln(ordner)
        diff = git("diff", "--name-only", "-z", "--no-renames", "--diff-filter=ACMRT",
                   "origin/main...HEAD", cwd=str(ordner), check=False)
        if diff.returncode != 0:
            raise ValueError("Diff gegen origin/main nicht lesbar: %s" % diff.stderr.strip())
        baum = git("ls-tree", "-r", "--name-only", "-z", "origin/main", "--",
                   cwd=str(SKRIPTE.parent), check=False)
        if baum.returncode != 0:
            raise ValueError("ks-bau origin/main nicht lesbar: %s" % baum.stderr.strip())
        vorhanden = set(baum.stdout.split("\0"))
        pfade = sorted({p for p in diff.stdout.split("\0")
                        if p and p in vorhanden and art_von(p, regeln) == "umzug_offen"})
        if not pfade:
            return []
        antrag = Path(ordner).as_posix()
        return [
            "Die Datei gibt es auch in `ks-bau`; bei `text_ort: werkzeug` wirkt nur die Fassung dort.",
            "Die Änderung auch dort landen; eigene Werte als Lücke `@@{NAME}`.",
            "Prüfung nach `git add`, im `ks-bau`-Ordner: `python scripts/worker_werte.py gleichlauf "
            '--werkstatt "%s" --werte "%s/config/worker_werte_werkstatt.json" --stand HEAD`; '
            "Doku: `docs/tech/scripts/11ze_worker_werte.md`." % (antrag, antrag),
            *["- " + " ".join(p.splitlines()) for p in pfade],
        ]
    except (Exception, SystemExit) as exc:  # Git-/Dateisystemgrenze: dieser Hinweis haelt nie
        try:
            grund = " ".join(str(exc).split())
        except Exception:  # Auch ein defekter Fehlertext darf keinen Mangel erzeugen.
            grund = type(exc).__name__
        return ["Umzug-Hinweis nicht geprüft: %s" % grund]


def _werkzeug_in_kalter_stern(ordner, grund, nur_pruefen=False):
    """P-B'7b: (Formmangel, PR-Abschnitt, Bildschirm-Hinweis), nur im Werkstatt-Weg.

    Unlesbare Sortierliste/Diffs werden laut; Abruf-Fehler erhalten den lokalen Befund.
    nur_pruefen liest ausschliesslich lokal, auch fuer den Abschnitt nach dem Rebase.
    """
    from ks_bau_sortierung import REGEL_DATEI, seite

    try:
        regeln = _landen_sortierregeln(ordner)
        def produkt_dateien():
            diff = git("diff", "--name-only", "-z", "--no-renames", "--diff-filter=d",
                       "origin/main...HEAD", cwd=str(ordner))
            inhalt = git("diff", "--name-only", "-z", "--no-renames", "--diff-filter=d",
                         "origin/main..HEAD", cwd=str(ordner))
            verschieden = set(inhalt.stdout.split("\0"))
            # Ohne Sortiereintrag ist ein Neuzugang Produkt; wer in kalter-stern bleibt, braucht seinen Eintrag.
            return [p for p in diff.stdout.split("\0")
                    if p and p != REGEL_DATEI and p in verschieden and seite(p, regeln) == "produkt"]

        produkt = produkt_dateien()
        basis_hinweis = " (gegen lokales origin/main)" if nur_pruefen else ""
        if produkt and not nur_pruefen:
            try:
                git("fetch", "origin", cwd=str(ordner))
            except (OSError, ValueError, SystemExit) as exc:
                basis_hinweis = " (gegen lokales origin/main, Abruf gescheitert: %s)" % exc
            else:
                produkt = produkt_dateien()
        if not produkt:
            return "", "", ("--werkzeug-in-kalter-stern: keine Produkt-Dateien; Option ohne Wirkung."
                            if grund is not None else "")
        if grund is None:
            return ("ABBRUCH: %d Dateien%s: Werkzeug gehört nach `ks-bau`.\n%s\n"
                    "Auswege: Dateien aus dem Antrag nehmen und in `ks-bau` landen oder "
                    '--werkzeug-in-kalter-stern "<Grund>" verwenden. Bleibt eine Datei in kalter-stern, braucht sie '
                    "einen Eintrag mit Grund und art in %s.\n"
                    "Unerwartet? Zuerst den Zweig mit `git rebase origin/main` auf den heutigen Stand setzen."
                    % (len(produkt), basis_hinweis, "\n".join(produkt), REGEL_DATEI), "", "")
        liste = "\n".join("- " + " ".join(p.splitlines()) for p in produkt)
        hinweis = "WERKZEUG-IN-KALTER-STERN: %d Dateien · Grund: %s%s" % (
            len(produkt), " ".join(grund.split()), basis_hinweis)
    except (OSError, ValueError, SystemExit) as exc:
        hinweis = "Werkzeug-Prüfung nicht möglich: %s" % exc
        if grund is None:
            return "", "", hinweis
        liste = "Dateiliste nicht ermittelbar: %s" % " ".join(str(exc).split())
    # Eine Zeile je Grund/Datei; HTML-Kommentare duerfen nichts verdecken.
    abschnitt = "## Werkzeug in kalter-stern\nGrund: %s\n\n%s" % (" ".join(grund.split()), liste)
    return "", abschnitt.replace("<", "&lt;"), hinweis


def _karten_freigabe(ordner, zweig):
    """Jede geaenderte Ziel-Karte braucht beim Landen ihre belegte Freigabe-Zeile; liest nur (Git, Kommentar)."""
    try:
        from hooks import einordnung_waechter
        maengel = einordnung_waechter.karten_maengel(
            lambda *a: git(*a, cwd=str(ordner), check=False, errors="surrogateescape"), zweig)
    except (Exception, SystemExit) as exc:  # nicht pruefbar = Mangel, nie Durchlass
        maengel = ["Ziel-Karten nicht prüfbar: %s: %s" % (type(exc).__name__, exc)]
    if maengel:
        yield ("ABBRUCH: Ziel-Karte ohne belegte Freigabe - nicht gelandet.\n%s" % "\n".join(maengel)
               ).encode("cp1252", "backslashreplace").decode("cp1252")


def _pruefreihe(args, ordner, zweig, nr, steuer, stand, nur_pruefen=False):
    """Eine Reihe: Formblock bis FORM_ENDE sammeln, dann Rebase und Vergleich.
    Probelauf: dieselben Formpruefungen und Vergleich, ohne Fetch/Rebase/Schreiben.
    Nach FORM_ENDE haelt die Landung am ersten Mangel. `stand` traegt die PR-Daten und das Ergebnis der
    Ticket-Lage (`cmd_landen`). `steuer` = Ort der Uebergabe; `stand["fremd"]` = Fremd-Reihe im Werkstueck
    <ordner>: nur Beispiele, gitleaks und nach dem Rebase der Testbefehl des Projekts."""
    import welle_merge as wm
    fremd = stand["fremd"]
    if stand["lage_rc"] != 0:
        yield ""    # Meldung steht schon auf stderr (`_ticket_lage`); der Mangel zaehlt trotzdem
    uebergabe, meldung = _uebergabe_lesen(steuer, not nur_pruefen)
    stand["uebergabe"] = uebergabe
    if meldung:
        yield meldung

    def beispiele():
        beispiel_ordner = steuer if stand.get("rolle") == "papier" else ordner
        rc, meldung = _beispiele_pruefen(beispiel_ordner, args.beispiele_hans_go, nr, schreiben=False,
                                         tafel_gilt=getattr(args, "tafel_gilt", False))
        if rc != 0:
            yield ("ABBRUCH: Beispiel-Vergleich nicht bestanden - nicht gelandet.\n%s\n"
                   "Beheben, dann `%s` erneut.\n"
                   "Bei einem ersetzten Block: Hans' neue Abnahme (--beispiele-hans-go) oder bei Tafel "
                   "`beispiele`=`aus`/`semi` eine Sitzungs-Abnahme mit Protokoll-Zeile eintragen."
                   % (meldung, _befehl(args, "landen", nr)))

    def fremd_formblock():
        print("ENTFAELLT (Fremd-Repo): %s" % ", ".join(ENTFAELLT_FREMD))
        yield from beispiele()
        b = git("merge-base", "origin/main", "HEAD", cwd=str(ordner), check=False)
        if b.returncode != 0 or not b.stdout.strip():
            yield from _gitleaks_luecke(stand, "Abzweig-Basis gegen origin/main nicht bestimmbar", True)
        else:
            yield from _gitleaks_pruefen(ordner, "%s..HEAD" % b.stdout.strip(), stand, pflicht=True)

    def formblock():
        if fremd:
            yield from fremd_formblock()
            return
        mangel, _, hinweis = _werkzeug_in_kalter_stern(
            ordner, getattr(args, "werkzeug_in_kalter_stern", None), nur_pruefen)
        if mangel:
            yield mangel.encode("cp1252", "backslashreplace").decode("cp1252")
        if hinweis:
            print(hinweis.encode("cp1252", "backslashreplace").decode("cp1252"))
        # GL-5 Landung 3 E10b (Hans 2026-11-24, Entscheidung 5 "ja"): das Papier-Vorab (Befund-Schutz, Abbau-Waechter,
        # Docwacht, `papier_check`) startet `landen` nicht mehr; Docwacht, `papier_check` und Befund-Schutz-`check` laufen
        # als GitHub-Pruefung `ks-vortest`, Befund-Tests und Abbau-Waechter in `ks-papier` der Warteschlange. Auch die
        # Integritaet (`integrity_check.py --check`) startet `landen` nicht mehr (E10b-Rest, E11-Folge): sie laeuft als
        # Hook `vortest-integritaet` auf beiden Wegen im Vortest, belegt lokal in Lauf 45490026372 (Runner ks-vortest-2,
        # Weg lokal, "Integritaet ... Passed", 0,83 s) und hosted in Lauf 45504543941 (windows-latest, Passed).
        yield from beispiele()
        # GL-5 Landung 3 E10a: Schrumpf, Grossdatei, gitleaks, Testlisten-Waechter, Schwer-Pruefung (frueher
        # `_formpruefungen`) laufen als GitHub-Pruefung `ks-vortest` am PR; der Testlisten-Vergleich laeuft in
        # `ks-tests` der Warteschlange (`ks-tests-pc.yml:567-640`), nicht in `ks-vortest`; hier startet `landen`
        # davon nichts mehr (Hans 2026-11-24 "landen prueft lokal nichts mehr vorab").
        yield from _papiere_form(ordner, nr, stand, nur_pruefen)
        yield from _karten_freigabe(ordner, zweig)
        for zeile in [*_landen_park_hinweis(ordner), *_landen_umzug_hinweis(ordner)]:
            # Pfade/Fehlertexte koennen Zeichen ausserhalb der Windows-Konsole tragen.
            print(zeile.encode("cp1252", "backslashreplace").decode("cp1252"))

    yield from formblock()
    # E5 (#2224): offene Marken (Router-Urteil / Fuellstand) sind ein gesammelter Mangel (Exit 2).
    plan_namen, basis_sha, plan_fehler = [], "", ""
    if not fremd:
        try:
            b = git("merge-base", "origin/main", "HEAD", cwd=str(ordner), check=False)
            if b.returncode == 0 and b.stdout.strip():
                basis_sha = b.stdout.strip()
                plan_namen = _beispiele_manifest(ordner, basis_sha)
            else:
                plan_fehler = "Abzweig-Basis gegen origin/main nicht bestimmbar"
        except (ValueError, OSError) as exc:
            plan_fehler = str(exc)
    # Die Pruef-Kommentare haengen am Bau-System-Ticket: sie gelten auch im Fremd-Weg (#3187).
    for marken_mangel in _offene_marken_maengel(steuer, ordner, plan_namen, stand.get("kommentare"), nr):
        print(marken_mangel, file=sys.stderr)    # auch im Probelauf auf stderr; der leere Eintrag zaehlt als Mangel
        yield ""
    # #5625 W12-C1: neuer Bauplan oder neues muss-Bauteil braucht einen Kontra-Kommentar.
    if not fremd:
        befehl = "python scripts/ticket_sitzung.py " + _befehl(args, "pruefung", nr)
        if stand.get("rolle") == "papier":    # Papier-Ablage nennen: `pruefung` sucht sonst im Code-Ordner
            befehl = 'python scripts/ticket_sitzung.py pruefung %s --worktrees-dir "%s"' % (
                nr, Path(ordner).parent.as_posix())
        if plan_fehler:
            sperre, sperr_hinweise = ["ABBRUCH: Station kontra nicht pruefbar: %s" % plan_fehler], []
        else:
            sperre, sperr_hinweise = _station_maengel(
                "kontra", ordner, basis_sha, plan_namen, stand.get("kommentare"), nr, befehl)
        for zeile in sperr_hinweise:
            print(zeile.encode("cp1252", "backslashreplace").decode("cp1252"))
        for zeile in sperre:
            print(zeile.encode("cp1252", "backslashreplace").decode("cp1252"), file=sys.stderr)
            yield ""
    # #3236 E9.4: auch --nur-pruefen liest alle Seiten. Nie Modellaufrufe.
    try:
        audit_kommentare = _audit_kommentare_lesen(nr)
    except pruef_zeilen.PruefZeilenFehler as exc:
        yield "Audit-Vertragsfehler: %s" % exc
    else:
        hinweise: list[str] = []
        stand["audit_funde"] = []
        maengel = _audit_funde_maengel(ordner, nr, uebergabe, audit_kommentare,
                                      hinweise=hinweise, funde=stand["audit_funde"])
        yield from maengel
        for zeile in hinweise:
            # Pfade/Fehlertexte koennen Zeichen ausserhalb der Windows-Konsole tragen.
            print(zeile.encode("cp1252", "backslashreplace").decode("cp1252"))
    yield FORM_ENDE

    # W1b-E1: die zwei Uebergabe-Abschnitte nach erfolgreicher Formpruefung lesen; hier
    # erreicht der Lauf nur ohne Formmangel (der Aufrufer bricht bei FORM_ENDE sonst ab).
    # Werte nur im echten Landen schreiben, der Probelauf zeigt nur die fehlenden Zeilen.
    stand["folge"] = _landen_vermerke(nr, stand.get("uebergabe"), schreiben=not nur_pruefen,
                                      ordner=ordner,
                                      bewertet=stand.setdefault("bewertete_huellen", set()))

    zaehler = 0
    if nur_pruefen:
        konflikt = bool(_konfig(ordner, zweig, "ks-konflikt"))
    else:
        git("fetch", "origin", cwd=str(ordner))
        zaehler = int(_konfig(ordner, zweig, "ks-rebase") or "0")
        rebasen = git("merge-base", "--is-ancestor", "origin/main", "HEAD", cwd=str(ordner),
                      check=False).returncode != 0
        # Ein Zweig ohne eigene Commits, dessen Kopf als gemergter PR belegt ist (zweites `landen`),
        # hat nichts zu rebasen; der Kopf bleibt stehen, der Beleg gilt auch beim naechsten Lauf.
        # Ist der PR-Stand nicht lesbar, wird nicht rebast: das verschoebe den noch belegbaren Kopf.
        if rebasen and git("merge-base", "--is-ancestor", "HEAD", "origin/main", cwd=str(ordner),
                           check=False).returncode == 0:
            grund, unlesbar = _landestand_mangel(wm, ordner, zweig)
            if unlesbar:
                yield ("ABBRUCH: Zweig %s hat 0 eigene Commits vor origin/main und %s - kein Rebase, der "
                       "Kopf bleibt stehen. `%s` erneut, sobald gh antwortet."
                       % (zweig, grund, _befehl(args, "landen", nr)))
                return
            rebasen = grund is not None
        if rebasen:
            zaehler += 1
            _konfig(ordner, zweig, "ks-rebase", str(zaehler))
            rb = git("rebase", "origin/main", cwd=str(ordner), check=False)
            if rb.returncode != 0:
                offen = [] if _rebase_laeuft(ordner) else _uncommittet(ordner)
                if offen:
                    yield ("ABBRUCH: Rebase auf origin/main wegen unsauberem Arbeitsbaum abgebrochen.\n%s\n"
                           "%s\nUncommittete Aenderungen erst committen (neue Dateien: committen oder in "
                           ".gitignore eintragen), dann `%s` erneut."
                           % ((rb.stdout + rb.stderr).strip(), "\n".join(offen),
                              _befehl(args, "landen", nr)))
                    return
                _konfig(ordner, zweig, "ks-konflikt", "1")
                _halt_labels(wm, ordner, zweig, "konflikt", zaehler)
                yield ("ABBRUCH: Rebase auf origin/main hat Konflikte (Rebase Nr. %d dieses Zweigs).\n%s\n"
                       "Konflikt loesen (`git add`, `git rebase --continue`), Tests laufen lassen, dann "
                       "`%s` erneut. Der Rebase bleibt im Ordner %s offen."
                       % (zaehler, (rb.stdout + rb.stderr).strip()[-600:], _befehl(args, "landen", nr),
                           ordner))
                return
            if _konfig(ordner, zweig, "ks-konflikt"):
                yield from formblock()
            elif not fremd:
                # Der gemischte Stand kann eine neue Karten-Fassung sein: erneut pruefen.
                yield from _karten_freigabe(ordner, zweig)
        konflikt = bool(_konfig(ordner, zweig, "ks-konflikt"))
    stand["konflikt"] = konflikt
    stand["zaehler"] = zaehler

    if fremd:
        if nur_pruefen:
            art, mangel = _fremd_pruefart(ordner)
            if not mangel:
                if art == "gehostet":
                    _fremd_gehostet_melden(ordner)
                else:
                    mangel = _fremd_testbefehl(ordner)[1]
                    print("Probelauf ohne Testlauf: der Testbefehl des Projekts laeuft bei der Landung")
        else:
            mangel = _fremd_tests(ordner)
        if mangel:
            yield mangel
        if not nur_pruefen and stand.get("rolle") == "code" and args.beispiele_hans_go is not None:
            rc, meldung = _beispiele_pruefen(ordner, args.beispiele_hans_go, nr)
            if rc != 0:
                yield "ABBRUCH: Beispiel-Vergleich nicht bestanden - nicht gelandet.\n%s" % meldung
        if not nur_pruefen:
            _landen_sichtung(nr, ordner, schreiben=True)
        return

    print("Vortest läuft als GitHub-Prüfung ks-vortest am PR (GL-5c, Hans 2026-11-19)")
    if args.tests:
        print("--tests seit GL-5c ohne Wirkung: Vortest läuft am PR")
    if konflikt:
        print("Nach der Konfliktlösung läuft der Vortest am neuen Push")
    stand["tests_zeile"] = "Vortest: GitHub-Prüfung ks-vortest am PR (kein lokaler Testlauf)"
    stand["landen_tests_grund"] = "Vortest läuft am PR"
    print("landen_tests_gruen nicht geschrieben: Vortest läuft am PR")
    if not nur_pruefen and args.beispiele_hans_go is not None:
        rc, meldung = _beispiele_pruefen(ordner, args.beispiele_hans_go, nr)
        if rc != 0:
            yield ("ABBRUCH: Beispiel-Vergleich nicht bestanden - nicht gelandet.\n%s\n"
                   "Beheben, dann `%s` erneut." % (meldung, _befehl(args, "landen", nr)))
    if not nur_pruefen:
        _landen_sichtung(nr, ordner, schreiben=True)


def _landeordner_suchen(args, nr):
    """Ordner, der landet: `<basis>/<nr>` oder am neuen Ort (`_code_ordner`). Fehlt er, gilt unter POSIX der aktuelle
    Git-Wurzelordner, wenn sein
    Zweig `ticket/<nr>-...` ist; sonst bleibt `<basis>/<nr>` (der Aufrufer meldet "Ordner fehlt").
    Windows: ohne diesen Rueckfall."""
    ordner = _code_ordner(args, nr)
    if ordner.is_dir() or os.name == "nt":
        return ordner
    wurzel = git("rev-parse", "--show-toplevel", cwd=os.getcwd(), check=False).stdout.strip()
    if not wurzel:
        return ordner
    zweig = git("rev-parse", "--abbrev-ref", "HEAD", cwd=wurzel, check=False).stdout.strip()
    if re.fullmatch(re.escape(ZWEIG_PRAEFIX) + re.escape(nr) + r"-.+", zweig):
        return Path(wurzel).resolve()
    return ordner


def _uncommittet(ordner):
    """`git status`-Zeilen des Arbeitsbaums: getrackt geaendert oder neu und nicht ignoriert.
    `core.quotepath` haelt Dateinamen in der Meldung ASCII (Konsole cp1252).
    Das neue Sitzungspapier `UEBERGABE` zaehlt auch ohne `info/exclude`-Eintrag nicht: aeltere
    Ordner bekommen ihn erst in `_uebergabe_lesen`, der Probelauf schreibt ihn nie."""
    zeilen = git("-c", "core.quotepath=true", "status", "--porcelain", "--untracked-files=all",
                 cwd=str(ordner)).stdout.splitlines()
    return [zeile for zeile in zeilen if zeile != "?? " + UEBERGABE]


def _landestand_mangel(wm, ordner, zweig):
    """(Grund, unlesbar). Grund None = der Zweig hat eigene Commits vor origin/main oder sein Kopf
    ist als Kopf eines gemergten PR belegt. `unlesbar` = der PR-Stand liess sich nicht lesen, das
    belegt nichts (die gh-Antwort "no pull requests found" ist dagegen ein gelesener Stand)."""
    if int(git("rev-list", "--count", "origin/main..HEAD", cwd=str(ordner)).stdout.strip()):
        return None, False
    kopf = git("rev-parse", "HEAD", cwd=str(ordner)).stdout.strip()
    daten, grund = wm._gh_json(["pr", "view", zweig, "--json", "number,state,headRefOid"], str(ordner))
    if not isinstance(daten, dict):
        grund = " ".join((grund or "Antwort ist kein Objekt").split())
        grund = grund.encode("ascii", "backslashreplace").decode("ascii")
        if "no pull requests found" in grund:
            return "kein gemergter PR belegt, es gibt keinen PR (%s)" % grund, False
        return "kein gemergter PR belegt, PR-Stand nicht lesbar (%s)" % grund, True
    if daten.get("state") == "MERGED" and daten.get("headRefOid") == kopf:
        return None, False
    return ("kein gemergter PR mit Kopf %s (PR #%s: %s, Kopf %s)"
            % (kopf[:12], daten.get("number"), daten.get("state"), str(daten.get("headRefOid"))[:12])), False


def _landeordner_pruefen(args, ordner, nr):
    """Vorbedingungen des Ordners, der landet; gibt seinen Zweig zurueck, Mangel enden laut."""
    if not ordner.is_dir():
        sys.exit("Ordner fehlt: %s" % ordner)
    if _rebase_laeuft(ordner):
        sys.exit("ABBRUCH: Im Ordner %s laeuft noch ein Rebase. Konflikt loesen, `git add`, "
                 "`git rebase --continue`, Tests laufen lassen, dann `%s` erneut."
                 % (ordner, _befehl(args, "landen", nr)))
    zweig = git("rev-parse", "--abbrev-ref", "HEAD", cwd=str(ordner)).stdout.strip()
    if not zweig.startswith(ZWEIG_PRAEFIX):
        sys.exit("Ordner %s steht nicht auf einem ticket/-Zweig (%s) - nichts gelandet." % (ordner, zweig))
    offen = _uncommittet(ordner)
    if offen:
        sys.exit("ABBRUCH: uncommittete Aenderungen in %s - erst committen (neue Dateien: committen "
                 "oder in .gitignore eintragen):\n%s" % (ordner, "\n".join(offen)))
    return zweig


@dataclass(frozen=True)
class Landeziel:
    rolle: str
    ordner: Path
    steuer: Path
    projekt: object


def _landeziel(args, nr, ordner, stand, *, ks_bau=None):
    """L1: Papier vor Fremd-Marke vor Repo; optional bereits gelesene Repo-Identitaet.
    Der Aufrufer kann die Identitaetslesung wiederverwenden, nie KS_TICKET_WEG.
    """
    if ks_bau is None:
        ks_bau = _ist_ks_bau_ordner(ordner)
    projekt = stand["projekt"]
    if ks_bau and args.papier:
        return Landeziel("papier", papier_ordner_von(ordner), ordner, projekt)
    if (projekt is not None and not args.papier
            and not any(_ist_reserviert(projekt, n) for n in (WERKZEUG_PROJEKT, PAPIER_PROJEKT))):
        werk, steuer = _fremd_orte(args, nr, projekt, ordner)
        return Landeziel("werkstueck", werk, steuer, projekt)
    if ks_bau:
        return Landeziel("code", ordner, ordner, WERKZEUG_PROJEKT)
    return Landeziel("alt", ordner, ordner, projekt)


def _seitenstand(wm, ordner, *, holen=True):
    """L3: eigene Commits, gemergter Kopf oder leer; Probelauf liest lokal ohne fetch."""
    if holen:
        fetch = git("fetch", "origin", cwd=str(ordner), check=False)
        if fetch.returncode != 0:
            raise ValueError("git fetch origin in %s: Exit %s, %s - Seitenstand UNBEKANNT; "
                             "Abbruch statt Lesung veralteter origin/main"
                             % (ordner, fetch.returncode, (fetch.stderr + fetch.stdout).strip()))
    anzahl = int(git("rev-list", "--count", "origin/main..HEAD", cwd=str(ordner)).stdout.strip())
    if anzahl:
        return "OFFEN"
    kopf = git("rev-parse", "HEAD", cwd=str(ordner)).stdout.strip()
    zweig = git("rev-parse", "--abbrev-ref", "HEAD", cwd=str(ordner)).stdout.strip()
    daten, grund = wm._gh_json(["pr", "view", zweig, "--json", "number,state,headRefOid"], str(ordner))
    if daten == []:
        return "LEER"
    if not isinstance(daten, dict):
        if "no pull requests found" in str(grund):
            return "LEER"
        raise ValueError("PR-Stand in %s nicht lesbar: %s - kein Leer-Beleg" % (ordner, grund))
    if "state" not in daten or (daten["state"] == "MERGED" and "headRefOid" not in daten):
        raise ValueError("PR-Antwort unvollstaendig in %s: state oder headRefOid fehlt - "
                         "Seitenstand UNBEKANNT, kein Leer-Beleg" % ordner)
    if daten["state"] not in ("OPEN", "CLOSED", "MERGED"):
        raise ValueError("PR-Antwort ungueltig in %s: state=%r - "
                         "Seitenstand UNBEKANNT, kein Leer-Beleg" % (ordner, daten["state"]))
    if daten["state"] == "MERGED":
        if not isinstance(daten["headRefOid"], str) or not daten["headRefOid"].strip():
            raise ValueError("PR-Antwort ungueltig in %s: headRefOid=%r - "
                             "Seitenstand UNBEKANNT, kein Leer-Beleg"
                             % (ordner, daten["headRefOid"]))
        if daten["headRefOid"] == kopf:
            return "GELANDET"
    # L3: 0 eigene Commits und lesbar, aber kein passender Merge-Beleg.
    return "LEER"


def _landestand_zeile(seiten, seite=None, pr=None):
    """Ein Text fuer stdout und Telemetrie; PR nur fuer die gerade gelandete Seite."""
    werte = dict(seiten)
    if seite is not None and pr is not None and werte[seite] == "GELANDET":
        werte[seite] += " (PR #%s)" % pr
    return "Landestand: code=%s papier=%s" % (werte["code"], werte["papier"])


def _fremd_orte(args, nr, projekt, ordner):
    """(Werkstueck, Steuer-Ordner) der Fremd-Landung. Mitgegebenes --worktrees-dir gewinnt (Graph-Pfad):
    <ordner> ist dann schon das Werkstueck, der Steuer-Ordner der Ordner dieses Skripts."""
    if _ist_reserviert(projekt, WERKZEUG_PROJEKT):
        return ordner, ordner
    if args.worktrees_dir:
        return ordner, SKRIPTE.parent
    if _ist_reserviert(projekt, PAPIER_PROJEKT):            # Landen legt nichts an: ohne Schalter
        return papier_bestand(nr), ordner
    return _werkstueck_pfad(projekt, nr), ordner


def _aktivierung_abnehmen(nr):
    """Nach der Landung eines Tickets, das nur auf die Aktivierung wartet (#1077), beide Marken abnehmen:
    der Grund ist mit dem Merge erledigt. Ein gh-Fehler ist eine WARNUNG auf stderr und
    aendert den Exit-Code nicht - der Antrag ist gemergt, das Ticket bleibt offen."""
    try:
        _gh("issue", "edit", str(nr), "--remove-label", LABEL_HALT,
            "--remove-label", "grund:aktivierung")
    except (SystemExit, OSError) as exc:
        ursache = exc.code if isinstance(exc, SystemExit) else str(exc)
        print("WARNUNG: Marken %s und grund:aktivierung an Ticket #%s nicht abgenommen: %s - "
              "die Marken von Hand abnehmen." % (LABEL_HALT, nr, ursache), file=sys.stderr)
        return
    print("Marken %s und grund:aktivierung an Ticket #%s abgenommen." % (LABEL_HALT, nr))


# Legacy seit E7.10e, nicht mehr aufgerufen.
def _abschluss_option(nr, res, stand, ticket_repo, projekt_repo, stellung="an"):
    """E2 (#1841): nach der Landung die Option "Ticket schliessen und archivieren" nennen (Halt 8:
    nur auf Hans' Wort). Der Befehl ist an das Bau-System-Repo gebunden (`--repo`), damit er im
    Fremd-Weg nicht ein gleich nummeriertes Issue des Fremd-Repos trifft. Ist das Repo nicht
    lesbar, steht die Option ohne Befehl da und eine WARNUNG auf stderr sagt warum."""
    if stellung == "aus":
        print("Gelandet. Ticket #%s schließt mit dem PR (Closes, Schalter abschluss = aus); Rückholweg: "
              "Ticket wieder öffnen. Option für Hans: Ticket mit dem Befehl unten archivieren, falls es noch offen ist (nur auf sein Wort, Halt 8)." % nr)
    else:
        print("Gelandet. Ticket #%s bleibt offen. Option für Hans: Ticket schließen und archivieren "
              "(nur auf sein Wort, Halt 8)." % nr)
    try:
        bau_repo = ticket_repo or _bau_repo()
    except SystemExit as exc:
        print("WARNUNG: Schliessen-Befehl ohne Repo nicht genannt: %s" % exc, file=sys.stderr)
        return
    pr_repo = projekt_repo if stand["fremd"] else bau_repo
    link = ("https://github.com/%s/pull/%s" % (pr_repo, res.pr)) if res.pr else "<PR-Link>"
    print("  gh issue close %s --repo %s --comment %s" % (nr, bau_repo, link))


def _pruefweg_label_abnehmen(wm, repo, nummer):
    """Nach einer gescheiterten Landung geht das Pruefweg-Label wieder ab; scheitert das, laut melden."""
    fehler = wm.labels_setzen(repo, nummer, (), (wm.PRUEFWEG_LABEL,))
    if fehler:
        print(("WARNUNG Label %s an PR #%s nicht abgenommen, bitte von Hand abnehmen: %s"
               % (wm.PRUEFWEG_LABEL, nummer, fehler)).encode("cp1252", "backslashreplace").decode("cp1252"),
              file=sys.stderr, flush=True)


def _pr_landen_mit_vortest(wm, repo, hauptordner, zweig, commit, *, pruefweg_grund=None, antrag=None,
                           behalten=False, **kw):
    """GL-5: Vortest-Vorpruefung und Ausreihen im Landen-Weg; `welle_merge.pr_landen` bleibt
    unveraendert (W-ABBAU-3, Beispiel 2). Die Vorpruefung braucht den PR (er entsteht erst in
    `pr_landen`), darum haengt sie als Vorstufe am Einreihen: `wm._pr_einreihen` wird nur fuer
    diesen Aufruf umhuellt. Roter/nicht lesbarer Vortest -> BLOCKED wie bisher, ohne Einreihen
    und ohne Ausreihen. Ist nach dem Einreihen der Merge-Ausgang BLOCKED (Einreihen gescheitert
    oder Warteschlange verlassen), reiht der Aufrufer aus; ein Fehlschlag steht auf stderr.
    SYS-FIXDIENST-01 W2 E1/E2: der Wrapper nimmt den wartenden gh-Aufrufer der
    Beobachtung an und reicht ihn ans echte `_pr_einreihen` durch (Neu-Einreihen
    am Limit wartet). E2 (Reparatur nach Audit R2): ebenso wird `wm._warteschlange_abwarten`
    nur fuer diesen Aufruf umhuellt — `unbekannt` wird hier gemerkt und `pr_landen`
    als `tot` durchgereicht (alter Pfad); nach `pr_landen` wird der unbekannte
    Stand als eigene `PrLandung` mit `stand_unbekannt=True` zurueckgegeben, ohne
    Ausreihen und ohne falsche „eingereiht“-Meldung (nur eine Hinweiszeile auf stderr).
    Endet der Lauf mit vermerktem `pruefweg_grund` blockiert, geht das Pruefweg-Label wieder ab (`antrag`: Nummer
    eines schon vorhandenen PR); bei unbekanntem Stand bleibt es. `behalten`: der Antrag wartete schon vor diesem Lauf
    gueltig; scheitert der Lauf vor seinem eigenen Einreihen, bleibt das Label nur, wenn der Zweig auf GitHub
    nachweislich auf `commit` steht (und `pruefweg_freigeben()` es nicht schon abgenommen hat)."""
    vorpruefung = {}
    unbekannt = {}
    einreihen = wm._pr_einreihen
    beobachtung = wm._warteschlange_abwarten

    def abnehmen_vor_einreihen(nummer):
        if not behalten or not wm.zweig_steht_auf(repo, zweig, commit):
            _pruefweg_label_abnehmen(wm, repo, nummer)

    def einreihen_nach_vortest(repo_, nummer, kopf, gh=None):
        grund = wm._vortest_vorpruefung(repo_, nummer, kopf)
        # Nach bestandener Vorpruefung, unmittelbar vor dem Einreihen neu urteilen, auch ohne Schalter: `main` kann
        # sich waehrend des Wartens geaendert haben. Scheitert es, wird nicht eingereiht.
        if not grund:
            grund = wm.pruefweg_freigeben(repo_, nummer, kopf, pruefweg_grund, gh=gh, zweig=zweig,
                                          behalten=behalten)
        if grund:
            vorpruefung["grund"], vorpruefung["nummer"] = grund, nummer
            return grund
        return einreihen(repo_, nummer, kopf, gh)

    def beobachtung_merken(*a, **k):
        # SYS-FIXDIENST-01 W2 E2: `unbekannt` wird hier gemerkt; `pr_landen`
        # (unveraendert, W-ABBAU-3) kennt nur merged/raus/tot und bekommt den
        # Grund als `tot` — sein alter BLOCKED-Pfad bleibt, das Ergebnis
        # ersetzt der Aufrufer unten durch die `stand_unbekannt`-Landung.
        ende, grund = beobachtung(*a, **k)
        if ende == "unbekannt":
            unbekannt["grund"] = grund
            return "tot", grund
        return ende, grund

    # SYS-FIXDIENST-01 E1 (#4768): Kern-Schalter-Pruefung am Eingang der Landung, VOR
    # `pr_landen` (das unveraendert bleibt, W-ABBAU-3): kein `_current_branch`, kein `status`,
    # kein Fetch, kein Push bei gesetztem/unbestimmbarem Schalter.
    schalter = wm._haupt_kern_schalter(hauptordner)
    if schalter:
        if pruefweg_grund is not None and antrag:
            abnehmen_vor_einreihen(antrag)
        return wm.PrLandung("BLOCKED", schalter)
    wm._pr_einreihen = einreihen_nach_vortest
    wm._warteschlange_abwarten = beobachtung_merken
    try:
        res = wm.pr_landen(repo, hauptordner, zweig, commit, **kw)
    finally:
        wm._pr_einreihen = einreihen
        wm._warteschlange_abwarten = beobachtung
    if vorpruefung:
        if pruefweg_grund is not None:
            abnehmen_vor_einreihen(vorpruefung["nummer"])
        return wm.PrLandung("BLOCKED", "%s — PR #%s bleibt offen, main unberuehrt"
                            % (vorpruefung["grund"], vorpruefung["nummer"]), vorpruefung["nummer"],
                            kopf=commit)
    if unbekannt:
        # SYS-FIXDIENST-01 W2 E2: Stand unbekannt — der PR bleibt in der
        # Schlange, kein `@mergifyio dequeue`, keine falsche Meldung.
        print(f"PR #{res.pr} bleibt in der Schlange, Stand unbekannt; erneut "
              f"landen oder `gh pr view {res.pr}` pruefen", file=sys.stderr, flush=True)
        return wm.PrLandung("BLOCKED",
                            f"{unbekannt['grund']} — PR #{res.pr}: Stand unbekannt, "
                            f"in der Schlange belassen; erneut `landen` oder "
                            f"`gh pr view {res.pr}`",
                            res.pr, merge_gestartet=True, kopf=commit,
                            stand_unbekannt=True)
    if res.status == "BLOCKED" and res.merge_gestartet:
        wm._vortest_ausreihen(repo, res.pr)
    if res.status == "BLOCKED" and pruefweg_grund is not None and (res.pr or antrag):
        if res.merge_gestartet:
            _pruefweg_label_abnehmen(wm, repo, res.pr or antrag)
        else:
            abnehmen_vor_einreihen(res.pr or antrag)
    return res


def _praxis_nach_landung(ordner, nr, art):
    """Ausgabe erben: Lebenszeichen bleiben sichtbar; E10 hat die Stille-Grenze."""
    print(f"[landen] Praxis-Lauf art={art}", flush=True)
    try:
        rc = subprocess.run([sys.executable, "-X", "utf8", "-u",
            str(Path(ordner) / "scripts" / "praxis_lauf.py"), str(nr), "--art", art],
            cwd=str(ordner), stdin=subprocess.DEVNULL, **verborgen_kwargs()).returncode
    except OSError as exc:
        print(f"[landen] Praxis-Lauf Start-Abbruch: {exc}", flush=True)
        rc = 2
    if rc == 0:
        print("[landen] Praxis-Lauf GRUEN", flush=True)
    elif rc == 1:
        # praxis_lauf.py gibt Exit 1 auch ohne Akte (kein sicherer Laufordner,
        # gruener Lauf mit gescheitertem Versand) -- keine Akte behaupten.
        print("[landen] Praxis-Lauf ROT (Exit 1) — Ticket bleibt offen; `ende` meldet die rote Marke "
              "nur noch und haelt deshalb nicht an. Lauf nachholen; ob Marke und Befund-Akte geschrieben wurden, steht in der "
              "Ausgabe von praxis_lauf.py oben; sonst Handgriff: im Ticket-Ordner "
              f"`python scripts/praxis_lauf.py {nr} --art {art}`", flush=True)
    elif rc == 3:
        # #4204: praxis_lauf endete mit seinem Auftraggeber; ein Befund-Kanal kann
        # schon gestartet sein, darum keine Aussage "keine Akte".
        print("[landen] Praxis-Lauf ABGEBROCHEN (Auftraggeber beendet) — keine Marke; "
              "ob Arbeitskopie geraeumt und ob eine Befund-Akte entstand, steht in der Ausgabe oben; "
              f"Handgriff: im Ticket-Ordner `python scripts/praxis_lauf.py {nr} --art {art}`",
              flush=True)
    else:
        print(f"[landen] Praxis-Lauf ABBRUCH (Exit {rc}) — keine Marke, keine Akte geschrieben; "
              f"Handgriff: im Ticket-Ordner `python scripts/praxis_lauf.py {nr} --art {art}`", flush=True)


def _ist_ks_bau_ordner(ordner):
    """E10: Repo-Identitaet statt Ordnername; fehlende Orte bleiben beim bisherigen Fehlerweg."""
    klon = grundkopie_von(WERKZEUG_PROJEKT)
    if not Path(ordner).is_dir() or not klon.is_dir():
        return False
    verzeichnisse = []
    for pfad in (ordner, klon):
        p = git("rev-parse", "--path-format=absolute", "--git-common-dir", cwd=str(pfad), check=False)
        if p.returncode != 0:
            return False
        verzeichnisse.append(_norm_ort(p.stdout.strip()))
    return verzeichnisse[0] == verzeichnisse[1]


def _pruefweg_pruefen(wm, args, ordner, nr, commit, *, nur_pruefen=False):
    """(Mangel oder leer, am Ticket vermerkter Grund oder None). Mit Schalter und Treffer geht der Grund als
    Kommentar ans Ticket, nicht in den oeffentlichen Antrag; der Probelauf kuendigt das nur an."""
    grund = getattr(args, "pruefweg", None)
    try:
        dateien = wm.pruefweg_dateien(str(ordner), commit)
    except wm.PruefwegUnlesbar as exc:
        return ("ABBRUCH: Aenderungen an den Pruefungen nicht feststellbar - nicht gelandet: %s" % exc
                ).encode("cp1252", "backslashreplace").decode("cp1252"), None
    if not dateien:
        if grund is not None:
            print("Hinweis: --pruefweg ohne Aenderung an den Pruefungen - kein Label.")
        return "", None
    liste = "\n".join("- %s" % d for d in dateien)
    if grund is None:
        return ("ABBRUCH: Aenderungen an den Pruefungen brauchen das Label %s:\n%s\n"
                "Mit Schalter und eigenem Grund landen: `%s --pruefweg \"%s\"`"
                % (wm.PRUEFWEG_LABEL, liste, _befehl(args, "landen", nr), wm.PRUEFWEG_PLATZHALTER)
                ).encode("cp1252", "backslashreplace").decode("cp1252"), None
    if nur_pruefen:
        print("würde Grund an #%s schreiben und `%s` setzen" % (nr, wm.PRUEFWEG_LABEL))
        return "", None
    # Fester Anfang: steht in `schliessen_gegenprobe.MASCHINEN_ANFAENGE`.
    text = "KS-PRUEFWEG Änderung an den Prüfungen, Grund: %s\nDateien:\n%s" % (grund.strip(), liste)
    if not _issue_kommentar(nr, text, kopf="", name="landen"):
        return "ABBRUCH: Grund nicht am Ticket #%s vermerkt - nicht gelandet." % nr, None
    return "", grund


def cmd_landen(args):
    """Oeffentliche Naht: jeder Zwei-Seiten-Lauf endet mit seinem Landestand (L4)."""
    if getattr(args, "messdaten_liste", None) is not None:
        return _messdaten_liste(args)
    lauf = {}
    try:
        return _cmd_landen(args, lauf)
    except (SystemExit, ValueError, OSError) as exc:
        if not lauf:
            raise
        print("ABBRUCH: %s" % exc, file=sys.stderr)
        if "UNBEKANNT" in lauf["seiten"].values():
            print("Landestand nicht vollstaendig bestimmbar; nicht gelesene Seiten bleiben UNBEKANNT.",
                  file=sys.stderr)
        return 2
    finally:
        if "seiten" in lauf:
            seiten, seite = lauf["seiten"], lauf["seite"]
            zeile = _landestand_zeile(seiten, seite, lauf.get("pr"))
            unbestimmt = "UNBESTIMMT" in seiten.values()
            andere = "papier" if seite == "code" else "code"
            if seiten[andere] == "OFFEN":
                print("HINWEIS: zweite Seite offen", file=sys.stderr)
            if unbestimmt:
                print("WRITE-STOPP: Merge-Ausgang UNBESTIMMT; Antrag zuerst lesend pruefen, "
                      "nicht erneut landen.", file=sys.stderr)
            elif "OFFEN" in seiten.values():
                offen = "code" if seiten["code"] == "OFFEN" else "papier"
                print("  landen %s%s" % (args.nr, " --papier" if offen == "papier" else ""))
            print(zeile)


def _cmd_landen(args, lauf):
    """Öffentliche CLI-/In-Prozess-Naht. `args.zustand` ist eine optionale
    Eingabe; ohne sie gibt es keine ausdrückliche Zustandswahl (kein erratener
    Zustand und kein Ersatz für ein fehlendes Feld im erzeugten `stand`)."""
    nr = nr_pruefen(args.nr)
    werkzeug_grund = getattr(args, "werkzeug_in_kalter_stern", None)
    if werkzeug_grund is not None and not werkzeug_grund.strip():
        print("ABBRUCH: --werkzeug-in-kalter-stern braucht einen Grund, nicht leer.", file=sys.stderr)
        return 2
    ohne_projekt = getattr(args, "ohne_projekt", False)
    if ohne_projekt and not args.nur_pruefen:
        print("ABBRUCH: --ohne-projekt ist nur mit --nur-pruefen erlaubt.", file=sys.stderr)
        return 2
    if args.beispiele_hans_go is not None and not args.beispiele_hans_go.strip():
        print("ABBRUCH: --beispiele-hans-go braucht Hans' Wortlaut (Datum + Fundort/Wortlaut), nicht leer.",
              file=sys.stderr)
        return 2
    if args.nur_pruefen and args.beispiele_hans_go is not None:
        print("ABBRUCH: --nur-pruefen und --beispiele-hans-go schliessen sich aus - der Probelauf "
              "prueft nur und nimmt keine neue Abnahme an.", file=sys.stderr)
        return 2
    if args.nur_pruefen and args.tests:
        print("ABBRUCH: --nur-pruefen und --tests schliessen sich aus - Probelauf ohne Testlauf.",
              file=sys.stderr)
        return 2
    neues_papier = wurzeln.neues_dach(PAPIER_PROJEKT)
    if args.papier and (basis(args).parent == _ablage()
                        or (neues_papier is not None and _norm_ort(basis(args)) == _norm_ort(neues_papier))):
        print("ABBRUCH: --papier gilt dem Steuer-Ordner, --worktrees-dir zeigt ins Werkstueck.", file=sys.stderr)
        return 2
    ordner = _landeordner_suchen(args, nr)
    if ohne_projekt and not any(
            os.path.normcase(eltern.name) == os.path.normcase(wurzeln.PRAXIS_LAUF_ORDNER)
            and os.path.normcase(eltern.parent.name) == os.path.normcase(wurzeln.RUNTIME_ORDNER)
            for eltern in ordner.resolve().parents):
        print("ABBRUCH: --ohne-projekt ist nur im Probe-Klon unter %s/%s/ erlaubt."
              % (wurzeln.RUNTIME_ORDNER, wurzeln.PRAXIS_LAUF_ORDNER), file=sys.stderr)
        return 2
    ks_bau = _ist_ks_bau_ordner(ordner)
    # Alt-Weg behaelt seine Vorbedingungen/Reihenfolge. Zwei Seiten werden erst
    # lesend eingeordnet, damit auch ein frueher Abbruch beide Seiten ausweist.
    zweig = None if ks_bau else _landeordner_pruefen(args, ordner, nr)

    sys.path.insert(0, str(SKRIPTE))
    import welle_merge as wm                 # EINE Landungs-Funktion (E2.1), keine Ersatzlogik

    pruefweg_grund = getattr(args, "pruefweg", None)
    if pruefweg_grund is not None:
        fehler = wm.pruefweg_grund_fehler(pruefweg_grund)
        if fehler:
            print("ABBRUCH: %s" % fehler, file=sys.stderr)
            return 2

    # Eigene Startwerte des Lande-Laufs (kein Rückfall für fehlende Produzenten).
    stand = {"projekt": None, "papiere": {}, "plaene": {}}
    stand["abschluss"], stand["lage_rc"] = _ticket_lage(wm, ordner, nr, stand)
    if ohne_projekt and stand["projekt"] is not None:
        print("Probe: Projekt-Marke projekt:%s nicht beachtet" % stand["projekt"])
        stand["projekt"] = None
    # Vor der Papier-Aufloesung initialisieren: auch ein fehlender Ordner muss
    # einen ehrlichen Landestand liefern. Fremd-Werkstuecke/Alt bleiben unberuehrt.
    projekt = stand["projekt"]
    if ks_bau and (args.papier or projekt is None or any(
            _ist_reserviert(projekt, n) for n in (WERKZEUG_PROJEKT, PAPIER_PROJEKT))):
        lauf.update(seite="papier" if args.papier else "code",
                    seiten={"code": "UNBEKANNT", "papier": "UNBEKANNT"})
    ziel = _landeziel(args, nr, ordner, stand, ks_bau=ks_bau)
    stand["rolle"] = ziel.rolle
    projekt = ziel.projekt
    stand["projekt"] = projekt
    stand["fremd"] = ziel.rolle in ("code", "werkstueck")
    if stand["fremd"] and werkzeug_grund is not None:
        print("ABBRUCH: --werkzeug-in-kalter-stern gilt nicht im Fremd-Weg.", file=sys.stderr)
        return 2
    if ziel.rolle in ("code", "papier"):
        seiten = lauf["seiten"]
        # Probelauf: Lage nur lokal lesen. B'4.2 holt beim Beispielvergleich
        # weiterhin ausschliesslich im Papier-Ordner, nie im Code-Ordner.
        papier = ziel.ordner if ziel.rolle == "papier" else papier_ordner_von(ordner)
        for seite, ort in (("code", ordner), ("papier", papier)):
            if args.nur_pruefen:
                print("HINWEIS: Seite %s: lokal, ungeholt (origin/main in %s)."
                      % (seite, ort), file=sys.stderr)
            try:
                seiten[seite] = _seitenstand(wm, ort, holen=not args.nur_pruefen)
            except (ValueError, OSError, SystemExit) as exc:
                if not args.nur_pruefen:
                    raise
                print("HINWEIS: Seite %s UNBEKANNT: %s; Probelauf setzt Formpruefung fort."
                      % (seite, exc), file=sys.stderr)
        if stand["lage_rc"] != 0:
            return 2
        if args.papier and args.beispiele_hans_go is not None:
            print("ABBRUCH: --beispiele-hans-go gilt nicht im Papier-Lauf.", file=sys.stderr)
            return 2
        offen = _uncommittet(ordner)
        if offen:
            print("ABBRUCH: uncommittete Aenderungen in %s:\n%s\nErst committen, dann `landen %s`."
                  % (ordner, "\n".join(offen), nr), file=sys.stderr)
            return 2
        if not args.nur_pruefen and ziel.rolle == "papier" and seiten["code"] == "OFFEN":
            print("ABBRUCH: Code noch nicht gelandet - zuerst `landen %s`." % nr, file=sys.stderr)
            return 2
        # Auch eine leere Seite darf keine ungesicherten Dateien verschweigen.
        zweig = _landeordner_pruefen(args, ziel.ordner, nr)
        if not args.nur_pruefen and seiten[ziel.rolle] == "LEER":
            if all(s == "LEER" for s in seiten.values()):
                print("ABBRUCH: nichts zu landen - Zweig %s hat 0 eigene Commits vor origin/main "
                      "und kein gemergter PR belegt. Arbeit committen, dann `landen %s` erneut."
                      % (zweig, nr), file=sys.stderr)
                return 2
            print("Seite %s: nichts zu landen (LEER)" % ziel.rolle)
            return 0
        if not args.nur_pruefen and seiten[ziel.rolle] == "GELANDET":
            print("Seite %s: bereits gelandet, kein neuer Antrag." % ziel.rolle)
            return 0
    # SYS-FREMD-REPARATUR-01 W1 E2 (Abschnitt A c): die Sperre gilt loudly im
    # FREMD-Weg (`stand["fremd"]`) statt an der Marke. Im Papier-Weg fuehrt
    # `landen` die normale Bau-System-Reihe und schreibt dort den Vermerk am
    # Issue (`_pruefreihe`); die Fremd-Reihe endet vor dieser Stelle und
    # koennte den Vermerk nicht schreiben — dort bleibt die Sperre.
    if stand["fremd"] and ziel.rolle != "code" and args.beispiele_hans_go is not None:
        print("ABBRUCH: --beispiele-hans-go gilt nicht im Fremd-Weg (Marke %s%s) - nichts gelandet."
              % (MARKE_PROJEKT, projekt), file=sys.stderr)
        return 2
    if stand["fremd"] and args.tests:
        print("ABBRUCH: --tests gilt nicht im Fremd-Weg, der Testbefehl steht in %s - nichts gelandet."
              % PROJEKT_DATEI, file=sys.stderr)
        return 2
    if args.papier and ziel.rolle != "papier":
        stand["abschluss"] = False          # Alter Fremd-Papier-Weg bleibt unveraendert
    ordner, steuer = ziel.ordner, ziel.steuer
    ticket_repo, projekt_repo = "", ""
    if stand["fremd"]:
        try:
            if not ordner.is_dir():
                sys.exit("ABBRUCH: Werkstueck fehlt: %s - zuerst `%s`." % (ordner, _befehl(args, "werkstueck", nr)))
            zweig = _landeordner_pruefen(args, ordner, nr)
            _projekt_repo_erreichbar(projekt)
            ticket_repo = _bau_repo()
            projekt_repo = _repo_von(ticket_repo, projekt)   # vor der Landung: danach kein Netzaufruf mehr
        except SystemExit as exc:
            print(exc, file=sys.stderr)
            return 2
    kurz = zweig.split("-", 1)[1] if "-" in zweig else zweig
    # Option vor dem Formblock prüfen: auch keine Übergabe-Datei für ungültige
    # Eingaben anlegen. Nur lesen, dieselbe Auswahl wie der Papiere-Schritt.
    optionen = getattr(args, "zustand", [])
    if optionen:
        try:
            eigene = {}
            if not stand["fremd"]:
                _eigene_papiere(ordner, nr, eigene)
            _zustand_optionen(optionen, eigene)
        except (OSError, ValueError) as exc:
            print(f"ABBRUCH: {exc} - nichts geschrieben.", file=sys.stderr)
            return 2
    reihe = _pruefreihe(args, ordner, zweig, nr, steuer, stand, nur_pruefen=args.nur_pruefen)
    maengel = []
    for text in reihe:
        if text is FORM_ENDE:
            break
        maengel.append(text)
    try:
        stand["zustand_optionen"] = _zustand_optionen(optionen, stand["plaene"])
    except ValueError as exc:
        print(f"ABBRUCH: {exc} - nichts geschrieben.", file=sys.stderr)
        return 2
    def antragstext(uebergabe):
        if not stand["fremd"] and werkzeug_grund is not None:
            # Lokal: im Probelauf und nach Rebase/Papier-Commits dieselbe Textpruefung.
            _, abschnitt, hinweis = _werkzeug_in_kalter_stern(ordner, werkzeug_grund, nur_pruefen=True)
            if hinweis.startswith("Werkzeug-Prüfung nicht möglich:"):
                print(hinweis.encode("cp1252", "backslashreplace").decode("cp1252"))
            if abschnitt:
                uebergabe += "\n\n" + abschnitt
        return _pr_text(ordner, nr, uebergabe, ticket_repo)

    if args.nur_pruefen:
        maengel.extend(reihe)
        if stand.get("uebergabe") is not None:
            try:
                pr_text = antragstext(stand["uebergabe"])
                _pr_text_begrenzen(pr_text, nr, stand, nur_pruefen=True)
            except ValueError as exc:
                maengel.append(str(exc).encode("cp1252", errors="backslashreplace").decode("cp1252"))
        if ziel.rolle != "code":
            _ersatz_landen(ordner, nr, stand, nur_pruefen=True)
        mangel = _pruefweg_pruefen(wm, args, ordner, nr, "HEAD", nur_pruefen=True)[0]
        if mangel:
            maengel.append(mangel)
        for text in maengel:
            if text:
                print(text)
        if maengel:
            print("Mangel gefunden: %d - nichts geaendert, keine Landung." % len(maengel),
                  file=sys.stderr)
            return 2
        hinweis = ", nicht geprueft: %s" % ", ".join(stand["nicht_geprueft"]) if stand.get("nicht_geprueft") else ""
        print("keine Maengel%s; keine Landungszusage, der Rebase fehlt" % hinweis)
        return 0
    if maengel:
        for text in maengel:
            if text:
                print(text, file=sys.stderr)
        return 2
    erster = next(reihe, None)
    if erster is not None:
        if erster:
            print(erster, file=sys.stderr)
        return 2
    konflikt = stand["konflikt"]
    zaehler = stand["zaehler"]
    abschluss = stand["abschluss"]
    uebergabe = stand["uebergabe"]
    if konflikt:
        _konfig(ordner, zweig, "ks-konflikt", "")

    ersatz = []
    if ziel.rolle != "code":
        mangel = _papiere_landen(ordner, nr, stand)
        if mangel:
            print(mangel, file=sys.stderr)
            return 2
        ersatz = _ersatz_landen(ordner, nr, stand)
    # Erst hier: Sichtung und Papiere-Umzug koennen selbst den Commit erzeugen, der landet.
    mangel = _landestand_mangel(wm, ordner, zweig)[0]
    if mangel:
        print("ABBRUCH: nichts zu landen - Zweig %s hat 0 eigene Commits vor origin/main und %s. "
              "Arbeit committen, dann `%s` erneut." % (zweig, mangel, _befehl(args, "landen", nr)),
              file=sys.stderr)
        return 2

    # #3236: after rebase/paper commits, before any push or PR mutation.
    if stand["fremd"] and ziel.rolle != "code":
        print("Rot-Tor: Fremd-Projekt, nicht im Umfang (nur pytest im KS-Repo)", file=sys.stderr)
    else:
        from rot_tor import rot_tor_pruefen
        rot_rc, rot_meldung = rot_tor_pruefen(ordner, "origin/main", "HEAD")
        print(("ABBRUCH: Rot-Tor: " if rot_rc else "Rot-Tor: ") + rot_meldung, file=sys.stderr)
        if rot_rc != 0:
            return rot_rc

    _abschluss_baustein(nr, stand, zweig)    # W1a-E1: Werte nach dem Testlauf, vor dem PR
    commit = git("rev-parse", "HEAD", cwd=str(ordner)).stdout.strip()
    labels = [LABEL_WEG, "rebase:%d" % zaehler]
    try:
        text = antragstext(uebergabe)
        text = _pr_text_begrenzen(text, nr, stand)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    # Vor dem Grund-Kommentar lesen: ohne lesbaren PR-Stand wird weder geschrieben noch gepusht.
    try:
        pr = _pr_lesen(wm, ordner, zweig)
    except PrUnlesbar as exc:
        print(("ABBRUCH: PR-Stand fuer %s nicht lesbar - nicht gelandet: %s" % (zweig, exc)
               ).encode("cp1252", "backslashreplace").decode("cp1252"), file=sys.stderr)
        return 2
    # Nach dem Rebase, vor dem Push: Aenderungen an den Pruefungen brauchen den Schalter.
    mangel, vermerkt = _pruefweg_pruefen(wm, args, ordner, nr, commit)
    if mangel:
        print(mangel, file=sys.stderr)
        return 2
    # Auch Label-Aenderungen an bestehenden PRs erst nach gesicherter Auslagerung.
    stale = [n for n in (pr["labels"] if pr else [])
             if n in (LABEL_HALT, wm.PRUEFWEG_LABEL) or n.lower().startswith("grund:")
             or (n.startswith("rebase:") and n not in labels)]
    # Das alte Pruefweg-Label muss weg sein, bevor gepusht wird: jeder Lauf urteilt neu. Ausnahme: der Antrag steht
    # schon auf `commit` und dieser Lauf hat den Grund vermerkt - dann bleibt es, ein wartender Antrag bleibt drin.
    behalten = wm.PRUEFWEG_LABEL in stale and vermerkt is not None and pr.get("kopf") == commit
    if behalten:
        stale.remove(wm.PRUEFWEG_LABEL)
    if wm.PRUEFWEG_LABEL in stale:
        stale.remove(wm.PRUEFWEG_LABEL)
        fehler = wm.labels_setzen(str(ordner), pr["number"], (), (wm.PRUEFWEG_LABEL,))
        if fehler:
            print("ABBRUCH: altes Label %s nicht abgenommen - nicht gelandet: %s" % (wm.PRUEFWEG_LABEL, fehler),
                  file=sys.stderr)
            return 2
    if pr and stale:
        fehler = wm.labels_setzen(str(ordner), pr["number"], (), stale)
        if fehler:
            print("WARNUNG Labels: %s" % fehler, file=sys.stderr)
    rc = _offene_prs_nachziehen(wm, ordner, zweig, text)
    if rc != 0:
        return rc
    if not stand["fremd"]:
        # Vor dem Merge lesen: danach waere origin/main...zweig bereits leer.
        diff = git("diff", "--name-only", "-z", f"origin/main...{zweig}", cwd=str(ordner))
        dateien = [p for p in diff.stdout.split("\0") if p]
        praxis_art = "papier" if dateien and all(p.endswith(".md") for p in dateien) else "code"
    res = _pr_landen_mit_vortest(wm, str(ordner), _hauptordner(ordner), zweig, commit, pruefweg_grund=vermerkt,
                                 antrag=pr["number"] if pr else None, behalten=behalten, titel="Ticket #%s: %s" % (nr, kurz), text=text, labels=labels)
    print("[landen] %s: %s" % (res.status, res.message))
    if "seiten" in lauf and res.status == "INDETERMINATE":
        lauf["seiten"][ziel.rolle] = "UNBESTIMMT"
        return 3  # PUBLISH_INDETERMINATE: keine weiteren Schreibwirkungen, auch keine Halt-Marken.
    if "seiten" in lauf and res.status in ("LANDED", "NACHZUG_OFFEN"):
        lauf["seiten"][ziel.rolle] = "GELANDET"
        lauf["pr"] = res.pr
    if stand["fremd"] and res.status in ("LANDED", "NACHZUG_OFFEN"):
        # W1a R5 (Audit 2): nach erfolgreicher Landung steht die Telemetrie-Zeile
        # in JEDEM Weg genau einmal als eigener Kommentar am Issue (`landen` schliesst
        # nie, es gibt keinen Schluss-Kommentar). Fehlschlag des Kommentars ist laut
        # (`_issue_kommentar`), die Landung laeuft weiter.
        link = ("https://github.com/%s/pull/%s" % (projekt_repo, res.pr) if res.pr
                else "https://github.com/%s/commit/%s" % (projekt_repo, commit))
        if "seiten" in lauf:
            text = _landen_zeile(nr, res, stand, fremd_link=link,
                                landestand=_landestand_zeile(lauf["seiten"], ziel.rolle, res.pr))
        else:
            text = _landen_zeile(nr, res, stand, fremd_link=link)
        # Vor dem Praxis-Lauf: orca_ticket._letzte_landung vergleicht die Zeitstempel.
        _issue_kommentar(nr, text, kopf="", name="landen")
    elif not stand["fremd"] and res.status in ("LANDED", "NACHZUG_OFFEN"):
        # W1a-E1/E2: Lande-Telemetrie-Zeile als eigener Kommentar (kein Praefix, kein
        # zweiter Kommentar im Fremd-Weg); ein Fehlschlag wird laut, bricht nicht ab.
        zustand = _zustand_landen(ordner, nr, stand)
        if "seiten" in lauf:
            text = _landen_zeile(nr, res, stand,
                                landestand=_landestand_zeile(lauf["seiten"], ziel.rolle, res.pr))
        else:
            text = _landen_zeile(nr, res, stand)
        if zustand:
            text += "\n" + "\n".join(zustand)
        _issue_kommentar(nr, text, kopf="", name="landen")
        _ersatz_kommentare(ersatz)
    if res.status in ("LANDED", "NACHZUG_OFFEN"):
        # W2-E2: erst nach echter Landung (nicht im Probelauf, nicht bei gescheiterter Landung)
        _folge_uebersehen_schreiben(nr, stand.get("folge"), ordner)
        # Zwei Seiten: die Code-Landung besitzt das Audit, Papier schreibt
        # nur bei leerer Code-Seite. GELANDET-Wiederholungen enden oben.
        if (ziel.rolle == "code" or (not stand["fremd"] and
                (ziel.rolle != "papier" or lauf["seiten"]["code"] == "LEER"))):
            _fund_einordnungen_schreiben(nr, stand.get("audit_funde", []), ordner)
        _merge_nachlese(ordner)              # W2-E1: fail-soft, nach der Landung
        _sitzungs_verbrauch(nr, ziel)         # W-MW-1a: beide Seiten nur ihren Zuwachs
    nach_rc = 0
    if stand["fremd"] and res.status in ("LANDED", "NACHZUG_OFFEN"):
        nach_rc = _nach_landen(ordner, _hauptordner(ordner), res)   # E1 #2069: Projekt-Nachlauf
    letzte_seite = "seiten" not in lauf or "OFFEN" not in lauf["seiten"].values()
    if (res.status in ("LANDED", "NACHZUG_OFFEN") and letzte_seite
            and abschluss and stand.get("aktivierung")):
        _aktivierung_abnehmen(nr)
    if res.status == "LANDED":
        if ziel.rolle == "code":
            # Die Code-Seite braucht immer die Code-Marke, auch bei nur Markdown (E7-26).
            _praxis_nach_landung(ordner, nr, "code")
        elif stand["fremd"] or ziel.rolle == "papier":
            # #3236/B'4: die Skripte und die Uebergabe liegen im Steuer-Ordner.
            _praxis_nach_landung(steuer, nr, "papier")
        else:
            _praxis_nach_landung(ordner, nr, praxis_art)
        if letzte_seite:
            _board_abgleich()
        if stand["fremd"]:
            _nach_landen_raeumen(ordner, steuer, nr, res, projekt=stand["projekt"])  # zuletzt
        return nach_rc
    if res.status == "NACHZUG_OFFEN":
        if letzte_seite:
            _board_abgleich()
        print("HINWEIS: Landung steht, aber der Nachzug des Hauptordners ist offen (Exit %d) - "
              "nachziehen, bevor weitergearbeitet wird." % EXIT_NACHZUG_OFFEN, file=sys.stderr)
        return EXIT_NACHZUG_OFFEN
    _halt_labels(wm, ordner, zweig, _grund_aus_meldung(res.message), zaehler)
    return 2 if res.status == "BLOCKED" else 3


# --- lage: nur lesender Blick auf den Ticket-Baum (SYS-ORCHESTRATOR-01 U1) --------

# Obergrenze der Ticket-Liste ohne Nummer: 1000. Quelle: gemessen 2026-10-31, 36 offene Tickets (27 Wurzeln);
# 1000 liegt weit ueber dem Bestand. Folge: liefert gh genau so viele, kann die Liste abgeschnitten sein -
# laute Warnung auf stderr, der Lauf geht weiter.
LAGE_TICKET_LIMIT = 1000
# Obergrenze der Ticket-Liste im Sammel-Abruf von `lage <nr> --angebote` (alle Zustaende): 3000. Quelle:
# gemessen 2026-11-13, 478 Issues gesamt (5,1 s); 3000 hat reichlich Luft. Folge: liefert gh genau so viele,
# kann der Baum unvollstaendig sein - dann ABBRUCH (Exit 2, nie mit abgeschnittenem Baum weiterrechnen).
LAGE_ALLE_LIMIT = 3000
_PR_RANG = {"OPEN": 0, "MERGED": 1, "CLOSED": 2}   # offen vor gemergt vor geschlossen


def _lage_gh_json(*args):
    """`gh` lesen und als JSON parsen; jeder Fehler endet als SystemExit mit ABBRUCH-Text (cmd_lage macht Exit 2)."""
    out = _gh(*args)
    try:
        return json.loads(out)
    except json.JSONDecodeError as exc:
        sys.exit("ABBRUCH: `gh %s` lieferte ungueltiges JSON: %s" % (" ".join(args[:2]), exc))


# 30 Tickets je Suche; Quelle: Plan A2 (Block 30 <= 1,03 s), A1 mit 139 Aliasen HTTP 502.
# Konsequenz: ceil(Tickets/30) Suchaufrufe, kein Abschneiden.
LAGE_PR_BLOCK = 30
# 100 je Seite / Zustandsaufruf; Quelle: API-Maximum (GL-10: first:101 -> EXCESSIVE_PAGINATION),
# G2 mit 160 Aliasen in 0,81 s. Konsequenz: ceil(Treffer/100) Seiten bzw. Zustandsaufrufe.
# first:1 bei den Zaehl-Suchen: API-Mindestmenge; gelesen wird nur issueCount, keine Treffer-Kappe.
_LAGE_PR_SUCHE = ("query($q:String!,$endCursor:String){search(type:ISSUE,first:100,after:$endCursor,query:$q)"
                  "{issueCount pageInfo{hasNextPage endCursor} nodes{... on PullRequest{number headRefName}}}}")
# Index-Front: die neueste PR, die die Suche kennt (`sort:created-desc`, first:1 = API-Mindestmenge; Quelle: Diagnose
# 2026-12-02, Index stand ~1,5 h zurueck, GitHub-Suchregister haengt hinter der Anlage). Direkt gelesen wird nur, was ueber
# der Front liegt: Seitenzahl = ceil(Rueckstand/100), unabhaengig von der PR-Gesamtzahl. Konsequenz: wie weit der Index
# auch zurueckliegt, die Gegenzaehlung bleibt beweisbar; kein festes Zeitfenster, das reissen kann.
_LAGE_PR_ABGLEICH = (
    "query($owner:String!,$name:String!,$alle:String!,$endCursor:String){"
    "repository(owner:$owner,name:$name){pullRequests(first:100,after:$endCursor,"
    "orderBy:{field:CREATED_AT,direction:DESC}){totalCount pageInfo{hasNextPage endCursor} "
    "nodes{number headRefName}}} "
    "front:search(type:ISSUE,first:1,query:$alle){issueCount nodes{... on PullRequest{number}}}}")
_LAGE_PR_ZUSTAND = "query($owner:String!,$name:String!){repository(owner:$owner,name:$name){%s}}"


def _lage_graphql_daten(antwort):
    """GraphQL-Fehler auch bei erfolgreichem gh-Prozess laut melden, nie Teildaten verwenden."""
    _form(isinstance(antwort, dict), "GraphQL-Antwort ist kein Objekt")
    _form(not antwort.get("errors"), "GraphQL errors: %r" % antwort.get("errors"))
    _form(isinstance(antwort.get("data"), dict), "GraphQL data fehlt")
    return antwort["data"]


def _lage_repos():
    daten = _lage_gh_json("repo", "view", "--json", "nameWithOwner")
    _form(isinstance(daten, dict) and isinstance(daten.get("nameWithOwner"), str), "Repo-Name fehlt")
    repo = daten["nameWithOwner"]
    _form(repo.count("/") == 1 and all(repo.split("/")), "Repo-Name nicht als owner/name lesbar")
    code = _repo_von(TICKET_REPO, WERKZEUG_PROJEKT)
    # #6506: das Code-Repo gilt unter beiden Namen; gesucht wird unter dem aktuellen (`repo:` kennt keine Umleitung).
    if wurzeln.repo_passt(repo, code):
        return (TICKET_REPO, repo)
    if repo != TICKET_REPO:
        return (repo,)
    return (TICKET_REPO, wurzeln.repo_name_aktuell(code, lambda args: _lage_gh_json(*args),
                                                   fehler=lambda text: SystemExit("ABBRUCH: " + text)))


def _lage_prs_der_tickets(nrs, repos=None):
    """Erst alle Repo-Lesungen erfolgreich abschliessen, dann die Listen zusammenfuehren."""
    nrs = list(nrs)
    if not nrs:
        return []
    listen = [_lage_prs_im_repo(nrs, repo) for repo in (_lage_repos() if repos is None else repos)]
    return [pr for liste in listen for pr in liste]


def _lage_prs_im_repo(nrs, repo):
    """`_lage_prs_im_repo(nrs, repo)` liefert die PRs des Repos, deren Zweig mit `ticket/<nr>-` für ein `nr` aus `nrs` beginnt, alle Zustände, mit Zustand und Zweig direkt von GitHub gelesen. Jeder Verstoß gegen die folgenden Prüfungen endet als ABBRUCH (`cmd_lage` macht Exit 2), nie mit Teilliste.
    Bewiesen je Lauf: (1) je Such-Block `issueCount` auf allen Seiten gleich; (2) letzte Seite `hasNextPage` false; (3) Nummern im Block eindeutig, Zahl der Knoten ≥ `issueCount`; (4) `issueCount` ≤ 1000; (5) jeder Knoten hat `number` und `headRefName`, sein Zweig beginnt mit einem Präfix des Blocks; (6) jede `gh`-Fehlermeldung (HTTP 502/504, GraphQL `errors`) bricht ab; (7) Gegenzählung in einem Aufruf, vor den Ticket-Suchen gelesen (der Index wächst nur, die späteren Suchen sehen mindestens alle PRs ≤ Front; Treffer über der Front bleiben, auch wenn die Direktliste sie noch nicht kannte; Zustand und Zweig kommen je Nummer aus dem Direktabruf, die Direktliste gilt bei Überschneidung): PR-Gesamtzahl direkt minus Gesamtzahl im Suchregister ist ≥ 0 und gleich der Zahl der direkt gelesenen PRs, die neuer als die Index-Front sind (neueste PR, die das Suchregister kennt); die direkte Liste (neueste zuerst) ist bis zur Front-Nummer selbst gelesen (eine kleinere Nummer ohne Front-Treffer → ABBRUCH), Front fehlt oder leeres Register → ABBRUCH; (8) jede gefundene Nummer antwortet beim Direktabruf, ihr Zweig beginnt weiter mit dem Präfix ihres Tickets.
    Angenommen, nicht je Lauf bewiesen: (A) angelegte PRs verschwinden nicht aus GitHub, das Suchregister ist eine Teilmenge (ein Verstoß zeigt sich als negative Lücke → ABBRUCH); (I) das Suchregister nimmt PRs in Anlage-Reihenfolge auf, die Lücke liegt nur oben, nie mitten im Register (ein Verstoß zeigt sich als Zahl über der Front ≠ Lücke → ABBRUCH; ein fester Verzug wird nicht mehr angenommen); (R1) die Suche liefert zu `head:`-Präfixen alle registrierten Treffer, auch bei Zeitüberschreitung (gemessen: 434 von 434 Tickets, 139 offene, vier Bäume zeilengleich); (R2) ein PR, dessen Zweig nach dem Anlegen umbenannt wurde, steht im Register unter dem neuen Namen (heute 0 bekannte Fälle; der alte Vollabruf hatte dieselbe Lage nicht, er las `headRefName` direkt).
    """
    nrs = sorted({str(int(n)) for n in nrs}, key=int)
    if not nrs:
        return []
    owner, name = repo.split("/", 1)
    praefixe = tuple("%s%s-" % (ZWEIG_PRAEFIX, n) for n in nrs)
    args = ("api", "graphql", "-F", "owner=" + owner, "-F", "name=" + name,
            "-f", "alle=repo:%s is:pr sort:created-desc" % repo, "-f", "query=" + _LAGE_PR_ABGLEICH)
    antwort = _lage_graphql_daten(_lage_gh_json(*args))
    ueber_front, gesehen, cursoren = [], set(), set()
    grundzahlen = None
    front_nr = None
    while True:
        repository = antwort.get("repository")
        _form(isinstance(repository, dict), "PR-Gegenzaehlung repository fehlt")
        verb = repository.get("pullRequests")
        _form(isinstance(verb, dict) and _ganz(verb.get("totalCount")) and verb["totalCount"] >= 0
              and isinstance(verb.get("nodes"), list), "PR-Direktliste nicht lesbar")
        info = verb.get("pageInfo")
        _form(isinstance(info, dict) and isinstance(info.get("hasNextPage"), bool), "PR-Direktliste pageInfo fehlt")
        if grundzahlen is None:
            front = antwort.get("front")
            _form(isinstance(front, dict) and _ganz(front.get("issueCount")) and front["issueCount"] >= 0
                  and isinstance(front.get("nodes"), list), "PR-Gegenzaehlung front fehlt")
            if verb["totalCount"] == 0 and front["issueCount"] == 0:
                grundzahlen, front_nr = (0, 0), 0   # Repo ohne jede PR: nichts zu zaehlen, nichts zu verlieren
                break
            _form(front["issueCount"] > 0 and front["nodes"], "Suchregister leer, Index-Front fehlt")
            _form(isinstance(front["nodes"][0], dict) and _ganz(front["nodes"][0].get("number")),
                  "Index-Front nicht lesbar")
            front_nr = front["nodes"][0]["number"]
            grundzahlen = (verb["totalCount"], front["issueCount"])
        _form(verb["totalCount"] == grundzahlen[0],
              "PR-Liste wechselte beim Lesen (totalCount %s statt %s), `lage` neu starten"
              % (verb["totalCount"], grundzahlen[0]))
        front_erreicht = False
        for p in verb["nodes"]:
            _form(isinstance(p, dict) and _ganz(p.get("number")) and isinstance(p.get("headRefName"), str),
                  "PR-Direktlisten-Eintrag nicht lesbar")
            _form(p["number"] not in gesehen, "PR-Direktliste enthaelt doppelte Nummern")
            gesehen.add(p["number"])
            if p["number"] <= front_nr:
                _form(p["number"] == front_nr, "Index-Front #%d fehlt in der Direktliste (naechste Nummer #%d)"
                      % (front_nr, p["number"]))
                front_erreicht = True
                break
            ueber_front.append(p)
        if front_erreicht:
            break
        _form(info["hasNextPage"], "Index-Front #%d in der Direktliste nicht erreicht" % front_nr)
        cursor = info.get("endCursor")
        _form(isinstance(cursor, str) and cursor and cursor not in cursoren, "PR-Direktliste endCursor fehlt/wiederholt")
        cursoren.add(cursor)
        antwort = _lage_graphql_daten(_lage_gh_json(*args, "-f", "endCursor=" + cursor))
    direkt, register = grundzahlen
    luecke = direkt - register
    if luecke < 0 or luecke != len(ueber_front):
        sys.exit("ABBRUCH: PR-Gegenzaehlung scheitert (Luecke gesamt %d, Zahl ueber Index-Front #%d: %d). `lage` neu "
                 "starten; bei dauerhafter Register-Luecke: expliziter Vollabruf zur Diagnose oder REST-Suche A3 "
                 "laut Bauplan #3344, kein automatischer Rueckfall." % (luecke, front_nr, len(ueber_front)))
    # Reihenfolge ist Beweis: erst Front und Direktliste, dann die Ticket-Suchen. Der Index waechst nur, die spaeteren
    # Suchen sehen also mindestens alle PRs <= Front; Suchtreffer ueber der Front bleiben (Direktabruf je Nummer prueft Zweig und Zustand), bei Ueberschneidung gewinnt die Direktliste.
    mitglied = {}
    for i in range(0, len(nrs), LAGE_PR_BLOCK):
        teil = tuple("%s%s-" % (ZWEIG_PRAEFIX, n) for n in nrs[i:i + LAGE_PR_BLOCK])
        seiten = _lage_gh_json("api", "graphql", "--paginate", "--slurp", "-f",
                               "q=repo:%s is:pr %s" % (repo, " ".join("head:" + p for p in teil)),
                               "-f", "query=" + _LAGE_PR_SUCHE)
        _form(isinstance(seiten, list) and seiten, "PR-Suche lieferte keine Seitenliste")
        total, nummern = None, set()
        for seite in seiten:
            verb = _lage_graphql_daten(seite).get("search")
            _form(isinstance(verb, dict) and _ganz(verb.get("issueCount")) and verb["issueCount"] >= 0
                  and isinstance(verb.get("nodes"), list), "PR-Suchseite nicht lesbar")
            info = verb.get("pageInfo")
            _form(isinstance(info, dict) and isinstance(info.get("hasNextPage"), bool), "PR-pageInfo fehlt")
            if total is None:
                total = verb["issueCount"]
            _form(verb["issueCount"] == total, "PR-issueCount wechselte: %s statt %s" % (verb["issueCount"], total))
            # 1000 Suchtreffer; Quelle: GitHub Search-Doku (2026-12-01). Konsequenz: Abbruch, keine Teilliste.
            _form(total <= 1000, "PR-issueCount %s ueber Such-Kappe 1000" % total)
            for p in verb["nodes"]:
                _form(isinstance(p, dict) and _ganz(p.get("number")) and isinstance(p.get("headRefName"), str),
                      "PR-Eintrag nicht lesbar: %r" % (p,))
                _form(p["headRefName"].startswith(teil), "PR-Suche lieferte fremden Zweig: %s" % p["headRefName"])
                _form(p["number"] not in nummern, "PR-Suche enthaelt doppelte Nummern")
                nummern.add(p["number"])
                mitglied[p["number"]] = next(pf for pf in teil if p["headRefName"].startswith(pf))
        _form(not info["hasNextPage"], "PR-Suche endet mit hasNextPage=true")
        _form(len(nummern) >= total, "PR-Suche unvollstaendig: %s gelesen, issueCount %s" % (len(nummern), total))

    _form(front_nr or not mitglied, "PR-Suche fand Treffer %s bei leerer Gegenzaehlung (PR waehrend des Laufs angelegt), "
          "`lage` neu starten" % sorted(mitglied))
    for p in ueber_front:
        if p["headRefName"].startswith(praefixe):
            mitglied[p["number"]] = next(pf for pf in praefixe if p["headRefName"].startswith(pf))
    nummern = sorted(mitglied)
    prs = []
    for i in range(0, len(nummern), 100):
        teil = nummern[i:i + 100]
        query = _LAGE_PR_ZUSTAND % " ".join(
            "p%d:pullRequest(number:%d){number state headRefName}" % (n, n) for n in teil)
        daten = _lage_graphql_daten(_lage_gh_json("api", "graphql", "-F", "owner=" + owner, "-F", "name=" + name,
                                                "-f", "query=" + query)).get("repository")
        _form(isinstance(daten, dict), "PR-Zustandsabruf repository fehlt")
        for n in teil:
            p = daten.get("p%d" % n)
            _form(isinstance(p, dict) and _ganz(p.get("number")) and p["number"] == n
                  and isinstance(p.get("state"), str) and p["state"] in _PR_RANG
                  and isinstance(p.get("headRefName"), str), "PR #%s antwortet nicht lesbar beim Direktabruf" % n)
            _form(p["headRefName"].startswith(mitglied[n]), "PR #%s hat beim Direktabruf fremden Zweig" % n)
            prs.append(dict(p, repo=repo))
    return prs


def _form(ok, text):
    """Form einer gh-Antwort pruefen: sonst ABBRUCH (cmd_lage macht daraus Exit 2). Nur None/fehlend = leer."""
    if not ok:
        sys.exit("ABBRUCH: gh-Antwort unbrauchbar: %s" % text)


def _ganz(x):
    return isinstance(x, int) and not isinstance(x, bool)


def _eintrag(t, wo, state_pflicht):
    """Gemeinsame Felder eines Tickets aus `issue list|view` pruefen (number, title, state, labels)."""
    _form(isinstance(t, dict), "%s ist kein Objekt" % wo)
    _form(_ganz(t.get("number")), "%s: number ist keine Zahl" % wo)
    _form(isinstance(t.get("title"), str), "%s: title ist kein Text" % wo)
    if state_pflicht:
        _form(t.get("state") in ("OPEN", "CLOSED"), "%s: state ist weder OPEN noch CLOSED" % wo)
    labels = t.get("labels")
    _form(labels is None or (isinstance(labels, list) and all(
        isinstance(l, dict) and isinstance(l.get("name"), str) for l in labels)), "%s: labels nicht lesbar" % wo)


def _marken(daten):
    return [l["name"] for l in daten.get("labels") or []]


def _pr_waehlen(prs, nr):
    """Der PR zu Ticket <nr> (Zweig `ticket/<nr>-*`) als (Nummer, Zustand) oder None.
    Mehrere: offen vor gemergt vor geschlossen; bei gleichem Zustand Papier vor Code,
    innerhalb eines Repos die hoechste Nummer. Der Tupel-Vertrag bleibt unveraendert."""
    praefix = "%s%s-" % (ZWEIG_PRAEFIX, nr)
    treffer = [p for p in prs if str(p.get("headRefName", "")).startswith(praefix)]
    if not treffer:
        return None
    p = min(treffer, key=lambda x: (_PR_RANG.get(x.get("state"), 3),
                                    x.get("repo") != TICKET_REPO, -int(x["number"])))
    return p["number"], p["state"]


def _lage_pr_text(prs, nr, repos):
    if len(repos) == 1:
        pr = _pr_waehlen(prs, nr)
        return "%s #%s" % (pr[1], pr[0]) if pr else "kein PR"
    teile = []
    for repo in repos:
        pr = _pr_waehlen([p for p in prs if p["repo"] == repo], nr)
        teile.append(repo.split("/", 1)[1] + " " + ("%s #%s" % (pr[1], pr[0]) if pr else "kein PR"))
    return "; ".join(teile)


def lage_vorschlag(zustand, marken, pr, unter_offen, unter_gesamt):
    """Naechster Schritt je Ticket, reine Funktion, erste Regel gewinnt (None = Ticket ist zu).
    "Wartet auf Hans" zaehlt nur ueber die Marke (#1083), nie ueber den Text."""
    if zustand == "CLOSED":
        return None
    if LABEL_HALT in marken or (pr and pr[1] == "OPEN") or unter_offen:
        return "weiter"
    if unter_gesamt and not unter_offen:
        return "schließen"
    if pr and pr[1] == "MERGED":
        return "schließen"
    if LABEL_GEPARKT in marken:
        return "geparkt"
    if LABEL_LAEUFT in marken:
        return "weiter"
    return "öffnen"


def _summe(summary):
    """(gesamt, offen) aus subIssuesSummary; None = keine."""
    if summary is None:
        return 0, 0
    _form(isinstance(summary, dict), "subIssuesSummary ist kein Objekt")
    gesamt, fertig = summary.get("total"), summary.get("completed")
    _form(_ganz(gesamt) and _ganz(fertig), "subIssuesSummary.total/completed fehlen oder sind keine Zahlen")
    return gesamt, gesamt - fertig


def _blocker(t):
    """Offene Blocker aus `blockedBy` als Text `#573, #574` oder `-`; None = keine, geschlossene zaehlen nicht."""
    n = t.get("number")
    b = t.get("blockedBy")
    _form(b is None or isinstance(b, dict), "blockedBy von #%s ist kein Objekt" % n)
    knoten, gesamt = [], None
    if b is not None:
        knoten, gesamt = b.get("nodes"), b.get("totalCount")
        _form(isinstance(knoten, list) and all(
            isinstance(k, dict) and _ganz(k.get("number")) and k.get("state") in ("OPEN", "CLOSED")
            for k in knoten), "blockedBy.nodes von #%s fehlt oder ist nicht lesbar" % n)
        _form(_ganz(gesamt), "blockedBy.totalCount von #%s fehlt oder ist keine Zahl" % n)
        if gesamt > len(knoten):
            print("WARNUNG: Ticket #%s hat %d Blocker, gh lieferte nur %d - die Blocker-Angabe ist unvollstaendig."
                  % (n, gesamt, len(knoten)), file=sys.stderr)
    return ", ".join("#%s" % k["number"] for k in knoten if k["state"] == "OPEN") or "-"


def _wurzel_zeile(t):
    gesamt, offen = _summe(t.get("subIssuesSummary"))
    return "#%s %s | Marken: %s | Unter-Tickets: %d (offen %d) | Blockiert von: %s" % (
        t["number"], t.get("title", ""), ", ".join(_marken(t)) or "-", gesamt, offen, _blocker(t))


def _lage_zaehlung(liste):
    """Schlusszeile: Tickets ohne Wert je Ebene (Wurzel: dringlichkeit:*, Unter-Ticket: notwendigkeit:*).
    Nur eine Marke der eigenen Ebene zaehlt; nichts blockiert."""
    def ohne(tickets, praefix, werte):
        ok = {"%s:%s" % (praefix, w) for w in werte}
        return sum(1 for t in tickets if not ok & set(_marken(t)))
    wurzeln = [t for t in liste if not t.get("parent")]
    unter = [t for t in liste if t.get("parent")]
    return "%d Wurzel-Tickets offen, %d ohne Dringlichkeit; %d Unter-Tickets, %d ohne notwendigkeit." % (
        len(wurzeln), ohne(wurzeln, "dringlichkeit", DRINGLICHKEIT_WERTE),
        len(unter), ohne(unter, "notwendigkeit", NOTWENDIGKEIT_WERTE))


def _lage_wartet(body, kommentare, hat_marke, nr=None, historie=None):
    """Spalte "Wartet:" in `lage <nr>`: folgt der Marke (#1083); die juengste Zeile (wartet_marke.wartet_zeile)
    liefert nur den Inhalt und zeigt Abweichungen."""
    if nr is not None:
        historie = wartet_marke.historie_fuer(_gh, nr, body, kommentare)
    vorher, _ = wartet_marke.vergleich_vor(historie, kommentare)
    zustand, _ort, inhalt = wartet_marke.wartet_zeile(body, kommentare, historie=historie)
    if hat_marke:
        if zustand is None:
            text = "ja: Zeile fehlt"
        elif zustand == wartet_marke.NICHTS:
            text = "ja: %s (Abweichung: Zeile sagt Nichts, Marke da)" % inhalt
        else:
            text = "ja: %s" % inhalt
    else:
        text = "- (Abweichung: Zeile offen, Marke fehlt: %s)" % inhalt if zustand == wartet_marke.OFFEN else "-"
    if wartet_marke.widerspruch(body, kommentare, abschnitt_vorher=vorher, historie=historie):
        text += " (Abschnitt offen, jüngster Kommentar Nichts)"
    return text


def _lage_baum(nr, eintraege=None):
    """Zeilen und Tiefe des Baums ab `nr`. `eintraege` (Liste, nur fuer --angebote): je Ticket ein dict
    (nr, ebene, zustand, vorschlag, blocker, marken); erst alle Knoten lesen, dann einmal deren PRs,
    danach Zeilen in derselben Reihenfolge bauen; ohne `eintraege` bleibt die Ausgabe wie vor E2."""
    zeilen, tiefe, knoten_liste = [], [0], []

    def knoten(n, ebene):
        daten = _lage_gh_json("issue", "view", str(n), "--json",
                              "number,title,state,labels,body,comments,subIssues,blockedBy")
        if not isinstance(daten, dict) or str(daten.get("number")) != str(n):
            sys.exit("ABBRUCH: `gh issue view` lieferte kein Ticket #%s." % n)
        _eintrag(daten, "Ticket #%s" % n, True)
        _form(daten.get("body") is None or isinstance(daten["body"], str), "body von #%s ist kein Text" % n)
        komm = daten.get("comments")
        _form(komm is None or (isinstance(komm, list) and all(
            isinstance(c, dict) and (c.get("body") is None or isinstance(c["body"], str)) for c in komm)),
            "comments von #%s nicht lesbar" % n)
        unter = daten.get("subIssues")
        _form(unter is None or isinstance(unter, dict), "subIssues von #%s ist kein Objekt" % n)
        kinder, gesamt = [], None          # subIssues None = keine; ist es ein Objekt, sind nodes und totalCount Pflicht
        if unter is not None:
            kinder, gesamt = unter.get("nodes"), unter.get("totalCount")
            _form(isinstance(kinder, list) and all(
                isinstance(k, dict) and _ganz(k.get("number")) and k.get("state") in ("OPEN", "CLOSED")
                for k in kinder), "subIssues.nodes von #%s fehlt oder ist nicht lesbar" % n)
            _form(_ganz(gesamt), "subIssues.totalCount von #%s fehlt oder ist keine Zahl" % n)
        if gesamt is not None and gesamt > len(kinder):
            print("WARNUNG: Ticket #%s hat %d Unter-Tickets, gh lieferte nur %d - der Baum ist unvollstaendig."
                  % (n, gesamt, len(kinder)), file=sys.stderr)
        knoten_liste.append((n, ebene, daten, kinder, gesamt))
        for k in kinder:
            knoten(k["number"], ebene + 1)

    knoten(nr, 1)
    repos = _lage_repos()
    prs = _lage_prs_der_tickets([n for n, _, _, _, _ in knoten_liste], repos)
    for n, ebene, daten, kinder, gesamt in knoten_liste:
        offen = [k for k in kinder if k.get("state") == "OPEN"]
        marken = _marken(daten)
        wartet = _lage_wartet(daten.get("body"), daten.get("comments"), LABEL_HALT in marken, nr=n)
        pr = _pr_waehlen(prs, n)
        # unsichtbare Unter-Tickets (totalCount > nodes) gelten als moeglicherweise offen
        unsichtbar = max(0, (gesamt or 0) - len(kinder))
        vorschlag = lage_vorschlag(daten.get("state"), marken, pr, len(offen) + unsichtbar,
                                   max(len(kinder), gesamt or 0))
        tiefe[0] = max(tiefe[0], ebene)
        blocker = _blocker(daten)
        if eintraege is not None:
            eintraege.append({"nr": str(n), "ebene": ebene, "zustand": daten.get("state"),
                              "vorschlag": vorschlag, "blocker": blocker, "marken": marken})
        zeilen.append("%s#%s %s | %s | PR: %s | Wartet: %s | Marken: %s | Vorschlag: %s | Blockiert von: %s" % (
            "  " * (ebene - 1), n, daten.get("title", ""), "zu" if daten.get("state") == "CLOSED" else "offen",
            _lage_pr_text(prs, n, repos), wartet,
            ", ".join(marken) or "-", vorschlag or "zu", blocker))
    return zeilen, tiefe[0]


def _lage_baum_gesammelt(nr, eintraege, spur=None):
    """Wie `_lage_baum` nur fuer --angebote, aber mit Sammel-Abrufen (`issue list --state all`,
    PRs nur offener Baum-Knoten per GraphQL) statt je Ticket einem `issue view` (SYS-ANGEBOT-02 E1). Der Baum wird aus
    `parent.number` rekonstruiert (Kinder aufsteigend nach Nummer); fuellt `eintraege` wie `_lage_baum`."""
    if spur:
        spur("Issues abrufen (alle)")
    alle = _lage_gh_json("issue", "list", "--state", "all", "--limit", str(LAGE_ALLE_LIMIT), "--json",
                         "number,title,state,labels,parent,blockedBy")
    _form(isinstance(alle, list), "`gh issue list` lieferte keine Liste")
    if len(alle) >= LAGE_ALLE_LIMIT:
        sys.exit("ABBRUCH: `gh issue list` lieferte genau %d Tickets (LAGE_ALLE_LIMIT) - der Baum waere evtl. "
                 "abgeschnitten." % LAGE_ALLE_LIMIT)
    nach_nr, kinder_von = {}, {}
    for t in alle:
        _eintrag(t, "Listeneintrag", True)
        eltern = t.get("parent")
        _form(eltern is None or (isinstance(eltern, dict) and _ganz(eltern.get("number"))),
              "parent von #%s hat unerwartete Form" % t["number"])
        nach_nr[t["number"]] = t
        if eltern is not None:
            kinder_von.setdefault(eltern["number"], []).append(t["number"])
    wurzel = int(nr)
    if wurzel not in nach_nr:
        sys.exit("ABBRUCH: `gh issue list` enthaelt Ticket #%s nicht." % nr)
    besucht, knoten_liste = set(), []

    def knoten(n, ebene):
        _form(n not in besucht, "Ticket #%s kommt im Baum doppelt vor (Zyklus)" % n)
        besucht.add(n)
        daten = nach_nr[n]
        kinder = sorted(kinder_von.get(n, []))
        knoten_liste.append((n, ebene, daten, kinder))
        for k in kinder:
            knoten(k, ebene + 1)

    knoten(wurzel, 1)
    if spur:
        spur("PRs abrufen (offene Tickets)")
    prs = _lage_prs_der_tickets([n for n, _, daten, _ in knoten_liste if daten["state"] == "OPEN"])
    for n, ebene, daten, kinder in knoten_liste:
        offen = sum(1 for k in kinder if nach_nr[k].get("state") == "OPEN")
        marken = _marken(daten)
        vorschlag = lage_vorschlag(daten.get("state"), marken, _pr_waehlen(prs, n), offen, len(kinder))
        eintraege.append({"nr": str(n), "ebene": ebene, "zustand": daten.get("state"),
                          "vorschlag": vorschlag, "blocker": _blocker(daten), "marken": marken})


# --- lage <nr> --angebote (SYS-ANGEBOT-01 E2): nur Faelliges, einmal je Stand -------------------------------
# Merk-Ort: _runtime/ der eigenen Arbeitskopie (nicht in Git, _runtime/.gitignore); Umgebung
# KS_ANGEBOTE_MERK_ORDNER lenkt ihn um (Tests). Der Fingerabdruck ist Eltern-Ticket + sortierte Paare Nr/Art -
# nicht die Sitzung (`lage` kennt keine session_id), damit auch eine neue Mini-Sitzung nichts wiederholt.
ANGEBOT_SCHLIESSEN, ANGEBOT_OEFFNEN, ANGEBOT_ABRAEUMEN = "schließen", "öffnen", "abräumen"
# E7.12f (ii): eigene Anzeige-Art für ein Kind, das nach FERTIG wieder arbeitet. Sie entsteht
# erst in `_angebote_orca_zustand` (nach Sammeln und Gegenprobe), nicht in `_angebote_sammeln`;
# `worker_vorschlaege` sieht sie deshalb nicht (plant keine Änderung dort).
ANGEBOT_ARBEITET_WIEDER = "arbeitet wieder"
ANGEBOT_ARTEN = (ANGEBOT_SCHLIESSEN, ANGEBOT_OEFFNEN, ANGEBOT_ABRAEUMEN)
# E7.12f (ii), Wirkende Werte: Zeitgrenze je Orca-Abfrage 2,0 s - Quelle M47 (2026-12-02:
# `orca agent list --worktree path:<Ordner> --json` fünfmal 0,51 bis 0,62 s), 2,0 s ist das
# gut Dreifache des längsten Laufs; Folge beim Überschreiten: laute Fehlerzeile, für diese
# Nummer kein Angebot (fail-closed, der nächste Weckruf versucht es neu).
ANGEBOT_ORCA_ZEIT = 2.0
# Zeitgrenze für das eine `git worktree list --porcelain -z` je Aufruf: 1,0 s - Quelle: Lauf
# [G] 2026-12-02 (fünfmal 0,12 bis 0,16 s in diesem Repo), gut das Sechsfache; Folge wie oben.
ANGEBOT_WORKTREE_ZEIT = 1.0


def _orca_naht():
    """Orca-Naht fuer die Zustandsabfrage (lazy wie `_starter_nummer_abfragen`), einmal je Aufruf."""
    import orca_ticket
    return orca_ticket.Naht()


def _orca_zielordner(naht):
    """Zielordner aller Ticket-Worktrees und den Grund, wenn nicht bestimmbar (E7.12f (ii)).

    `ende` nimmt den Pfad aus `git worktree list --porcelain -z` ueber `worktrees` und filtert
    auf die Nummer; das Angebot nutzt dieselbe Funktion und denselben Filter, damit beide
    Stellen denselben Ordner pruefen (Plan Runde 6, Einwand 2). Die Abfrage laeuft einmal je
    Aufruf."""
    import orca_ticket
    try:
        return orca_ticket.worktrees(naht, zeit=ANGEBOT_WORKTREE_ZEIT, lesend=True), None
    except (orca_ticket.Abbruch, OSError, ValueError, KeyError, TypeError) as exc:
        return None, " ".join(str(exc).split())


def _orca_sitzungen(naht, ordner):
    """(arbeitet, Zustand, None) oder (None, None, Grund) fuer einen Ordner (E7.12f (ii)).

    "arbeitet" = `working`, `blocked` oder `waiting` (dieselbe Deutung wie `lage` und
    `neustart`); fehlt der Zustand oder ist er unbekannt, ist das ein Grund, kein stilles
    "ruht" - der Aufrufer bietet dann nichts an (fail-closed)."""
    import orca_ticket
    try:
        arbeitend = orca_ticket.arbeitende_sitzungen(naht, ordner, zeit=ANGEBOT_ORCA_ZEIT)
    except (orca_ticket.Abbruch, OSError) as exc:      # OrcaAusfall ist ein Abbruch
        return None, None, " ".join(str(exc).split())
    return (True, arbeitend[0].get("state"), None) if arbeitend else (False, None, None)


def _angebote_sammeln(eintraege, basis_pfad, spur=None, allein=False, ausfaelle=None, dauerhaft=None):
    """Faellige Angebote je Art als {art: [nr, ...]} (nur nicht-leere Arten). Reine Auswertung der Lage-Eintraege.
    schliessen: Vorschlag "schließen". oeffnen: Vorschlag "öffnen" nur bei "Blockiert von: -" und nur, wenn
    `<basis_pfad>/<nr>` (oder der Ordner am neuen Ort; mit `allein` nur unter `basis_pfad`) NICHT steht (steht der Ordner, ist das Ticket schon offen) und die Marke `laeuft` nicht
    gesetzt ist (die Sitzung kann in einem anderen Ordner laufen). abraeumen: Ticket zu und
    `<basis_pfad>/<nr>` steht noch. Tickets mit der Marke `dauer` (dauerhaft offenes Berichts-Ticket) bekommen
    nie ein Angebot. Das Wurzel-Ticket selbst bekommt nie "öffnen" und nie "abräumen" (es ist der eigene,
    laufende Ordner des Aufrufers). Ein Ticket mit unbrauchbarem Ordner-Pfad (unlesbar, toter Verweis, an beiden
    Orten) faellt allein aus: Zeile auf stderr und, mit `ausfaelle` (Liste), dort (nr, grund). `dauerhaft` (Dict)
    bekommt {nr: Art} nur fuer Ausfaelle, die ein neuer Lauf nicht behebt (beide Orte, toter Verweis)."""
    angebote = {art: [] for art in ANGEBOT_ARTEN}

    def ausfall(nr, grund, zeile):
        print(zeile, file=sys.stderr)
        if ausfaelle is not None:
            ausfaelle.append((nr, grund))

    for e in eintraege:
        if "dauer" in e["marken"]:
            continue
        wurzel = e["ebene"] == 1
        if spur:
            spur(f"Worktree pruefen #{e['nr']}")
        orte = [Path(basis_pfad) / e["nr"]] if allein else wurzeln.ticket_orte(
            WERKZEUG_PROJEKT, e["nr"], str(basis_pfad))
        # Liste statt Generator: beide Orte werden geprueft, ein unlesbarer faellt nie still weg.
        try:
            stehen = [p for p in orte if p is not None and wurzeln.pfad_steht(p)]
            if len(stehen) > 1:                   # Anzeige: nur dieses Ticket faellt aus, der Lauf geht weiter
                grund = "steht an beiden Orten, von Hand klaeren: %s UND %s" % (stehen[0], stehen[1])
                ausfall(e["nr"], grund, "Ticket #%s %s - kein Angebot." % (e["nr"], grund))
                if dauerhaft is not None:
                    dauerhaft[e["nr"]] = "doppelt"
                continue
            steht = any([wurzeln.ordner_steht(p) for p in stehen])
        except wurzeln.WurzelFehler as exc:        # unlesbar/toter Verweis: nur dieses Ticket faellt aus
            ausfall(e["nr"], str(exc), "Ticket #%s: %s - kein Angebot." % (e["nr"], exc))
            # Toter Verweis: der Eintrag steht, sein Ziel fehlt (Ursache "nicht gefunden"); sonst nur unlesbar.
            if dauerhaft is not None and isinstance(exc.__cause__, (FileNotFoundError, NotADirectoryError)):
                dauerhaft[e["nr"]] = "toter-verweis"
            continue
        if e["vorschlag"] == ANGEBOT_SCHLIESSEN:
            angebote[ANGEBOT_SCHLIESSEN].append(e["nr"])
        elif (e["vorschlag"] == ANGEBOT_OEFFNEN and not wurzel and e["blocker"] == "-" and not steht
              and "laeuft" not in e["marken"]):
            angebote[ANGEBOT_OEFFNEN].append(e["nr"])
        elif e["zustand"] == "CLOSED" and not wurzel and steht:
            angebote[ANGEBOT_ABRAEUMEN].append(e["nr"])
    return {art: nrn for art, nrn in angebote.items() if nrn}


def _angebote_fingerabdruck(eltern, angebote, dauerhaft):
    paare = sorted(["%s/%s" % (nr, art) for art, nrn in angebote.items() for nr in nrn]
                   + ["%s/ausfall:%s" % (nr, art) for nr, art in dauerhaft.items()])
    return "%s|%s" % (eltern, ";".join(paare))


def _angebote_text(angebote):
    """Eine Zeile je Art, Gleichzeitiges gebuendelt.

    E7.12f (ii): Die Art "arbeitet wieder" bekommt eine eigene Zeile je Nummer, weil ihr Text
    den Orca-Zustand traegt: `Kind arbeitet wieder: #<nr> (Orca-Zustand <state>); kein
    Schließen-Angebot`."""
    zeilen = []
    for art, nrn in angebote.items():
        if art == ANGEBOT_ARBEITET_WIEDER:
            zeilen.extend(f"Kind arbeitet wieder: {nr}; kein Schließen-Angebot" for nr in nrn)
        else:
            zeilen.append("Angebot fällig (%s): %s" % (art, ", ".join("#%s" % nr for nr in nrn)))
    return "\n".join(zeilen)


def _angebote_merk_pfad(eltern):
    ordner = (os.environ.get("KS_ANGEBOTE_MERK_ORDNER") or "").strip()
    wo = Path(ordner) if ordner else wurzeln.runtime_pfad(SKRIPTE.parent)
    return wo / ("angebote_merk_%s.json" % eltern)


def _angebote_gemerkt(pfad):
    """Gemerkter Fingerabdruck oder None (Datei fehlt). Eine kaputte Datei bricht laut ab, kein stiller Ersatz."""
    try:
        daten = json.loads(Path(pfad).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:
        sys.exit("ABBRUCH: Merk-Datei %s nicht lesbar: %s" % (pfad, exc))
    if not isinstance(daten, dict) or not isinstance(daten.get("fingerabdruck"), str):
        sys.exit("ABBRUCH: Merk-Datei %s hat keinen Fingerabdruck." % pfad)
    return daten["fingerabdruck"]


def _angebote_merken(pfad, fingerabdruck):
    """Atomar (Tempname + os.replace). Einzige Schreibstelle von `--angebote`; Fehler laut als OSError."""
    pfad = Path(pfad)
    pfad.parent.mkdir(parents=True, exist_ok=True)
    tmp = pfad.with_name(pfad.name + ".tmp")
    tmp.write_text(json.dumps({"fingerabdruck": fingerabdruck}, ensure_ascii=True), encoding="utf-8")
    os.replace(str(tmp), str(pfad))


def _angebote_merken_laut(pfad, fingerabdruck):
    try:
        _angebote_merken(pfad, fingerabdruck)
    except OSError as exc:                                 # ohne Merken kaeme das Angebot bei jedem Weckruf wieder
        print("WARNUNG: Angebot nicht gemerkt (%s) - es kann sich wiederholen." % exc, file=sys.stderr)


# --- Gegenprobe vor dem Angebot "schließen" (SYS-ANGEBOT-03 E2, #2097) -----------------------------------------
# Je "schließen"-Kandidat ein `gh issue view` (Zeitlimit GH_ZEITLIMIT, keine neue Stoppuhr); `gegenprobe` urteilt.
# Protokoll: eine Zeile je Urteil in _runtime/angebote_gegenprobe.log (nicht in Git); Umgebung
# KS_ANGEBOTE_GEGENPROBE_LOG lenkt es um (Tests). Beleg im Protokoll hoechstens 120 Zeichen | Quelle: Bauch, aus
# worker_vorschlaege.HINWEIS_ZEILE_MAX = 200 abgeleitet, reine Lesehilfe | Folge: laengere Belege sind
# abgeschnitten, das Urteil bleibt gueltig. Fehler je Kandidat: Zeile "Angebote: Gegenprobe fuer #<nr> nicht
# gelesen (<erste Zeile des Grundes>)" statt Angebot; kein stiller Rueckfall auf "durch".
GEGENPROBE_BELEG_MAX = 120
# SYS-PRUEFTERMIN-01 E2: number belegt die Ticket-Zugehoerigkeit des Marker-Plans.
GEGENPROBE_FELDER = "number,title,body,comments,labels,state"


def _angebote_gegenprobe_pfad():
    pfad = (os.environ.get("KS_ANGEBOTE_GEGENPROBE_LOG") or "").strip()
    return (Path(pfad) if pfad
            else wurzeln.runtime_pfad(SKRIPTE.parent, "angebote_gegenprobe.log"))


def _angebote_gegenprobe_protokoll(eltern, nr, urteil, kennung, beleg):
    """Haengt eine Zeile an das Protokoll; ein Schreibfehler wird laut (stderr), bricht das Angebot nicht ab."""
    zeile = " · ".join([datetime.datetime.now().isoformat(timespec="seconds"), "#%s" % eltern, "#%s" % nr, urteil,
                        kennung or "-", beleg[:GEGENPROBE_BELEG_MAX]])
    pfad = _angebote_gegenprobe_pfad()
    try:
        pfad.parent.mkdir(parents=True, exist_ok=True)
        with open(pfad, "a", encoding="utf-8") as f:
            f.write(zeile + "\n")
    except OSError as exc:
        print("WARNUNG: Gegenprobe-Protokoll nicht geschrieben (%s)." % exc, file=sys.stderr)


def _angebote_gegenprobe(eltern, angebote, spur=None):
    """Gegenprobe je Nummer unter "schließen": (angebote ohne gesperrte, Fehlerzeilen). Leere Art faellt weg (der
    Fingerabdruck folgt dem, was wirklich angeboten wird). "öffnen" und "abräumen" bleiben unberuehrt. Ein
    Lesefehler (gh-Abbruch, unlesbare Antwort, unlesbare Kommentare) gilt nur fuer diesen Kandidaten: kein Angebot
    fuer ihn, eine laute Fehlerzeile; der Aufrufer merkt bei mindestens einer Fehlerzeile nichts."""
    nummern = angebote.get(ANGEBOT_SCHLIESSEN)
    if not nummern:
        return angebote, []
    heute, durch, fehler = datetime.date.today(), [], []
    for nr in nummern:
        try:
            if spur:
                spur(f"Gegenprobe: Issue abrufen #{nr}")
            ticket = _lage_gh_json("issue", "view", nr, "--json", GEGENPROBE_FELDER)
            wartet_marke._lesbar(ticket)
            schliessen_gegenprobe._lesen_paare(ticket)
            historie = wartet_marke.historie_fuer(_gh, ticket["number"], ticket.get("body"), ticket.get("comments"))
            urteil, kennung, beleg = schliessen_gegenprobe.gegenprobe(ticket, heute, historie=historie)
        # Nur Lesefehler (gh, Form) bleiben lokal; jeder andere Ausnahmetyp aus dem Baustein ist ein Programmfehler
        # und bricht den Lauf laut ab (gewollt, kein breites except, fail-closed).
        except (SystemExit, ValueError) as exc:
            grund = str(exc.code if isinstance(exc, SystemExit) else exc)
            grund = re.sub(r"^ABBRUCH:\s*", "", grund).strip().splitlines()
            fehler.append("Angebote: Gegenprobe für #%s nicht gelesen (%s)" % (nr, grund[0] if grund else "unbekannt"))
            continue
        if spur:
            spur(f"Gegenprobe protokollieren #{nr}")
        _angebote_gegenprobe_protokoll(eltern, nr, urteil, kennung, beleg)
        if urteil == schliessen_gegenprobe.URTEIL_DURCH:
            durch.append(nr)
    neu = {art: nrn for art, nrn in angebote.items() if art != ANGEBOT_SCHLIESSEN}
    if durch:
        neu = {ANGEBOT_SCHLIESSEN: durch, **neu}
    return neu, fehler


def _angebote_orca_zustand(eltern, angebote, spur=None):
    """E7.12f (ii): vor dem Schließen-Angebot den Orca-Zustand des Zielordners lesen.

    (angebote ohne die Nummern, deren Kind wieder arbeitet, Fehlerzeilen). Die Wurzel (Ebene 1,
    `eltern`) wird nicht geprüft: ihr Ordner ist der des Aufrufers, dessen eigene Sitzung
    `working` steht, solange der Hook läuft. Zielordner genauso wie bei `ende` (dieselbe
    `worktrees`-Funktion, Filter auf die Nummer); genau ein Treffer wird geprüft, kein Treffer
    heißt "kein Steuer-Ordner, keine Sitzung" und das Angebot bleibt, mehr als ein Treffer oder
    eine gescheiterte Abfrage heißt "Zielordner nicht bestimmbar" - kein Angebot, laute Zeile.
    Ein Lesefehler gilt nur für diese Nummer; der Aufrufer merkt bei mindestens einer
    Fehlerzeile nichts (derselbe Weg wie bei der Gegenprobe)."""
    nummern = [str(n) for n in angebote.get(ANGEBOT_SCHLIESSEN, []) if str(n) != str(eltern)]
    if not nummern:
        return angebote, []
    naht = _orca_naht()
    ziele, ziel_grund = _orca_zielordner(naht)
    arbeitet, durch, fehler = [], [], []
    for nr in nummern:
        if ziele is None:
            fehler.append(f"Angebote: Zielordner für #{nr} nicht bestimmbar ({ziel_grund})")
            continue
        treffer = [z for z in ziele if z.nr == nr]
        if len(treffer) > 1:
            fehler.append(f"Angebote: Zielordner für #{nr} nicht bestimmbar "
                          f"({len(treffer)} Worktrees mit diesem Ticket-Zweig)")
            continue
        if not treffer:
            durch.append(nr)                       # kein Steuer-Ordner: nichts zu prüfen
            continue
        aktiv, zustand, grund = _orca_sitzungen(naht, treffer[0].pfad)
        if grund is not None:
            fehler.append(f"Angebote: Orca-Zustand für #{nr} nicht gelesen ({grund})")
        elif aktiv:
            arbeitet.append(f"#{nr} (Orca-Zustand {zustand})")
        else:
            durch.append(nr)
    neu = {art: nrn for art, nrn in angebote.items() if art != ANGEBOT_SCHLIESSEN}
    # Die Wurzel bleibt ohne Pruefung im Schliessen-Angebot (ihr Ordner ist der des Aufrufers).
    bleibt = [nr for nr in angebote.get(ANGEBOT_SCHLIESSEN, []) if str(nr) == str(eltern)]
    if durch or bleibt:
        neu = {ANGEBOT_SCHLIESSEN: bleibt + durch, **neu}
    if arbeitet:
        neu[ANGEBOT_ARBEITET_WIEDER] = arbeitet
    return neu, fehler


def cmd_luecke(args):
    """Nur lesend (#5107): Anker und Luecke des Tickets fuer die Gegenprobe des Schliessen-Angebots. Gibt Anker-Urteil,
    ungeklaerte Kommentare mit URL und Vorlagen fuer `Geklärt:`/`Erledigt:` aus (gleiche Funktion wie die Gegenprobe),
    die die Sitzung in den FERTIG-Bericht uebernimmt. Ein gh-Lesen, schreibt nichts. Exit 2 bei Lesefehler."""
    try:
        ticket = _lage_gh_json("issue", "view", str(args.nr), "--json", GEGENPROBE_FELDER)
        wartet_marke._lesbar(ticket)
        schliessen_gegenprobe._lesen_paare(ticket)
        historie = wartet_marke.historie_fuer(_gh, ticket["number"], ticket.get("body"), ticket.get("comments"))
        zeilen = schliessen_gegenprobe.luecke_vorlagen(ticket, datetime.date.today(), historie=historie)
    except (SystemExit, ValueError) as exc:
        grund = str(exc.code if isinstance(exc, SystemExit) else exc)
        print("ABBRUCH: luecke #%s nicht lesbar: %s" % (args.nr, re.sub(r"^ABBRUCH:\s*", "", grund)), file=sys.stderr)
        return 2
    for zeile in zeilen:
        print(zeile)
    return 0


def cmd_lage(args):
    """Liest nur: `gh issue list|view`, `gh repo view`, `gh api graphql` (PRs der Tickets). Erst dann wird ausgegeben -
    ein Fehler (Exit 2) hinterlaesst nie eine Teil-Ausgabe, die vollstaendig aussaehe.
    Mit --angebote (nur mit <nr>): nur die faelligen Angebote, jeder Stand einmal (Merk-Datei, E2)."""
    try:
        sys.stdout.reconfigure(encoding="utf-8")   # Titel mit Zeichen ausserhalb cp1252 (Repo-Weg, z. B. befunde.py)
        sys.stderr.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    try:
        if getattr(args, "angebote", False) and args.nr is None:
            sys.exit("ABBRUCH: --angebote braucht eine Ticket-Nummer (lage <nr> --angebote).")
        if args.nr is None:
            liste = _lage_gh_json("issue", "list", "--state", "open", "--limit", str(LAGE_TICKET_LIMIT),
                                  "--json", "number,title,labels,parent,subIssuesSummary,blockedBy")
            _form(isinstance(liste, list), "`gh issue list` lieferte keine Liste")
            for t in liste:
                _eintrag(t, "Listeneintrag", False)
                _form(t.get("parent") is None or isinstance(t["parent"], dict), "parent ist kein Objekt")
                _summe(t.get("subIssuesSummary"))
            if len(liste) >= LAGE_TICKET_LIMIT:
                print("WARNUNG: `gh issue list` lieferte genau %d Tickets (LAGE_TICKET_LIMIT) - die Liste kann "
                      "abgeschnitten sein." % LAGE_TICKET_LIMIT, file=sys.stderr)
            ausgabe = [_wurzel_zeile(t) for t in liste if not t.get("parent")]
            ausgabe.append(_lage_zaehlung(liste))
        elif getattr(args, "angebote", False):
            nr = nr_pruefen(args.nr)
            spur = getattr(args, "spur", None)
            eintraege = []
            _lage_baum_gesammelt(nr, eintraege, spur=spur)
            if spur:
                spur("Worktree-Basis aufloesen")
            basis_pfad = Path(getattr(args, "worktrees_dir", None) or os.environ.get("KS_TICKET_WORKTREES")
                              or _standard_ort("STANDARD_BASIS")).resolve()
            ausfaelle, dauerhaft = [], {}
            angebote = _angebote_sammeln(eintraege, basis_pfad, spur=spur,
                                         allein=bool(getattr(args, "worktrees_dir", None)), ausfaelle=ausfaelle,
                                         dauerhaft=dauerhaft)
            angebote, gp_fehler = _angebote_gegenprobe(nr, angebote, spur=spur)
            angebote, orca_fehler = _angebote_orca_zustand(nr, angebote, spur=spur)
            gp_fehler = gp_fehler + orca_fehler
            if spur:
                spur("Merk-Pfad bestimmen")
            merk = _angebote_merk_pfad(nr)
            finger = _angebote_fingerabdruck(nr, angebote, dauerhaft)
            if spur:
                spur("Merk-Datei lesen")
            voruebergehend = [n for n, _ in ausfaelle if n not in dauerhaft]
            if gp_fehler or voruebergehend:                # nichts merken: der naechste Weckruf versucht es neu
                neu = _angebote_gemerkt(merk) != finger
                if spur:
                    spur("Angebote und Gegenprobe-Fehler ausgeben")
                zeilen = gp_fehler + ([_angebote_text(angebote)] if angebote and neu else [])
                if zeilen:                                 # Ausfaelle stehen schon auf stderr
                    print("\n".join(zeilen))
                return 0
            if _angebote_gemerkt(merk) == finger:
                return 0                                   # derselbe Stand: keine Ausgabe
            nachmerken = getattr(args, "nachmerken", None)
            if not angebote:                               # leerer Stand wird gemerkt (sonst bliebe ein spaeter
                if spur:
                    spur("Leeren Stand merken")
                _angebote_merken_laut(merk, finger)        # wiederkehrendes Angebot stumm), ohne Ausgabe
                return 0
            if isinstance(nachmerken, list):               # Hook-Weg: der Aufrufer merkt nach der echten Ausgabe
                if spur:
                    spur("Merken nach Ausgabe vormerken")
                # Der vorgemerkte Aufruf laeuft nach der End-Zeile; dort keine neue Schritt-Zeile schreiben.
                nachmerken.append(lambda: _angebote_merken_laut(merk, finger))
                if spur:
                    spur("Angebote ausgeben")
                print(_angebote_text(angebote))
                return 0
            if spur:
                spur("Angebote ausgeben")
            print(_angebote_text(angebote))
            if spur:
                spur("Ausgabe leeren")
            sys.stdout.flush()                             # erst gemerkt, wenn die Ausgabe wirklich draussen ist
            if spur:
                spur("Angebote merken")
            _angebote_merken_laut(merk, finger)
            return 0
        else:
            nr = nr_pruefen(args.nr)
            ausgabe, tiefe = _lage_baum(nr)
            ausgabe.append("Tiefe: %d Ebene%s." % (tiefe, "" if tiefe == 1 else "n"))
    except SystemExit as exc:
        print(exc.code if isinstance(exc.code, str) else "ABBRUCH: lage (Exit %s)" % exc.code, file=sys.stderr)
        return 2
    print("\n".join(ausgabe))
    return 0


# --- wieder: Wiedereinstieg in einen Ticket-Ordner (W-WIEDEREINSTIEG-1 E1) ----------------------------------
# Grenzen (Quelle: Plan BAUPLAN_SYS-DELEGATOR-START-01_W-WIEDEREINSTIEG-1.md B8):
# - gh-Abfrage in `--kurz`: 8 s. Quelle: doppelter Hoechstwert des Bausteins (`gh issue view --json comments`
#   2,0-4,0 s, Messung 2026-11-02). #5423: Gesamtfrist fuer REST-Text und alle Kommentarseiten,
#   hoechstens halte_tafel.LESE_PARALLEL gh je Python-Prozess, auch samt paralleler Tafel-Lesung.
#   Folge: Zeile "Ticket nicht lesbar", Rolle und Ordner kommen trotzdem; keine Erhoehung
#   oder Teilstaende; nur die letzte Seite darf bei neuerem Kopf einmal nachgelesen werden.
# - Kommentare seit der Notiz: 5. Quelle: Messung an 60 offenen Tickets, 59 liegen bei hoechstens 5. Folge:
#   darueber nur die Anzahl und der Befehl zum Nachlesen.
# - Text: 9000 Zeichen. Quelle: Claude-Doku, ab 10 000 nur Vorschau. Folge: sichtbar gekuerzt mit Befehl.
WIEDER_GH_ZEIT = 8
WIEDER_KOMMENTARE_MAX = 5
WIEDER_TEXT_MAX = 9000
_STAND_ZEILE = re.compile(r"^(##\s*|\*\*)?Stand\b")
_STAND_ABSCHNITT = re.compile(r"^##\s*Stand\b", re.IGNORECASE)


def _erste_zeile(text):
    return (text or "").replace("\r\n", "\n").strip().split("\n")[0].strip()


def _stand_ohne_bilanz(body):
    """Text eines Stand-Kommentars fuer die Anzeige: statt der Bilanz eine Hinweis-Zeile (#6418 AB-1)."""
    rest, bilanz = wartet_marke.bilanz_abtrennen((body or "").replace("\r\n", "\n"))
    if bilanz is not None:
        rest = rest.rstrip() + "\nVolle Bilanz: im Kommentar am Ticket."
    return rest.strip()


def _ticket_nr_aus_ordner(cwd):
    """Ticket-Nummer aus dem Ordnerpfad (eine Quelle: set_schalter.ticket_kennung_aus_cwd), sonst None."""
    import set_schalter
    kennung = set_schalter.ticket_kennung_aus_cwd(cwd)
    return kennung[len("ticket-"):] if kennung else None


def _wieder_git(wo, *args):
    """Git lesend an der Systemgrenze: Ausgabe oder None bei jedem Fehler (nie ein Wurf)."""
    try:
        p = subprocess.run(["git", *args], cwd=str(wo), capture_output=True, text=True,
                           encoding="utf-8", stdin=subprocess.DEVNULL, check=False,
                           env=git_lesen.lese_umgebung(), **verborgen_kwargs())   # keine eigene Grenze (Plan B8)
    except (OSError, subprocess.SubprocessError):
        return None
    return p.stdout if p.returncode == 0 else None


def _rolle_lesen(wurzel):
    """Rolle aus dem Abschnitt `## Rolle` der Auftragsdatei: 'manager'|'planer'|'ticket' oder None (nicht
    eingetragen). Es wird nie eine Rolle geraten."""
    try:
        text = (wurzel / AUFTRAG).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    return rolle_aus_auftragstext(text)


def _rolle_veraltet(wurzel):
    """Gemeinsame Meldezeile statt Nachtrag-Hinweis fuer eine veraltete Rollen-Zeile."""
    datei = wurzel / AUFTRAG
    try:
        alt = rolle_veraltet_aus_auftragstext(datei.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        return None
    return veraltet_zeile(*alt, datei) if alt else None


def _wieder_ticket_lesen(nr, kurz):
    """Vollstaendige REST-Lesung mit Node-IDs fuer die Historie; None heisst nicht lesbar."""
    daten, grund = halte_tafel.ticket_mit_kommentaren_lesen(
        nr, zeit=WIEDER_GH_ZEIT if kurz else GH_ZEITLIMIT)
    if grund is not None:
        text = re.sub(r"^ABBRUCH:\s*", "", grund).replace(" Nichts angelegt.", "").strip()
        grund = (halte_tafel.GhGrund(text, grund.art)  # die Art bleibt fuer die Tafel-Zeile
                 if isinstance(grund, halte_tafel.GhGrund) else text)
    return daten, grund


def _stand_aus_text(body):
    """Abschnitt `## Stand` im Ticket-Text (bis zur naechsten `##`-Ueberschrift) oder None."""
    zeilen = (body or "").replace("\r\n", "\n").split("\n")
    start = next((i for i, z in enumerate(zeilen) if _STAND_ABSCHNITT.match(z.strip())), None)
    if start is None:
        return None
    ende = next((i for i in range(start + 1, len(zeilen)) if zeilen[i].lstrip().startswith("## ")), len(zeilen))
    return "\n".join(zeilen[start + 1:ende]).strip() or None


def _verfasser(k):
    a = k.get("author")
    return (a.get("login") if isinstance(a, dict) else None) or "?"


def _kommentar_zeile(k):
    return "%s · %s · %s" % (_verfasser(k), str(k.get("createdAt") or "?")[:10], _erste_zeile(k.get("body")))


def _epoche(iso):
    from datetime import datetime
    try:
        return datetime.fromisoformat(str(iso).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _wieder_ordner_zeile(wurzel):
    """`Ordner: <n> Dateien geaendert · <n> Commits vor origin/main · <n> hinter`. Kein fetch: die Zahl
    "hinter" ist so alt wie der letzte Abruf."""
    status = _wieder_git(wurzel, "status", "--porcelain")
    zahlen = _wieder_git(wurzel, "rev-list", "--left-right", "--count", "origin/main...HEAD")
    dateien = "nicht lesbar" if status is None else str(len([z for z in status.splitlines() if z.strip()]))
    vor = hinter = "nicht lesbar"
    teile = (zahlen or "").split()
    if len(teile) == 2 and all(t.isdigit() for t in teile):
        hinter, vor = teile
    return "Ordner: %s Dateien geändert · %s Commits vor origin/main · %s hinter" % (dateien, vor, hinter)


def _commits_nach(wurzel, epoche):
    """Zahl der Commits in origin/main..HEAD mit Committer-Datum nach <epoche>; None, wenn Git nichts liefert."""
    roh = _wieder_git(wurzel, "log", "origin/main..HEAD", "--format=%ct")
    if roh is None:
        return None
    return sum(1 for z in roh.split() if z.isdigit() and int(z) > epoche)


# W3: 1,5 s = 1,9 s Haken-Rest minus 0,4 s Reserve (W3-Plan E3,
# wieder_melder.py). Folge: alle Pläne bleiben sichtbar, spätere Zählungen entfallen.
PLAN_ZAEHL_BUDGET = 1.5
# Windows: 32767 Zeichen pro Kommandozeile, 30000 für Pfade lässt Reserve.
# Folge bei Überschreiten: keine Zahl, statt still abgeschnittener Pfadmenge.
PLAN_PFAD_ZEICHEN = 30000


def _alter_git(wurzel, *args, eingabe=None, deadline=None):
    """Git-Systemgrenze; Fehler werden vom Zeilen-Leser laut dargestellt, nie als Null."""
    import time
    rest = None if deadline is None else deadline - time.monotonic()
    if rest is not None and rest <= 0:
        raise TimeoutError("Zeitbudget im Start-Haken")
    try:
        kw = {"input": eingabe} if eingabe is not None else {"stdin": subprocess.DEVNULL}
        p = subprocess.run(["git", *args], cwd=str(wurzel), capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=rest,
                           check=False, **kw, **verborgen_kwargs())
    except subprocess.TimeoutExpired as exc:
        raise TimeoutError("Zeitbudget im Start-Haken") from exc
    except OSError as exc:
        raise ValueError(f"Git nicht lesbar: {exc}") from exc
    if p.returncode != 0:
        raise ValueError(p.stderr.strip())
    return p.stdout


def _plaene_des_tickets(wurzel, nr):
    """Versionierte aktive und archivierte Pläne; dieselbe Ticket-Lesung wie die Planform."""
    import gate_vorflug
    # git grep: Exit 1 bedeutet keine Treffer, kein Git-Ausfall.
    # -z liefert echte Dateinamen statt core.quotePath-Anzeigetext: Umlaute
    # dürfen weder verloren gehen noch als Git-Escape-Sequenzen gelesen werden.
    p = subprocess.run(["git", "grep", "-z", "-l", "-F", "**Ticket:**", "--",
                        wurzeln.REL_VORHABEN, ARCHIV_VORHABEN_REL], cwd=str(wurzel),
                       capture_output=True, text=True, encoding="utf-8",
                       stdin=subprocess.DEVNULL, check=False, **verborgen_kwargs())
    if p.returncode not in (0, 1):
        raise ValueError(p.stderr.strip())
    plaene = {}
    for pfad in p.stdout.split("\0"):
        if not Path(pfad).name.startswith("BAUPLAN_") or not pfad.endswith(".md"):
            continue
        text = (Path(wurzel) / pfad).read_text(encoding="utf-8")
        if int(nr) in gate_vorflug.ticket_nummern(text):
            plaene[pfad] = text
    return plaene


def _genannte_dateien(text):
    """Nur explizite Repo-Pfade, keine blanken Dateinamen oder erratenen Fundstellen."""
    muster = r"(?:scripts|tests|regeln|docs|\.github|\.claude|\.opencode|agents)/[\w./-]+\.(?:py|md|yml|yaml|json|txt|sh)\b|\bAGENTS\.md\b"
    return sorted(set(re.findall(muster, text)))


def _commits_seit_stand(wurzel, code, dateien, nummern, deadline=None):
    """N fremd, E eigene, M ungelandet; neue Dateien zählen ab Code-Stand mit."""
    try:
        _alter_git(wurzel, "cat-file", "-e", f"{code}^{{commit}}", deadline=deadline)
    except ValueError as exc:
        raise ValueError("Code-Stand nicht auflösbar") from exc
    _alter_git(wurzel, "rev-parse", "--verify", "origin/main", deadline=deadline)
    if sum(len(p) + 3 for p in dateien) > PLAN_PFAD_ZEICHEN:
        raise ValueError("zu viele genannte Dateien (30000 Zeichen Pfadbudget)")
    abfragen = [f"{ref}:{pfad}" for pfad in dateien for ref in (code, "origin/main")]
    if abfragen:
        roh = _alter_git(wurzel, "cat-file", "--batch-check", eingabe="\n".join(abfragen) + "\n",
                         deadline=deadline).splitlines()
        if len(roh) != len(abfragen):
            raise ValueError("Git lieferte unvollständige Pfadprüfung")
        fund = [p for i, p in enumerate(dateien)
                if not (roh[2*i].endswith(" missing") and roh[2*i+1].endswith(" missing"))]
    else:
        fund = []
    if not fund:
        # Ohne Pathspec würde Git ALLE Dateien zählen; leere Menge ist tatsächlich Null.
        return 0, 0, 0, 0, len(dateien)
    basis = ["rev-list", "--count"]
    gesamt = int(_alter_git(wurzel, *basis, f"{code}..origin/main", "--", *fund, deadline=deadline).strip())
    grep = [f"--grep=#{n}([^0-9]|$)" for n in nummern]
    n = int(_alter_git(wurzel, *basis, "--extended-regexp", "--invert-grep", *grep,
                       f"{code}..origin/main", "--", *fund, deadline=deadline).strip())
    m = int(_alter_git(wurzel, *basis, "HEAD", "^origin/main", f"^{code}", "--", *fund,
                       deadline=deadline).strip())
    return n, gesamt - n, m, len(fund), len(dateien) - len(fund)


def _plan_alter_zeilen(wurzel, nr, daten, kurz):
    import time

    import gate_vorflug
    try:
        plaene = _plaene_des_tickets(wurzel, nr)
    except (OSError, ValueError) as exc:
        return [f"Pläne nicht lesbar: {exc}"]
    if not plaene:
        return []
    abruf = "ohne Abruf"
    if not kurz:
        # Wert 60 s aus GH_ZEITLIMIT: vorhandene Netzgrenze, W3-Plan E3.
        # Bei Fehler/Timeout laut weiter gegen den letzten origin/main-Stand zählen.
        try:
            p = subprocess.run(["git", "fetch", "origin", "main"], cwd=str(wurzel),
                               capture_output=True, text=True, encoding="utf-8",
                               stdin=subprocess.DEVNULL, timeout=GH_ZEITLIMIT, check=False,
                               **verborgen_kwargs())
            abruf = "abgerufen" if p.returncode == 0 else f"Abruf fehlgeschlagen ({p.stderr.strip()}), gezählt gegen den letzten Stand"
        except (OSError, subprocess.TimeoutExpired) as exc:
            abruf = f"Abruf fehlgeschlagen ({exc}), gezählt gegen den letzten Stand (Netzgrenze {GH_ZEITLIMIT} s)"
    spitze = _wieder_git(wurzel, "log", "-1", "--abbrev=9", "--format=%h vom %cs", "origin/main")
    referenz = f"origin/main {spitze.strip() if spitze is not None else 'nicht lesbar'}, {abruf}"
    zustaende = _zustand_lesen(daten["comments"]) if daten is not None else {}
    deadline = time.monotonic() + PLAN_ZAEHL_BUDGET if kurz else None
    zeilen = []
    for pfad, text in plaene.items():
        kopf = next((z for z in text.splitlines() if z.startswith("**Stand:**")), "")
        datum = re.search(r"\*\*Stand:\*\*\s*(\d{4}-\d{2}-\d{2})", kopf)
        code = re.search(r"\*\*Code-Stand:\*\*\s*`?([0-9a-f]{7,40})\b", kopf)
        name = Path(pfad).name
        zeile = f"Plan: {name} · entstanden {datum[1] if datum else 'nicht angegeben'}"
        zeile += f" auf Code-Stand {code[1] if code else 'nicht angegeben'}"
        zustand = zustaende.get(name, "nicht gesetzt") if daten is not None else "nicht lesbar (Ticket-Abruf fehlgeschlagen)"
        zeile += f" · Zustand (Ticket): {zustand} · "
        if not code:
            zeile += "Gültigkeit ungeprüft (kein Code-Stand im Kopf)"
        else:
            try:
                dateien = [p for p in _genannte_dateien(text) if p != pfad]
                n, e, m, gefunden, fehlt = _commits_seit_stand(
                    wurzel, code[1], dateien, gate_vorflug.ticket_nummern(text), deadline)
                zeile += (f"{n} fremde Commits an den genannten Dateien seither auf origin/main "
                          f"(eigene Bau-Commits nicht gezählt: {e}); {m} weitere nur im eigenen Zweig "
                          f"(noch nicht gelandet). {gefunden} genannte Dateien erkannt; "
                          f"{fehlt} genannte Pfade ohne Fundstelle. Commits ohne Ticketnummer zählen als fremd")
            except TimeoutError:
                zeile += "Zählung ausgelassen (Zeitbudget im Start-Haken; wieder ohne --kurz zählt alle)"
            except ValueError as exc:
                zeile += f"Zählung nicht möglich: {exc}"
        zeile += f" ({referenz}). Hinweis, kein Gültigkeitsurteil."
        if pfad.startswith(ARCHIV_VORHABEN_REL + "/"):
            zeile += " Papier liegt im Archiv (Landen hat es als abgeschlossen verschoben)."
        zeilen.append(zeile)
    return zeilen


def _park_lauf():
    """Park-Wiedervorlage als eigener Prozess: (Text, None) oder (None, Grund). Zusatz, nie Voraussetzung."""
    skript = SKRIPTE / "park_wiedervorlage.py"
    if not skript.is_file():
        return None, "scripts/park_wiedervorlage.py fehlt"
    try:
        p = subprocess.run([sys.executable, str(skript), "--github"], capture_output=True, text=True,
                           encoding="utf-8", cwd=str(SKRIPTE.parent))   # keine eigene Grenze (Plan B8)
    except OSError as exc:
        return None, str(exc)
    if p.returncode != 0:
        return None, ((p.stderr or p.stdout).strip().splitlines() or ["Exit %s" % p.returncode])[0]
    return p.stdout.strip(), None


def _lage_text(nr, angebote=False, nachmerken=None, spur=None):
    """`lage` (nr None = alle Wurzel-Tickets) in-process, ausgegeben wird erst am Ende: (Text, None) oder (None, Grund).
    `angebote=True` ruft `lage <nr> --angebote` (SYS-ANGEBOT-01 E3): Text ist dann leer, wenn nichts faellig ist.
    `nachmerken` (Liste, nur mit angebote): statt sofort zu merken, legt `lage` einen Aufruf hinein, den der
    Aufrufer erst nach der echten Ausgabe ausfuehrt. `spur` ist ein optionaler Schritt-Callback fuer Angebote;
    ohne ihn bleiben Kommandozeile und Ausgabe unveraendert."""
    import contextlib
    import io
    aus, fehl = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(aus), contextlib.redirect_stderr(fehl):
            rc = cmd_lage(argparse.Namespace(nr=nr, angebote=angebote, nachmerken=nachmerken, spur=spur))
    except SystemExit as exc:
        return None, str(exc.code)
    if rc != 0:
        return None, (fehl.getvalue().strip().splitlines() or ["Exit %s" % rc])[0]
    warnungen = fehl.getvalue().strip()          # `lage` meldet Abschneiden auf stderr und endet trotzdem mit Erfolg
    text = aus.getvalue().strip()
    return (text + "\n" + warnungen if warnungen else text), None


# Hans-Punkte: Obergrenze 200 des `gh issue list --limit`. Quelle: gleicher Wert und gleiche Begruendung wie
# `park_wiedervorlage.GH_LIMIT` (gh-Standard 30 wuerde still abschneiden). Folge: wird sie erreicht, meldet
# `wieder` laut "Limit erreicht" statt einer vielleicht unvollstaendigen Liste.
HANS_PUNKTE_LIMIT = 200


def _hans_punkte():
    """Tickets mit der Marke `wartet-auf-hans`: (Text, None) oder (None, Grund)."""
    try:
        liste = json.loads(_gh("issue", "list", "--label", LABEL_HALT, "--state", "open",
                               "--limit", str(HANS_PUNKTE_LIMIT), "--json", "number,title"))
    except SystemExit as exc:
        return None, re.sub(r"^ABBRUCH:\s*", "", str(exc.code))
    except ValueError as exc:
        return None, "Antwort von gh nicht lesbar: %s" % exc
    if not isinstance(liste, list):
        return None, "Antwort von gh ist keine Liste"
    if len(liste) >= HANS_PUNKTE_LIMIT:
        return None, "Limit erreicht (%d Tickets) - Liste könnte unvollständig sein" % HANS_PUNKTE_LIMIT
    return ("; ".join("#%s %s" % (t.get("number"), t.get("title")) for t in liste if isinstance(t, dict))
            or "Nichts"), None


def _wieder_vollform(rolle, nr):
    """Zusatz ohne --kurz: Manager und Planer nur `lage <nr>` (eigener Baum); Ticket-Sitzung nichts.
    Ein Ausfall wird laut genannt, `wieder` laeuft weiter."""
    zeilen = []
    if rolle in ROLLEN_DELEGATOR:
        text, grund = _lage_text(nr)
        zeilen.append("Lage:\n%s" % text if grund is None else "Lage: nicht gelesen (%s)" % grund)
    return zeilen


# GL26: 20 s freshness (BAUCH, four times the measured 4.6-4.8 s start wave).
# Consequence: the startup line may be old; `halte_tafel.py zeigen` remains live.
WIEDER_TAFEL_FRIST = 20.0
# GL26: same 8.0 s as WIEDER_GH_ZEIT, for the WHOLE chain, not each request.
# Exhaustion means all an, never stale data. Every fetch receives only the rest.
WIEDER_TAFEL_BUDGET = 8.0
# GL26: BAUCH, 2 * measured cold gh wall time 1.56 s, rounded down.
# Consequence: after at most 3.0 s waiting, fetch live with remaining budget.
WIEDER_TAFEL_SCHLOSS = 3.0


def _wieder_tafel_lesen(kurz):
    """Single-flight table read; all network paths share one monotonic deadline."""
    if not kurz:
        return halte_tafel.tafel_lesen(GH_ZEITLIMIT)
    ende = time.monotonic() + WIEDER_TAFEL_BUDGET
    meldungen = []
    ergebnis = None

    def live():
        rest = ende - time.monotonic()
        if rest <= 0:
            return None, "Budget 8,0 s verbraucht"
        return halte_tafel.tafel_lesen(zeit=rest)

    def unter_schloss(eintraege):
        nonlocal ergebnis
        zeit = eintraege.get("zeit")
        daten = eintraege.get("daten")
        if (isinstance(zeit, (int, float)) and 0 <= time.time() - zeit < WIEDER_TAFEL_FRIST
                and isinstance(daten, dict) and isinstance(daten.get("comments"), list)):
            stand = datetime.datetime.fromtimestamp(zeit).strftime("%H:%M:%S")
            ergebnis = ({**daten, "_wieder_hinweis": "Zwischenspeicher, Stand " + stand}, None)
            return eintraege
        if eintraege:
            meldungen.append("Ablage abgelaufen oder ungueltig, live abgerufen")
        ergebnis = live()
        if ergebnis[0] is None:
            return None  # failed fetch must never overwrite the last successful entry
        return {"zeit": time.time(), "daten": ergebnis[0]}

    if os.environ.get("KS_WIEDER_OHNE_ZWISCHENSPEICHER") == "1":
        return live()
    import ablage_zustand
    wartezeit = min(WIEDER_TAFEL_SCHLOSS, max(0.0, ende - time.monotonic()))
    ablage_zustand.aendere("wieder_tafel_%s.json" % halte_tafel.tafel_nr(),
                                       unter_schloss, melder=meldungen.append, timeout=wartezeit)
    if ergebnis is None:
        if any("Schloss" in m for m in meldungen):
            meldungen.append("Schloss nach %.1f s nicht erhalten, selbst abgerufen" % wartezeit)
        ergebnis = live()
    daten, grund = ergebnis
    if meldungen:
        hinweis = "; ".join(meldungen)
        if daten is None:
            grund = halte_tafel.grund_mit_zusatz(grund, hinweis)
        else:
            daten = {**daten, "_wieder_hinweis": "; ".join(
                x for x in (daten.get("_wieder_hinweis"), hinweis) if x)}
    return daten, grund


def _tafel_lesen_parallel(kurz):
    """Tafel-Ticket in einem Thread abrufen (gleiche Zeitgrenze wie der eigene Abruf); gibt eine Funktion zurueck,
    die (daten, grund) liefert. Der Thread faengt jeden Fehler selbst: aus einem Fehler wird nie mehr als `alle an`."""
    import threading
    erg = {}

    def lauf():
        try:
            erg["wert"] = _wieder_tafel_lesen(kurz)
        except Exception as exc:                        # Systemgrenze: nie ein Traceback aus `wieder`
            erg["wert"] = (None, "%s: %s" % (type(exc).__name__, exc))
    t = threading.Thread(target=lauf, daemon=True)
    t.start()

    def hole():
        t.join()
        return erg["wert"]
    return hole


def _wieder_tafel_zeile(tafel, ticket_daten, ticket_grund):
    """Eine Zeile Halte-Tafel (SYS-HALTE-TAFEL-01 W-HT-2); eigene Zeile, wird von der Textkappung nie beruehrt."""
    tafel_daten, tafel_grund = tafel
    erg, meldungen = halte_tafel.wirksam(ticket_daten, tafel_daten, ticket_grund, tafel_grund)
    zeile = halte_tafel.tafel_zeile(erg, meldungen, tafel_daten, tafel_grund)
    hinweis = (tafel_daten or {}).get("_wieder_hinweis")
    return zeile + (" (" + hinweis + ")" if hinweis else "")


def _starter_nummer_abfragen(kennung):
    """E7.11k Rueckfall fuer Ordner ohne `Starter-Ticket:`: genau eine Abfrage `orca agent show` ueber die
    Orca-Naht (ohne Fenster, ohne Wiederholung, ohne Schreiben). (Nummer, None) oder (None, Grund).
    Die Nummer kommt aus `result.places[].worktreeId` (`<repo-id>::<pfad>`).

    Wert: STARTER_ABFRAGE_ZEIT = 1,3 s. Quelle: das Doppelte des laengsten Laufs der Messung M30a
    (2026-11-27, je 5 Laeufe an zwei Sitzungen: Median 0,46/0,55 s, Maximum 0,65 s); unter dem Rest von
    1,9 s, den die Hook-Grenze 15 s laesst (.claude/settings.json, hooks/wieder_melder.py). Konsequenz beim
    Ueberschreiten: nur die Nummer fehlt, die Zeile nennt die Zeitgrenze. Ohne die Grenze koennte die
    Abfrage den Hook ueber seine Grenze schieben, dann verwirft die App die ganze Wieder-Ausgabe."""
    import orca_ticket
    try:
        daten = orca_ticket.Naht().orca("agent", "show", "orca_session_id:" + kennung,
                                        zeit=STARTER_ABFRAGE_ZEIT)
    except orca_ticket.Abbruch as exc:      # Systemgrenze Orca: Grund nennen, `wieder` laeuft weiter
        return None, " ".join(str(exc).split())
    orte = daten.get("places") if isinstance(daten, dict) else None
    ids = [o["worktreeId"] for o in (orte if isinstance(orte, list) else [])
           if isinstance(o, dict) and isinstance(o.get("worktreeId"), str)]
    if not ids:
        return None, "Orca-Antwort ohne places[].worktreeId"
    nummern = {orca_ticket.starter_nummer(i)[0] for i in ids} - {None}
    if len(nummern) != 1:
        return None, f"nicht genau ein Ticket-Ordner in places[].worktreeId ({', '.join(ids)})"
    return nummern.pop(), None


def _wieder_starter_zeile(wurzel):
    """E7.11k: wer diesen Ordner gestartet hat. Die Id liest `nachzug._starter`, die Nummer steht in
    `Starter-Ticket:` der `Auftrag.md` - dann keine Orca-Abfrage. Nur fuer Ordner ohne brauchbare Nummer
    fragt `_starter_nummer_abfragen` Orca einmal (Zeitgrenze und ihre Folge dort)."""
    import nachzug
    kennung, grund = nachzug._starter(Path(wurzel))
    if kennung is None:
        return "Starter: nicht eingetragen" + (f" ({grund})" if grund else "")
    # `_starter` hat die Datei eben gelesen; bei Altlasten gilt wie dort die juengste Zeile.
    try:
        text = (Path(wurzel) / AUFTRAG).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:    # Systemgrenze Platte: nur diese Zeile faellt aus
        return f"Starter: nicht lesbar ({AUFTRAG}: {exc})"
    zeilen = [z for z in text.splitlines() if z.startswith(STARTER_TICKET_PRAEFIX)]
    muster = re.escape(STARTER_TICKET_PRAEFIX) + r" #([0-9]+)\s*"
    treffer = re.fullmatch(muster, zeilen[-1]) if zeilen else None
    nummer, grund = (treffer.group(1), None) if treffer else _starter_nummer_abfragen(kennung)
    if nummer is None:
        return f"Starter: orca_session_id:{kennung} (Nummer nicht bestimmbar: {grund})"
    return f"Starter: #{nummer} (orca_session_id:{kennung})"


# ---- #5615 (KO-3): Ereignisse der Vorfahren in `wieder` -------------------------------------------------
# Wert 4 s: Quelle Auftrag #5615 (Messung der Abfrage 1,4-1,7 s). Grenze je Seite; bei `--kurz` 4 s
# insgesamt, weil der SessionStart-Hook nach 15 s hart abbricht und dann der ganze Text fehlt.
# Folge: "Eltern-Ereignisse nicht lesbar (Zeit)" mit Nachlese-Befehl, gelesene Seiten bleiben sichtbar.
WIEDER_EREIGNIS_ZEIT = 4
# Wert 100 Zeichen: Quelle herzschlag.VORSCHAU_ZEICHEN. Folge: Zitat sichtbar mit "…" gekuerzt.
WIEDER_EREIGNIS_ZITAT = 100
def _wieder_eltern_abfrage(mit_planer):
    """Eine Abfrage: Eltern-Kette bis VORFAHREN_MAX (8) samt Kommentaren, Planer-Ticket als zweiter Zweig."""
    import ereignis
    felder = ereignis.GRAPHQL_KOMMENTARE % ""
    kette = "parent{number}"                       # eine Ebene mehr nur zum Erkennen von "zu tief"
    for _ in range(ereignis.VORFAHREN_MAX):
        kette = "parent{number repository{nameWithOwner} %s %s}" % (felder, kette)
    planer = " planer: issue(number:$planer){number %s}" % felder if mit_planer else ""
    return ("query($owner:String!,$name:String!,$nr:Int!%s){repository(owner:$owner,name:$name)"
            "{eigen: issue(number:$nr){%s}%s}}" % (",$planer:Int!" if mit_planer else "", kette, planer))


def _wieder_ordner_start(wurzel):
    """Anlagezeit des Ticket-Ordners, sonst None: der fruehere Wert aus aeltestem HEAD-Reflog-Eintrag
    und Aenderungszeit der `.git`-Datei des Worktrees (git schreibt sie beim Anlegen).

    Allein reicht der Reflog nicht: `git gc` loescht Eintraege nach 90 Tagen (git-Vorgabe
    gc.reflogExpire). Ist `.git` ein Ordner, zaehlt nur der Reflog."""
    reflog = _wieder_git(wurzel, "reflog", "show", "--date=unix", "--format=%gd", "HEAD")
    stempel = re.findall(r"@\{([0-9]+)\}", reflog or "")
    zeiten = [int(stempel[-1])] if stempel else []      # letzte Zeile = aeltester Eintrag
    marke = Path(wurzel) / ".git"
    if marke.is_file():
        zeiten.append(int(marke.stat().st_mtime))
    return min(zeiten, default=None)


def _wieder_eltern_holen(erg, nr, planer, wurzel, kurz, ende):
    """Fuellt `erg` Seite um Seite, damit bei Abbruch das Gelesene erhalten bleibt."""
    owner, name = TICKET_REPO.split("/")
    kopf = ["api", "graphql", "-f", "owner=" + owner, "-f", "name=" + name]

    def frage(args):
        zeit = ende - time.monotonic() if kurz else WIEDER_EREIGNIS_ZEIT
        if zeit <= 0:
            raise RuntimeError("Zeit")
        roh, grund = halte_tafel._gh([*kopf, *args], zeit)
        if roh is None:
            raise RuntimeError("Zeit" if grund == halte_tafel._GH_ZEITUEBERSCHREITUNG % zeit else grund)
        antwort = json.loads(roh)
        if antwort.get("errors"):
            raise RuntimeError("GraphQL-Fehler")
        return antwort["data"]["repository"]

    import ereignis

    def ablegen(issue):
        komm, cursor = ereignis.graphql_seite(issue)
        erg["ebenen"][str(issue["number"])] = {"komm": komm, "cursor": cursor}

    args = ["-F", "nr=%s" % nr]
    repo, grund = None, None
    if planer:
        try:
            repo = frage([*args, "-F", "planer=%s" % planer, "-f", "query=" + _wieder_eltern_abfrage(True)])
            if repo.get("planer") is None:
                erg["planer_fehler"] = "nicht vorhanden"
        except RuntimeError as exc:
            # Ein unlesbares Planer-Ticket darf die Vorfahren nicht mitreissen: zweite Abfrage ohne
            # diesen Zweig (bei `--kurz` im selben Zeitrest `ende`).
            grund = " ".join(str(exc).split())
    if repo is None:
        repo = frage([*args, "-f", "query=" + _wieder_eltern_abfrage(False)])
        erg["planer_fehler"] = grund      # nur wenn es ohne den Planer-Zweig ging
    eltern, gesehen = repo["eigen"]["parent"], {str(nr)}
    # Ordner-Start und Planer-Zweig VOR der Kette sichern: ein Kettenfehler darf weder alte
    # Ereignisse als neu zeigen noch den Planer-Zweig verlieren.
    planer_issue = repo.get("planer") if planer else None
    if eltern is not None or planer_issue is not None:
        erg["start"] = _wieder_ordner_start(wurzel)          # ohne Ereignis-Quelle kein Git-Aufruf
    if planer_issue is not None:
        ablegen(planer_issue)
        erg["planer"] = planer
    while eltern is not None:
        nummer = str(eltern["number"])
        if nummer in gesehen or len(erg["kette"]) >= ereignis.VORFAHREN_MAX:
            raise RuntimeError("Eltern-Kette: Kreis oder tiefer als %d" % ereignis.VORFAHREN_MAX)
        if eltern["repository"]["nameWithOwner"].casefold() != TICKET_REPO.casefold():
            raise RuntimeError("Vorfahre in fremdem Repository")
        gesehen.add(nummer)
        erg["kette"].append(nummer)
        ablegen(eltern)
        eltern = eltern["parent"]
    start = erg["start"]
    for nummer, ebene in erg["ebenen"].items():
        while ebene["cursor"] is not None:
            aelteste = min((_epoche(k["created_at"]) for k in ebene["komm"]), default=None)
            if start is not None and aelteste is not None and aelteste < start:
                break
            seite = frage(["-F", "nr=%s" % nummer, "-f", "cursor=" + ebene["cursor"], "-f",
                           "query=" + ereignis.graphql_seiten_abfrage(True)])
            komm, cursor = ereignis.graphql_seite(seite["issue"])
            ebene["komm"], ebene["cursor"] = komm + ebene["komm"], cursor


def _wieder_ereignisse_beginnen(nr, wurzel, kurz):
    """Liest `Planer:`/`Starter-Ticket:` und den Ordner-Start, holt die Vorfahren in einem Thread.
    Gibt eine Funktion zurueck, die zum heutigen Ziel dieses Tickets (None: nicht lesbar)
    (Zeilen, Ereignis-Stellen) liefert; nie ein Wurf."""
    import threading
    hinweise, planer, starter = [], None, None
    try:
        import nachzug
        auftrag = (Path(wurzel) / AUFTRAG).read_text(encoding="utf-8")
        planer, grund = nachzug.planer_lesen(nachzug._steuertext(auftrag))
        if grund:
            hinweise.append("Planer-Zeile nicht nutzbar: %s" % grund)
        zeilen = [z for z in auftrag.splitlines() if z.startswith(STARTER_TICKET_PRAEFIX)]
        treffer = re.fullmatch(re.escape(STARTER_TICKET_PRAEFIX) + r" #([0-9]+)\s*", zeilen[-1]) if zeilen else None
        starter = treffer.group(1) if treffer else None
    except FileNotFoundError:
        pass
    except (OSError, UnicodeDecodeError) as exc:       # Systemgrenze Platte
        hinweise.append("Planer-Zeile nicht lesbar (%s)" % type(exc).__name__)
    if planer == str(nr):
        planer = None
    erg = {"kette": [], "ebenen": {}, "planer": None, "planer_fehler": None, "fehler": None,
           "start": None, "planer_ticket": planer}
    ende = time.monotonic() + WIEDER_EREIGNIS_ZEIT

    def lauf():
        try:
            _wieder_eltern_holen(erg, nr, planer, wurzel, kurz, ende)
        except RuntimeError as exc:
            erg["fehler"] = " ".join(str(exc).split())
        except Exception as exc:                        # Systemgrenze: nie ein Traceback aus `wieder`
            erg["fehler"] = "%s: %s" % (type(exc).__name__, exc)

    faden = threading.Thread(target=lauf, daemon=True)
    faden.start()

    def hole(ziel):
        faden.join(max(0.0, ende - time.monotonic()) if kurz else None)
        if faden.is_alive():
            erg["fehler"] = "Zeit"
        try:
            zeilen, stellen = _wieder_ereignis_zeilen(str(nr), erg, erg["start"], ziel)
        except Exception as exc:                        # Systemgrenze: nur dieser Block faellt aus
            zeilen, stellen = ["Eltern-Ereignisse nicht lesbar (%s: %s): %s"
                               % (type(exc).__name__, exc, _wieder_nachlesen(nr, erg))], []
        eltern = erg["kette"][0] if erg["kette"] else None
        if starter and eltern and starter != eltern:
            hinweise.append("Starter-Ticket #%s weicht vom GitHub-Eltern #%s ab" % (starter, eltern))
        return zeilen + hinweise, stellen
    return hole


def _wieder_nachlesen(nr, erg):
    """Befehle zum Nachlesen; das Planer-Ticket eigens, wenn es kein gelesener Vorfahr ist."""
    befehle = "python scripts/ereignis.py lesen --vorfahren %s" % nr
    planer = erg["planer_ticket"]
    if planer and planer not in erg["kette"]:
        befehle += "; python scripts/ereignis.py lesen %s" % planer
    return befehle


def _wieder_abgleiche(vorfahr, komm, events):
    """(zaehlende Abgleiche, Ausfallgruende, nicht zaehlende "treu") aus derselben Ableitung wie `stand`."""
    import ereignis
    erstfassungen = {k["id"]: ereignis.graphql_erstfassung(k) for k in komm if k["updated_at"] != k["created_at"]}
    laeufe, ausfaelle, entwertet = {}, {}, set()
    # Ein Formfehler nimmt nur den betroffenen Kommentar aus, nie den ganzen Block.
    ereignis.stand_ableiten(vorfahr, komm, events, [], erstfassungen, laeufe=laeufe, ausfaelle=ausfaelle,
                            entwertet=entwertet, trotz_formfehler=True)
    return laeufe, ausfaelle, entwertet


def _wieder_abgleich_teil(abgleiche, nummer, nr, ziel):
    """Je Gegenstand das zaehlende Urteil; ein spaeter ausgefallener Lauf steht dabei."""
    import ereignis
    laeufe, ausfaelle, entwertet = abgleiche
    teile = []
    for gegenstand in ("Kind #%s" % nr, "Lesart"):
        key = (nummer, gegenstand)
        if key in laeufe:
            wert = laeufe[key][1]["Urteil"]
            if gegenstand != "Lesart":                  # die Lesart hat kein Ziel, das sich aendern kann
                gilt_noch, hinweis = ereignis.kind_urteil_gilt(
                    laeufe[key][1], ausfaelle.get(key), key in entwertet, ziel)
                if not gilt_noch:
                    wert = "ungeprüft"
                elif hinweis:
                    wert += " (%s)" % hinweis
            if key in ausfaelle and key not in entwertet:
                wert += " (neuer Lauf nicht gelaufen)"
        elif key in entwertet:
            wert = "ungeprüft"
        elif key in ausfaelle:
            wert = "nicht gelaufen"
        else:
            continue
        teile.append("%s %s" % (gegenstand, wert))
    return "Abgleich: " + (", ".join(teile) or "keiner")


def _wieder_ereignis_zeilen(nr, erg, start, ziel):
    """(Zeilen, [(Index, Anlagezeit, Vorfahr, Zahl der Warnungen)] der kappbaren Ereignis-Zeilen)."""
    import ereignis
    zeilen, stellen = [], []
    vorfahren = list(erg["kette"])
    if erg["planer"] and erg["planer"] not in vorfahren:
        vorfahren.append(erg["planer"])
    for vorfahr in vorfahren:
        ebene = erg["ebenen"].get(vorfahr)
        if ebene is None:
            continue
        komm = sorted(ebene["komm"], key=lambda k: (k["created_at"], k["id"]))
        je_id = {k["id"]: k for k in komm}
        events = ereignis.ereignisse_lesen(vorfahr, komm, erstfassung=ereignis.graphql_erstfassung)
        abgleiche = _wieder_abgleiche(vorfahr, komm, events)
        befehl = "python scripts/ereignis.py lesen %s" % vorfahr
        neu, alt, kaputt, altform, warnungen = [], 0, 0, 0, 0
        for ev in events:
            kaputt += not ev["gueltig"]
            # Warnungen zaehlen zuerst als verdeckt; eine gezeigte Zeile traegt ihre eigenen selbst.
            warnungen += len(ev["warnungen"])
            quelle = ev if ev["gueltig"] else ev["massgebliche_erstfassung"]
            if quelle is None:
                continue
            if quelle["altform"]:                       # ohne `Gilt für`: zaehlen statt raten
                altform += 1
                continue
            gilt = quelle["felder"]["Gilt für"]
            if gilt != "Vorhaben" and "#%s" % nr not in re.findall(r"#[0-9]+", gilt):
                continue
            k = je_id[ev["kommentar"]]
            if start is not None and _epoche(k["created_at"]) < start:
                alt += 1
                continue
            zitat = " ".join(quelle["felder"]["Hans (wörtlich)"].split())
            if len(zitat) > WIEDER_EREIGNIS_ZITAT:
                zitat = zitat[:WIEDER_EREIGNIS_ZITAT] + "…"
            teile = ["- E%d" % ev["nummer"], k["created_at"][:10], quelle["gewicht"], "„%s“" % zitat, k["url"]]
            if not ev["gueltig"]:
                teile.append("bearbeitet, gezeigt ist die Erstfassung")
            if ev["ersetzt_durch"]:
                teile.append("ersetzt durch E%d" % ev["ersetzt_durch"])
            teile.append(_wieder_abgleich_teil(abgleiche, ev["nummer"], nr, ziel))
            for warnung in ev["warnungen"]:
                # Bei ungelesenen Seiten ist "nicht auffindbar" kein Beleg fuer eine Loeschung.
                if ebene["cursor"] is not None:
                    warnung = warnung.replace("nicht auffindbar (gelöscht oder bearbeitet)",
                                              "nicht unter den gelesenen Kommentaren (ältere nicht gelesen)")
                teile.append("⚠ " + warnung)
            warnungen -= len(ev["warnungen"])
            neu.append((" · ".join(teile), k["created_at"], len(ev["warnungen"])))
        ungelesen = ebene["cursor"] is not None              # aeltere Seiten nie still
        if not (neu or alt or kaputt or altform or ungelesen or warnungen):
            continue
        zeilen.append("Entscheidungen am Vorhaben #%s:" % vorfahr)
        for text, angelegt, zahl in neu:
            stellen.append((len(zeilen), angelegt, vorfahr, zahl))
            zeilen.append(text)
        if alt:
            zeilen.append("%s%d ältere Ereignisse: %s"
                          % ("mindestens " if ebene["cursor"] is not None else "", alt, befehl))
        if ungelesen:
            # Die Doppel-Pruefung des Lesers braucht den frueheren Kommentar.
            zeilen.append("ältere Kommentare nicht durchsucht, doppelte Nummern nicht geprüft: %s" % befehl)
        if kaputt:
            zeilen.append("%d ungültige oder unbestimmbare Ereignisse: %s" % (kaputt, befehl))
        if altform:
            zeilen.append("%d Altform-Entscheidungen ohne Gilt für: %s" % (altform, befehl))
        if warnungen:
            zeilen.append("%d Warnungen an nicht gezeigten Ereignissen: %s" % (warnungen, befehl))
    if zeilen and start is None:
        zeilen.append("Start dieses Ordners nicht bestimmbar: alle gelesenen Ereignisse gelten als neu.")
    if erg["planer_fehler"]:
        zeilen.append("Planer-Ticket #%s nicht lesbar (%s): python scripts/ereignis.py lesen %s"
                      % (erg["planer_ticket"], erg["planer_fehler"], erg["planer_ticket"]))
    if erg["fehler"]:
        zeilen.append("Eltern-Ereignisse nicht lesbar (%s): %s%s"
                      % (erg["fehler"], _wieder_nachlesen(nr, erg),
                         " - Rest ungelesen" if erg["ebenen"] else ""))
    return zeilen, stellen


def _wieder_ereignisse_kappen(zeilen, stellen):
    """Laesst Ereignis-Zeilen vom aeltesten her fallen, bis WIEDER_TEXT_MAX haelt; Restzahl sichtbar."""
    weg, betroffen, warnungen = set(), [], 0
    offen = sorted(stellen, key=lambda s: s[1])
    ende = max(s[0] for s in stellen) + 1
    text = "\n".join(zeilen)
    while len(text) > WIEDER_TEXT_MAX and offen:
        index, _, vorfahr, zahl = offen.pop(0)
        weg.add(index)
        warnungen += zahl
        if vorfahr not in betroffen:
            betroffen.append(vorfahr)
        rest = "… %d Ereignisse nicht gezeigt (Textgrenze)%s: %s" % (
            len(weg), ", darunter %d Warnungen" % warnungen if warnungen else "", "; ".join("python scripts/ereignis.py lesen %s" % v for v in betroffen))
        text = "\n".join([z for i, z in enumerate(zeilen[:ende]) if i not in weg] + [rest] + zeilen[ende:])
    return text


def _wieder_text(args, cwd):
    nr = _ticket_nr_aus_ordner(cwd)
    if nr is None:
        return "Wieder: kein Ticket-Ordner (%s) - nichts zu melden." % cwd
    oben = (_wieder_git(cwd, "rev-parse", "--show-toplevel") or "").strip()
    wurzel = Path(oben) if oben else Path(cwd)
    rolle = _rolle_lesen(wurzel)
    name = dict(zip(ROLLEN, (n[1] for n in ROLLE_ANFANG_NAME))).get(rolle)
    veraltet = _rolle_veraltet(wurzel) if name is None else None
    zeilen = ["Wieder: ticket-%s · %s"
              % (nr, "Rolle dieses Ordners: " + name if name else veraltet or "Rolle nicht eingetragen")]
    if name is None and not veraltet:
        zeilen.append("Rolle nachtragen: python scripts/orca_ticket.py auf %s --rolle manager|planer|ticket "
                      "(aus einer Manager- oder Planer-Sitzung in Orca; "
                      "startet eine Sitzung, wenn im Ordner keine laeuft)" % nr)
    tafel = _tafel_lesen_parallel(args.kurz)          # laeuft neben dem Ticket-Abruf: Netzzeit bleibt bei einem Limit
    eltern_ereignisse = _wieder_ereignisse_beginnen(nr, wurzel, args.kurz)    # #5615, ebenfalls im Thread
    daten, grund = _wieder_ticket_lesen(nr, args.kurz)
    notiz = None
    stand = None                                      # (Index, Kopf, Rohtext): das Einzige, was gekappt wird
    if daten is None:
        zeilen.append("Ticket nicht lesbar (#%s): %s" % (nr, grund))
    else:
        komm = daten["comments"]
        stellen = [i for i, k in enumerate(komm) if _STAND_ZEILE.match(_erste_zeile(k.get("body")))]
        notiz = komm[stellen[-1]] if stellen else None
        if notiz is not None:
            stand = (len(zeilen), "Stand (#%s, %s, %s):\n" % (nr, _verfasser(notiz), str(notiz.get("createdAt") or "?")[:10]),
                     _stand_ohne_bilanz(notiz.get("body")))
            zeilen.append(stand[1] + stand[2])
        else:
            text_stand = _stand_aus_text(daten.get("body"))
            if text_stand:
                stand = (len(zeilen), "Stand (#%s): Abschnitt ## Stand im Ticket-Text:\n" % nr, text_stand)
                zeilen.append(stand[1] + stand[2])
            else:
                zeilen.append("Stand (#%s): kein Stand im Ticket-Text" % nr)
        fund = _wartet_fund(daten.get("body"), komm, nr=None if args.kurz else nr)
        zeilen.append("Wartet auf Hans: %s" % (("%s: %s" % fund) if fund else "Nichts"))
        if args.kurz and wartet_marke.widerspruch(daten.get("body"), komm):
            zeilen.append("Wartet auf Hans: Text-Verlauf nicht geprüft (wieder ohne --kurz prüft ihn).")
        seit = [k for i, k in enumerate(komm) if i not in stellen and (not stellen or i > stellen[-1])]
        marke = "Seit der Notiz" if notiz is not None else "Jüngste Kommentare"
        if len(seit) > WIEDER_KOMMENTARE_MAX:
            zeilen.append("%d Kommentare %s: `gh issue view %s --comments`"
                          % (len(seit), "seit der Notiz" if notiz is not None else "am Ticket", nr))
        else:
            zeilen += ["%s: %s" % (marke, _kommentar_zeile(k)) for k in seit]
    # Das heutige Ziel dieses Tickets steht in der Lesung oben: keine weitere Abfrage.
    ziel = None if daten is None or "body" not in daten else _ziel_text(daten["body"] or "")
    block, stellen = eltern_ereignisse(ziel)
    stellen = [(len(zeilen) + i, *rest) for i, *rest in stellen]
    zeilen.extend(block)
    zeilen.append(_wieder_tafel_zeile(tafel(), daten, grund))
    if daten is not None and notiz is None:
        zeilen.append("keine Stand-Notiz am Ticket")
    if rolle == "ticket" and notiz is not None:
        ab = _epoche(notiz.get("createdAt"))
        zahl = None if ab is None else _commits_nach(wurzel, ab)
        if zahl is None:
            zeilen.append("Commit-Prüfung nicht möglich (Git oder Datum der Notiz nicht lesbar).")
        elif zahl:
            zeilen.append("⚠ %d Commit%s nach der letzten Stand-Notiz; der Stand kann veraltet sein."
                          % (zahl, "" if zahl == 1 else "s"))
    if rolle in (ROLLE_TICKET, ROLLE_PLANER):
        zeilen.extend(_plan_alter_zeilen(wurzel, nr, daten, args.kurz))
    zeilen.extend(_wieder_spiele_zeilen(nr))
    zeilen.append(_wieder_ordner_zeile(wurzel))
    zeilen.append(_wieder_starter_zeile(wurzel))
    if rolle in ROLLEN:
        pflicht = LESEPFLICHT_TICKET if rolle == ROLLE_TICKET else LESEPFLICHT
        zeilen.append(pflicht + (LESEPFLICHT_WIEDER if args.kurz else ""))
    if not args.kurz:
        zeilen += _wieder_vollform(rolle, nr)
    text = "\n".join(zeilen)
    if len(text) > WIEDER_TEXT_MAX and stand is not None:
        # Gekappt wird nur der Stand-Text (Plan B8); alle anderen Zeilen erscheinen immer.
        index, kopf, roh = stand
        hinweis = "\n… gekürzt, Rest: `gh issue view %s --comments`" % nr
        behalten = max(0, len(roh) - (len(text) - WIEDER_TEXT_MAX) - len(hinweis))
        zeilen[index] = kopf + roh[:behalten].rstrip() + hinweis
        text = "\n".join(zeilen)
    if len(text) > WIEDER_TEXT_MAX and stellen:       # #5615: erst Stand, dann aelteste Ereignisse
        text = _wieder_ereignisse_kappen(zeilen, stellen)
    return text


def _erzeugnisse_vorwaermen(ordner):
    """Verzeichnis, Regelkarte und Lagen-Teil im Ticket-Ordner bereitstellen (nicht eingecheckte Erzeugnisse,
    W2-E2), damit direkte Leser sie in einem frischen Ordner finden. Ein Fehler ist nur eine WARNUNG."""
    if not (Path(ordner) / "scripts" / "regeln_index.py").is_file():
        return False
    # GL26: use this process only for its own script tree; foreign trees keep
    # their own import path and output root. Switch exists for the four-cell probe.
    if (Path(ordner).resolve() == SKRIPTE.parent.resolve()
            and os.environ.get("KS_WIEDER_VORWAERMEN_KIND") != "1"):
        try:
            import regeln_index
            regeln_index.stelle_erzeugnisse_bereit()
        except Exception as exc:
            print("WARNUNG: Erzeugnisse (regeln/MEMORY.md, Regelkarte) nicht bereitgestellt: %s" % exc)
            return False
        return True
    code =("import sys; sys.path.insert(0, 'scripts'); import regeln_index as ri; "
            "ri.stelle_erzeugnisse_bereit()")
    try:
        p = subprocess.run([sys.executable, "-X", "utf8", "-c", code], cwd=str(ordner), capture_output=True,
                           text=True, encoding="utf-8", errors="replace", **verborgen_kwargs())
    except OSError as exc:
        print("WARNUNG: Erzeugnisse (regeln/MEMORY.md, Regelkarte) nicht bereitgestellt: %s" % exc)
        return False
    if p.returncode != 0:
        letzte = (p.stderr.strip().splitlines() or ["Exit %s" % p.returncode])[-1]
        print("WARNUNG: Erzeugnisse (regeln/MEMORY.md, Regelkarte) nicht bereitgestellt: %s" % letzte)
        return False
    return True


def cmd_wieder(args):
    """Wiedereinstieg: Rolle, Stand, Kommentare, Ordner. Schreibt nur die nicht eingecheckten Erzeugnisse
    (Vorwaermung), endet immer mit Exit 0."""
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    try:
        _erzeugnisse_vorwaermen(os.getcwd())
    except Exception as exc:                           # Systemgrenze: Vorwaermung bricht nie ab
        print("WARNUNG: Erzeugnisse nicht bereitgestellt (%s: %s)" % (type(exc).__name__, exc))
    try:
        text = _wieder_text(args, os.getcwd())
    except Exception as exc:                           # Systemgrenze: nie ein Traceback, nie Exit != 0
        text = "Wieder: nicht lesbar (%s: %s)" % (type(exc).__name__, exc)
    print(text)
    if not args.kurz:  # `--kurz` (Haken und Plugin): der Start-Text hat eine Laengengrenze
        _wieder_weck_liste(os.getcwd())
    return 0


def _wieder_weck_liste(cwd):
    """#6007: abgelegte Kommentare zeigen, erst danach als gelesen markieren. Helfer-Laeufe nicht."""
    if os.environ.get("KS_SELBSTLAUF_STILL") == "1":
        return
    try:
        nr = _ticket_nr_aus_ordner(cwd)
        if nr is None:
            return
        import weck_weiche
        if weck_weiche.alt_chat(cwd):
            return
        block, ids = weck_weiche.ausgabe(nr)
        if block is None:
            return
        print(block)
        sys.stdout.flush()
        weck_weiche.gelesen_markieren(nr, ids)
    except Exception as exc:                           # Systemgrenze: nie ein Traceback, nie Exit != 0
        print("WARNUNG: abgelegte Kommentare nicht gezeigt (%s: %s)" % (type(exc).__name__, exc))


def _befund_hinweis(nr):
    """Eine Zeile mit Such- und Eintrags-Befehl fuer die Ticket-Weg-Akte (SYS-LANDEAKTE-01 E5)."""
    nr = str(nr).strip().lstrip("#")
    return ('Ticket-Weg-Befund? Erst nachschlagen: python scripts/befunde.py suche "<Stichwort>" · '
            'dann: python scripts/befunde.py add-befund --akte ticketweg --datum %s --set ticket-%s '
            '--welle "#%s" --typ <X> --titel "…" --koerper-datei <datei>'
            % (datetime.date.today().isoformat(), nr, nr))


def _landen_mit_hinweis(args):
    """Wickel um cmd_landen: bei Abbruch (Rueckgabe 2/3, SystemExit != 0) als letzte Zeile der Hinweis.

    Kein Hinweis bei 0 und EXIT_NACHZUG_OFFEN (gelandet). Der Exit-Code bleibt gleich. Ein
    SystemExit mit Text wird hier ausgegeben (sonst druckte ihn der Interpreter NACH dem Hinweis)
    und mit Code 1 weitergereicht - derselbe Code, den der Interpreter fuer Text setzt; str(exc)
    bleibt der Text.
    """
    if getattr(args, "messdaten_liste", None) is None:
        lastsicht.messe_prozessbaum("landen")  # GL-18: Pflicht-Testlauf und git liegen im Baum
    try:
        rc = cmd_landen(args)
    except SystemExit as exc:
        if exc.code is None or exc.code == 0:
            raise
        if not isinstance(exc.code, int):
            print(exc.code, file=sys.stderr)
            exc.code = 1
        print(_befund_hinweis(args.nr), file=sys.stderr)
        raise
    if rc in (2, 3):
        print(_befund_hinweis(args.nr), file=sys.stderr)
    return rc


def cmd_einordnung(args):
    """Einordnung am expliziten ks-bau-Antrags-Kopf; landen bleibt unveraendert."""
    try:
        nr, pr = str(args.nr), str(args.pr)
        antrag = json.loads(_gh(
            "pr", "view", pr, "--repo", wurzeln.CODE_REPO, "--json",
            "headRefOid,headRefName,body,state,isCrossRepository"))
        if antrag["state"] != "OPEN":
            raise ValueError("Antrag ist nicht offen")
        if antrag["isCrossRepository"] is not False:
            raise ValueError("Antrag stammt aus einem Fork")
        if (not isinstance(antrag["headRefName"], str)
                or not antrag["headRefName"].startswith(f"ticket/{nr}-")):
            raise ValueError(f"Antrags-Zweig beginnt nicht mit ticket/{nr}-")
        kopf = antrag["headRefOid"]
        if not isinstance(kopf, str) or re.fullmatch(r"[0-9a-fA-F]{40}", kopf) is None:
            raise ValueError("Antrags-Kopf nicht lesbar")
        if not isinstance(antrag["body"], str):
            raise TypeError("Antragstext nicht lesbar")
        ordner = Path(args.ordner).resolve() if args.ordner else _code_ordner(args, nr)
        if not ordner.is_dir():
            raise ValueError(f"Ordner fehlt: {ordner}")
        ordner = Path(git("rev-parse", "--show-toplevel", cwd=str(ordner)).stdout.strip()).resolve()
        origin = git("remote", "get-url", "origin", cwd=str(ordner)).stdout.strip()
        origin = origin.replace("\\", "/").rstrip("/")
        origin_pfad = Path(origin)
        if not origin_pfad.is_absolute():
            origin_pfad = ordner / origin_pfad
        origin_norm = origin.casefold().removesuffix(".git")
        code_repos = "(?:%s)" % "|".join(
            re.escape(r.casefold()) for r in wurzeln.code_repo_varianten(wurzeln.CODE_REPO))
        github = re.fullmatch(
            r"(?:https://(?:[^/@:]+@)?github\.com/|ssh://git@github\.com/|git@github\.com:)"
            + code_repos, origin_norm)
        lokal = (re.search(r"(?:^|/)" + code_repos + "$", origin_norm) is not None
                 and origin_pfad.is_dir())
        if not github and not lokal:
            raise ValueError("origin des Ordners ist nicht " + wurzeln.CODE_REPO)
        head = git("rev-parse", "HEAD", cwd=str(ordner)).stdout.strip()
        if head != kopf:
            raise ValueError(f"HEAD des Ordners {head[:12]} ist nicht der Antrags-Kopf {kopf[:12]}")
        uncommittet = _uncommittet(ordner)
        if uncommittet:
            raise ValueError("Ordner hat uncommittete Dateien:\n" + "\n".join(uncommittet))
        git("fetch", "origin", "main", cwd=str(ordner))
        kommentare = _audit_kommentare_lesen(nr)
        maengel = _audit_funde_maengel(ordner, nr, antrag["body"], kommentare)
        if maengel:
            for mangel in maengel:
                print(mangel, file=sys.stderr)
            status = json.loads(_gh(
                "api", "repos/" + wurzeln.CODE_REPO + "/commits/" + kopf + "/status?per_page=100"))
            if any(s["context"] == "ks-einordnung" and s["state"] == "success"
                   for s in status["statuses"]):
                _gh("api", "-X", "POST", "repos/" + wurzeln.CODE_REPO + "/statuses/" + kopf,
                    "-f", "state=failure", "-f", "context=ks-einordnung",
                    "-f", f"description=Ticket #{nr}: Pruef-Funde nicht vollstaendig eingeordnet")
            return 2
        _gh("api", "-X", "POST", "repos/" + wurzeln.CODE_REPO + "/statuses/" + kopf,
            "-f", "state=success", "-f", "context=ks-einordnung",
            "-f", f"description=Ticket #{nr}: Pruef-Funde eingeordnet")
    except (SystemExit, OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired,
            pruef_zeilen.PruefZeilenFehler, wurzeln.WurzelFehler) as exc:
        text = str(exc)
        print(text if text.startswith("ABBRUCH:") else "ABBRUCH: " + text, file=sys.stderr)
        return 2
    print(f"einordnung: ks-einordnung gesetzt an {kopf[:12]} (Antrag #{pr})")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sp = sub.add_parser("lage", help="nur lesend: Wurzel-Tickets (ohne Nummer) oder der Baum ab <nr> mit "
                        "PR-Zustand, Wartet-Marke, Marken und Vorschlag (weiter|schließen|öffnen|geparkt|zu)")
    sp.add_argument("nr", nargs="?", help="Ticket-Nummer; ohne: alle offenen Wurzel-Tickets")
    sp.add_argument("--angebote", action="store_true",
                    help="nur mit <nr>: nur faellige Angebote (schliessen, oeffnen ohne Blocker, abraeumen), "
                         "jeder Stand einmal; schreibt nur die Merk-Datei unter _runtime/")
    sp.add_argument("--worktrees-dir", help="Basisordner der Ticket-Ordner (nur fuer --angebote: Abraeum-Pruefung)")
    sp.set_defaults(fn=cmd_lage)
    sp = sub.add_parser("luecke", help="nur lesend: Anker und Luecke fuer die Schliessen-Gegenprobe, mit Vorlagen "
                        "fuer `Geklärt:`/`Erledigt:` im FERTIG-Bericht")
    sp.add_argument("nr", help="Issue-Nummer")
    sp.set_defaults(fn=cmd_luecke)
    sp = sub.add_parser("wieder", help="nur lesend: Rolle, Stand, Kommentare und Ordner-Stand fuer den "
                        "Wiedereinstieg; immer Exit 0")
    sp.add_argument("--kurz", action="store_true",
                    help="eine Ticket-Lesung unter 8 s Gesamtgrenze ohne lage (fuer Ausloeser)")
    sp.set_defaults(fn=cmd_wieder)
    sp = sub.add_parser("einordnung", help="Pruef-Funde im ks-bau-Antrag pruefen und ks-einordnung setzen")
    sp.add_argument("nr", help="Issue-Nummer")
    sp.add_argument("--pr", required=True, help="ks-bau-Antragsnummer")
    sp.add_argument("--ordner", help="ks-bau-Ordner am Antrags-Kopf; sonst <Basis>/<nr>")
    sp.add_argument("--worktrees-dir", help="Basisordner der Ticket-Ordner")
    sp.set_defaults(fn=cmd_einordnung)
    sp = sub.add_parser("pruefung", help="Pruef-Kommentar am Ticket: Fingerabdruck zeigen, schreiben, nachtragen")
    sp.add_argument("--worktrees-dir", help="Basisordner der Ticket-Ordner")
    sp.add_argument("nr", help="Issue-Nummer")
    sp.add_argument("--nur-fingerabdruck", action="store_true",
                    help="nur den Fingerabdruck der --plan-doc ausgeben (vor der Pruefung)")
    sp.add_argument("--kommentar", metavar="ID", help="Nachtrag an diesen Pruef-Kommentar")
    sp.add_argument("--station", choices=pruef_zeilen.STATIONEN)
    sp.add_argument("--pruef-kennung", help="Kennung aus Log-Name bzw. Berichts-Datei (ohne Leerzeichen)")
    sp.add_argument("--lauf", help="Graph-Lauf, reine Angabe")
    sp.add_argument("--plan-doc", action="append", help="Plan-Papier, repo-relativ (mehrfach)")
    sp.add_argument("--urteil", action="append", help='"<cli/modell>=<Urteil>" (mehrfach)')
    sp.add_argument("--fundstelle", help="Log- oder Berichts-Pfad")
    sp.add_argument("--einwaende-datei", help="Datei mit dem Wortlaut je Zeile oder dem Wort keine")
    sp.add_argument("--antwort-datei", help="Datei mit `E<n>: Einwand -> Antwort mit Beleg` je Zeile")
    sp.add_argument("--fingerabdruck", help="Wert aus --nur-fingerabdruck vor der Pruefung")
    sp.add_argument("--fuellstand", help='"<Wert> · <Quelle>"')
    sp.set_defaults(fn=cmd_pruefung)
    for name, fn in (("start", cmd_start), ("landen", _landen_mit_hinweis),
                     ("werkstueck", cmd_werkstueck)):
        sp = sub.add_parser(name)
        sp.add_argument("--worktrees-dir", help="Basisordner der Ticket-Ordner")
        sp.add_argument("nr", help="Issue-Nummer")
        if name == "start":
            sp.add_argument("kurz_pos", nargs="?", metavar="kurz", help="Kurztitel fuer den Zweig")
            sp.add_argument("--kurz", help="Kurztitel (statt Positionsargument)")
        if name == "landen":
            sp.add_argument("--werkzeug-in-kalter-stern", metavar="GRUND", default=None,
                            help="Werkzeug ausnahmsweise in kalter-stern landen; nichtleerer Grund "
                                 "wird sichtbar im Antragstext vermerkt (nicht im Fremd-Weg)")
            sp.add_argument("--pruefweg", metavar="GRUND", default=None,
                            help="Aenderungen an den Pruefungen (Muster in .mergify.yml) landen: eigener Grund, "
                                 "er steht als Kommentar am Ticket; der Antrag bekommt das Label ks-pruefweg")
            sp.add_argument("--zustand", action="append", default=[], metavar="PLAN=gebaut|offen",
                            help="Zustand je eigenem Plan ausdrücklich setzen (mehrfach)")
            sp.add_argument("--nur-pruefen", action="store_true",
                            help="alle Pruefungen fahren, alle Maengel zeigen, nichts schreiben "
                                 "(kein fetch, Rebase, PR); Exit 2 bei Maengeln, 0 ohne Maengel")
            sp.add_argument("--ohne-projekt", action="store_true",
                            help="Projekt-Marke in der Probe nicht beachten; nur mit --nur-pruefen "
                                 "im Probe-Klon unter _runtime/praxis_lauf/")
            sp.add_argument("--papier", action="store_true",
                            help="Bau-System-Reihe im Steuer-Ordner, immer Refs (Papier eines Tickets mit Marke)")
            sp.add_argument("--messdaten-liste", nargs="*", metavar="PFAD", default=None,
                            help="Nur lesende Liste entfernbarer Messdateien, vor jeder Lande-Pruefung; "
                            "ohne PFAD gilt nach_landen_raeumen aus ks-projekt.json")
            sp.add_argument("--tests", nargs="*", help="Testdateien fuer den Pflicht-Testlauf "
                            "(ergaenzen die Auswahl aus dem Diff; nach Konflikt bei leerer Auswahl Pflicht)")
            sp.add_argument("--beispiele-hans-go", metavar="WORTLAUT", default=None,
                            help="Hans' neue Abnahme eines ersetzten Beispiel-Blocks (Wortlaut); "
                            "Spur als Kommentar am Ticket. Hebt nie einen Befund der Endstand-Pruefung auf. "
                            "Nicht noetig bei Tafel beispiele=aus/semi mit Sitzungs-Abnahme und Protokoll-Zeile")
            sp.add_argument("--tafel-gilt", action="store_true",
                            help="Halte-Tafel gilt auch ohne CLAUDECODE; setzt der Graph beim eigenen Landen")
        sp.set_defaults(fn=fn)
    args = ap.parse_args(argv)
    try:
        return args.fn(args)
    except wurzeln.WurzelFehler as exc:
        print("ABBRUCH: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
