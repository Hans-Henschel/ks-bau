#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Wurzel-Aufloeser — die fuenf Wurzeln des Bau-Systems an EINER Stelle
(SYS-BAUSYSTEM-01, Karte S0-2; Vertrag:
`docs/referenz/REFERENZ_Wurzel-Vertrag.md`).

Das Bau-System sagt heute „das Repo" und meint damit FUENF verschiedene Dinge,
die zufaellig meist zusammenfallen. Dieses Modul beantwortet alle fuenf — jede
mit ihrer eigenen Vorrang-Kette, und jede Antwort sagt, WOHER sie kommt.

  * ``control_root``   — welche FASSUNG des Bau-Systems gilt gerade
  * ``workspace_root`` — welcher Baum wird BEARBEITET
  * ``test_root``      — worin wird GEPRUEFT
  * ``state_root``     — wo liegen SCHLOESSER und PROTOKOLLE
  * ``papier_root``    — wo liegen die PAPIERE (Vorgabe: ``workspace_root``)

ORT-EINSTELLUNG (W-KSBAU-2, Vertrag §7): ``KS_SYSTEM_ORT`` ist die EINE
Einstellung fuer den Ordner, der das System traegt; :func:`systemorte` leitet
daraus Hauptordner, Arbeitsordner-Dach, Fremd-Ordner und installierte Kopie ab.
Vorrang: Parameter > spezifische Variable (Widerspruch wird gemeldet) >
``KS_SYSTEM_ORT`` > Lage des Hauptordners. ``control_root`` (Ort des CODES, aus
``__file__``) bewegt die Einstellung nicht.

ZWEI ORTE (W-KSBAU-6 B′8.1): Ticket-Ordner, Papier-Ordner und die Grundkopien
``ks-bau``/``kalter-stern`` werden am alten UND am neuen Ort (``<Ort>/<projekt>``)
gefunden (:func:`ticket_orte`, :func:`ticket_ordner`, :func:`grundkopie_ort`).
Wo NEUE Ordner entstehen, sagt allein der Schalter-Eintrag je Projekt
(:func:`umzug_aktiv`). Neue Orte gibt es nur mit gesetzter Orts-Einstellung.

VORRANG: Parameter > Umgebung > Vorgabe. **Mit einer benannten Ausnahme:**
``control_root`` hat KEINEN Umgebungs-Weg — der wurde im Vertrag ausdruecklich
verworfen (§3: „unsichtbar im Aufruf, nicht nachvollziehbar im Protokoll").
Wer die Fassung wechseln will, sagt es per Parameter. Eine trotzdem gesetzte
Umgebungsvariable ist deshalb ein FEHLER, kein still ignorierter Wunsch.

ABGRENZUNG ZU ``code_root.py`` — die haeufigste Verwechslung:
``code_root`` ist kein Vorgaenger, den dieses Modul abloest. Es ist der
henne-ei-freie Weg, einen Baum ueberhaupt zu FINDEN (nur aus ``__file__``, nie
aus ``sys.path``/CWD/ENV). Dieses Modul UMHUELLT es: die Vorgabe fuer
``control_root`` ist die VEROEFFENTLICHTE Fassung (Hans-Entscheid 2026-08-15,
Vertrag §3.1) — ``code_root`` ist die Antwort im ausdruecklichen Schalter-Fall
``control_root="."``. Die ``__file__``-Verankerung bleibt unangetastet.

KEINE STILLEN WEGE: jede Wurzel meldet ihre Herkunft (``herkunft``), und alles,
was der Aufloeser bemerkt, aber nicht entscheiden darf, steht in ``meldungen``.
Ein ausdruecklich gesetzter Wert (Parameter/Umgebung), der kein Verzeichnis ist,
bricht laut ab — geraten wird nie.

ZIRKEL-FREI: haengt nur an stdlib + ``code_root`` (haengt seinerseits nur
an stdlib). Kein Konsument wird von hier importiert.
"""
from __future__ import annotations

import json
import os
import re
import stat
import subprocess
import sys
import threading
from dataclasses import dataclass
from pathlib import Path

_HIER = os.path.dirname(os.path.abspath(__file__))

# CREATE_NO_WINDOW wie scripts/start_hilfe.py:44; stdlib + code_root bleiben
# die einzigen Abhaengigkeiten auch in kopierten Baeumen. POSIX braucht {}.
_GIT_FENSTERLOS = {"creationflags": 0x08000000} if os.name == "nt" else {}


def _lade_code_root():
    """`code_root` pfadgenau aus dem EIGENEN Ordner laden.

    Zwei Gruende, warum hier kein `sys.path.insert` + `import code_root` steht
    (Audit-Befund 2026-08-15, beide angenommen):
    1. Ein `sys.path`-Griff auf Modulebene veraendert den Suchpfad JEDES
       Aufrufers, der dieses Modul nur importiert — globaler Nebeneffekt.
    2. Ein Namens-Import haette geliefert, was unter `code_root` bereits in
       `sys.modules` steht — moeglicherweise die Kopie aus dem Hauptordner.
       Ausgerechnet das Wurzel-Modul wuerde dann seine Wurzel-Quelle aus einem
       fremden Baum beziehen (dieselbe Falle wie A5, `WFB-NAHT-01`).
    """
    import importlib.util
    pfad = os.path.join(_HIER, "code_root.py")
    spec = importlib.util.spec_from_file_location("_ks_lokal_code_root", pfad)
    if spec is None or spec.loader is None:
        raise ImportError("code_root nicht ladbar: %s" % pfad)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


code_root = _lade_code_root()

# --- Vorgaben -------------------------------------------------------------
# Die veroeffentlichte Fassung des Bau-Systems = der Hauptordner. Dieselbe
# Zeichenkette ist auch die Vorgabe fuer `state_root` — das ist KEIN Versehen,
# sondern der heutige Sonderfall: beide Wurzeln zeigen zurzeit auf denselben
# Ort. Der Vertrag (§1) haelt ausdruecklich fest, dass sie unabhaengig sind;
# deshalb stehen ZWEI Namen und nicht einer.
# W-ZIELBILD-ORT-1: der Ort steht weder hier als Literal noch in einer
# Tabelle — er wird ueber Git GEFUNDEN (Ort dieser Datei -> gemeinsamer
# Git-Ordner -> dessen Elternordner). Die Zuweisung von
# VEROEFFENTLICHTE_FASSUNG / STATE_ROOT_VORGABE steht deshalb unten beim
# Standort-Register (Abschnitt „Bau-System-Ort"); auf Modulebene liest sie
# zwischen hier und dort niemand.

# --- Umgebungs-Namen ------------------------------------------------------
# Gemessen 2026-08-15, nicht gewaehlt: `state_root` wird heute unter ZWEI Namen
# gelesen — `MAIN_ROOT` in der Workflow-Kette und `KS_MAIN_ROOT` in der
# Anzeige-/Tor-Kette. Der Aufloeser liest BEIDE und meldet, wenn sie sich
# widersprechen. Die Vereinheitlichung ist S3, nicht diese Karte.
ENV_STATE_ROOT = ("KS_MAIN_ROOT", "MAIN_ROOT")
# `REPO_ROOT` ist der bereits benutzte Name (brief_preflight, session_briefing)
# fuer genau diese Frage — deshalb uebernommen statt einen zweiten zu erfinden.
ENV_WORKSPACE_ROOT = ("REPO_ROOT",)
ENV_TEST_ROOT = ("KS_TEST_ROOT",)
ENV_PAPIER_ROOT = ("KS_PAPIER_ROOT",)
# Die EINE Orts-Einstellung (K6 A). `KS_BAU_HOME` ist nur der abgeleitete Name
# der installierten Kopie und wird NIE als Eingabe gelesen.
ENV_SYSTEM_ORT = ("KS_SYSTEM_ORT",)
# Vorhandene spezifische Variablen je abgeleitetem Ort (neben ENV_STATE_ROOT
# fuer den Hauptordner). Reihenfolge = Vorrang bei Uneinigkeit.
ENV_ARBEITSORDNER_DACH = ("KS_WORKTREES_ROOT", "KS_TICKET_WORKTREES")
ENV_FREMD_ORDNER = ("KS_FREMD_ABLAGE",)

# Namen unter dem Ort. Wert: Bau_System · Quelle: Plan K6 A und heutiger
# Ordnername · Folge: mit gesetzter Einstellung MUSS der Hauptordner so heissen.
HAUPTORDNER_NAME = "Bau_System"
# Endungen am Hauptordner-Pfad, wie ticket_sitzung.STANDARD_BASIS/STANDARD_ABLAGE.
DACH_ENDUNG = ".worktrees"
FREMD_ENDUNG = ".fremd"
# Wert: ks-bau-installiert · Quelle: Plan K1-A/K6 · Folge: liegt immer unter dem Ort.
INSTALLIERT_NAME = "ks-bau-installiert"
# B′6 E11: feste Rollen-Namen, eine Quelle fuer Papier und den Klon-Erkenner.
PAPIER_ORDNERNAME = "kalter-stern"
KLON_PAAR = ("ks-bau", "_haupt")
# Code-Ordner der Tickets am neuen Ort: `<Ort>/ks-bau/<nr>`; Papier: `<Ort>/kalter-stern/<nr>`.
CODE_ORDNERNAME = "ks-bau"
# --- Code-Repo auf GitHub (#6506) ------------------------------------------
# Nur der Repo-NAME hat zwei gueltige Werte (bisher, kuenftig); Projekt-,
# Ordner- und Markenname bleiben `ks-bau`.
CODE_REPO_NAMEN = ("ks-bau", "bothends")
# Heute ausgegebene Schreibweise `<Eigentuemer>/<Repo>`.
CODE_REPO = "Hans-Henschel/" + CODE_REPO_NAMEN[0]
_REPO_FORM = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
# Aktueller Name je Prozess; Fehler werden nicht gemerkt.
_REPO_GEMERKT: dict = {}
_REPO_SPERRE = threading.Lock()
# Schalter-Eintraege je Projekt: `<Ort>/_betrieb/umzug/<projekt>.json`.
UMZUG_REL = "_betrieb/umzug"
UMZUG_VERSION = 1
# Nicht gelesen, sondern BEWACHT: wer das setzt, meint den verworfenen Weg.
ENV_CONTROL_ROOT_VERBOTEN = ("KS_CONTROL_ROOT", "CONTROL_ROOT")

QUELLE_PARAMETER = "parameter"
QUELLE_UMGEBUNG = "umgebung"
QUELLE_VORGABE = "vorgabe"
QUELLE_SYSTEM_ORT = "system_ort"      # aus KS_SYSTEM_ORT / --system-ort abgeleitet
QUELLE_TICKET_PAPIER = "ticket_papier"

WURZEL_NAMEN = ("control_root", "workspace_root", "test_root", "state_root",
                "papier_root")
ORT_NAMEN = ("system_ort", "hauptordner", "arbeitsordner_dach", "fremd_ordner",
             "installierte_kopie")


# --- Papier-Ordner (relativ zur Papier-Wurzel) ----------------------------
# EINE Quelle fuer die Namen; Konsumenten schreiben keinen Papier-Pfad selbst.
PAPIER_DOCS = "docs"
REL_VORHABEN = PAPIER_DOCS + "/vorhaben"
REL_BEFUNDE = PAPIER_DOCS + "/befunde"
REL_BELEGE = PAPIER_DOCS + "/belege"
ARCHIV_ORDNER = "_archive"


class WurzelFehler(RuntimeError):
    """Eine Wurzel ist ausdruecklich gesetzt, aber unbrauchbar.

    Absichtlich laut: ein geratener Ersatz wuerde fremden Code laden, fremde
    Schloesser schreiben oder im falschen Baum pruefen.
    """


@dataclass(frozen=True)
class Wurzeln:
    """Das Ergebnis eines Aufloese-Laufs — fuenf Werte plus ihre Herkunft."""

    control_root: str
    workspace_root: str
    test_root: str
    state_root: str
    herkunft: dict          # {wurzel: QUELLE_*}
    meldungen: tuple        # Beobachtungen, die niemand still schlucken darf
    papier_root: str        # hinten angehaengt: bestehende Reihenfolge bleibt

    def als_zeilen(self) -> list:
        """Menschenlesbar: eine Zeile je Wurzel, Herkunft dahinter."""
        return ["%-15s %s  (%s)" % (n, getattr(self, n), self.herkunft[n])
                for n in WURZEL_NAMEN]


def _norm(pfad: str) -> str:
    """KS-Konvention: Vorwaerts-Schraegstriche, kein Schluss-Schraegstrich.

    ZWEI AUSNAHMEN vom Schluss-Schraegstrich, beide gemessen (Audit 2026-08-15):
    * Laufwerks-Wurzel `X:/` — ohne den Schraegstrich wird daraus `X:`, und das
      bedeutet auf Windows nicht „Wurzel von X", sondern „aktuelles
      Verzeichnis auf X". Ein stiller Ortswechsel.
    * Datei-System-Wurzel `/` — bliebe sonst der leere String.

    Der leere String bleibt LEER (frueher wurde er zu `/`). Ob leer zulaessig
    ist, entscheidet die Pruefung, nicht die Normalisierung — eine
    Normalisierung, die aus „nichts" eine Wurzel macht, ist ein stiller Weg.

    Rand-Leerzeichen fallen weg (S1-1, 2026-08-15): der Umgebungs-Weg hat sie
    schon immer entfernt (`_env_text`), der Parameter-Weg nicht — `"   "` kam
    deshalb als „RELATIV" zurueck statt als „leer". Wieder zwei Rechenwege fuer
    dieselbe Frage; jetzt steht das Trimmen an der Stelle, durch die BEIDE
    gehen. Windows kann ohnehin keinen Ordner mit Rand-Leerzeichen fuehren.
    """
    p = str(pfad).strip().replace("\\", "/")
    while len(p) > 1 and p.endswith("/") and not p.endswith(":/"):
        p = p[:-1]
    return p


def _pruefe_wert(name: str, wert: str, quelle: str,
                 *, pruefe_verzeichnis: bool = True) -> None:
    """Ein ausdruecklich gesetzter Wert muss eine Wurzel SEIN — laut oder gar nicht.

    Drei Ablehnungsgruende, alle aus dem Audit vom 2026-08-15:
    leer (aus „nichts" wird keine Wurzel) · relativ (haengt am
    Arbeitsverzeichnis und ist damit keine Wurzel, sondern ein Zufall) ·
    kein Verzeichnis.

    ``pruefe_verzeichnis`` (WFB-NAHT-01: Vorgabe ``True`` = bisheriges
    Verhalten, ohne Angabe prueft die Kette weiter wie heute) schaltet GENAU
    den dritten Grund ab — die Existenzpruefung per ``os.path.isdir``.
    Leer und relativ bleiben aktiv: aus beiden laesst sich keine brauchbare
    Adresse bauen. Ein Aufrufer mit ``False`` (reine Adressbildung) ist heute nicht mehr vorhanden
    (Hans-Entscheid 2026-08-30: Adressbildung prueft keine Existenz); alle
    anderen Wurzel-Nutzen behalten die volle Haerte.
    """
    if not wert:
        raise WurzelFehler(
            "%s ist ausdruecklich gesetzt (%s), aber leer. Kein Rueckfall — "
            "ein leerer Wert wuerde sonst still zur Datei-System-Wurzel."
            % (name, quelle))
    if not os.path.isabs(wert):
        raise WurzelFehler(
            "%s ist ausdruecklich gesetzt (%s), aber RELATIV: %r. Eine Wurzel "
            "haengt nicht am Arbeitsverzeichnis — gib einen absoluten Pfad an "
            "(auf Windows auch das Laufwerk: `X:/…`, nicht `X:…`)."
            % (name, quelle, wert))
    if pruefe_verzeichnis and not os.path.isdir(wert):
        raise WurzelFehler(
            "%s ist ausdruecklich gesetzt (%s), aber kein Verzeichnis: %r. "
            "Kein Rueckfall — ein geratener Wert laedt fremden Code oder "
            "schreibt fremde Schloesser." % (name, quelle, wert))


def _env_text(env: dict, name: str):
    """Der Umgebungs-Wert als Text — EIN Ausdruck fuer JEDE Wache.

    `None` = der Name steht nicht in der Umgebung. `""` = gesetzt, aber leer.
    Sonst: der bereinigte Text.

    Warum das eine eigene Funktion ist (Audit-Runde 3): vorher rechneten zwei
    Wachen denselben Wert auf zwei Arten aus (`str(env[n]).strip()` gegen
    `str(env.get(n) or "").strip()`). Bei einem Wert wie `None` sagte die eine
    „nicht leer" und die andere „leer" — und dazwischen fiel er lautlos durch.
    Zwei Rechenwege fuer dieselbe Frage sind die Bauart des Fehlers, nicht die
    einzelnen Werte; deshalb steht hier jetzt genau einer.
    """
    if name not in env:
        return None
    roh = env[name]
    return str("" if roh is None else roh).strip()


def _aus_umgebung(namen: tuple, env: dict, meldungen: list, wurzel: str):
    """Ersten gesetzten Namen zurueckgeben. Widerspruch wird gemeldet."""
    # Gesetzt-aber-leer gilt als NICHT gesetzt — aber nicht stillschweigend:
    # wer die Variable exportiert hat, meinte etwas damit und soll sehen, dass
    # sie nichts bewirkt.
    treffer = []
    for n in namen:
        text = _env_text(env, n)
        if text is None:
            continue
        if not text:
            meldungen.append(
                "%s: Umgebungsvariable %s ist gesetzt, aber LEER — sie wirkt "
                "nicht. Es geht mit der naechsten Quelle weiter."
                % (wurzel, n))
            continue
        treffer.append((n, _norm(text)))
    if not treffer:
        return None, None
    werte = {w for _n, w in treffer}
    if len(werte) > 1:
        meldungen.append(
            "%s: %d Umgebungs-Namen gesetzt und UNEINIG (%s) — es gilt %r "
            "(erster in der Liste). Die Vereinheitlichung ist S3." % (
                wurzel, len(treffer),
                ", ".join("%s=%s" % t for t in treffer), treffer[0][1]))
    return treffer[0][1], treffer[0][0]


def arbeitsbaum(*, workspace_root=None, env=None, cwd=None) -> str:
    """`workspace_root` allein, mit derselben Kette wie :func:`aufloesen`
    (ohne die uebrigen Wurzeln aufzuloesen). Meldungen gehen auf stderr."""
    env = os.environ if env is None else env
    meldungen: list = []
    ort, _quelle = _system_ort(None, env, meldungen)
    wert = _workspace_root(workspace_root, ort, env,
                           _norm(os.getcwd() if cwd is None else cwd), {},
                           meldungen)
    _warne(meldungen)
    return wert


def papier_basis(*, workspace_root=None, env=None, cwd=None) -> str:
    """`papier_root` allein: `KS_PAPIER_ROOT` > Ticket-Papier > `workspace_root`
    (:func:`arbeitsbaum`) — nie der Code-Baum aus ``__file__``.

    `workspace_root` ist der Parameter der Kette, fuer Skripte mit
    ausdruecklich gewaehltem Baum (``--main-root``, ``--repo-root``). Eine
    gesetzte, unbrauchbare Variable bricht laut ab; eine leere wird auf stderr
    gemeldet. `env`/`cwd` sind Test-Nahtstellen.
    """
    env = os.environ if env is None else env
    meldungen: list = []
    wert, name = _aus_umgebung(ENV_PAPIER_ROOT, env, meldungen, "papier_root")
    _warne(meldungen)
    if wert is None:
        baum = arbeitsbaum(workspace_root=workspace_root, env=env, cwd=cwd)
        papier = ticket_papier_ordner(baum, env=env)
        return baum if papier is None else papier
    _pruefe_wert("papier_root", wert, "Umgebung %s" % name)
    return wert


def _ticket_git(baum, *argumente):
    """Git-Systemgrenze; fehlender Bestand ist None, Ausfuehrungsfehler bleiben laut.

    Zeitgrenze: GIT_FINDE_TIMEOUT (bestehende Standort-Findung), keine neue Grenze.
    """
    umgebung = _git_umgebung()
    # Nur diese Systemgrenze wertet Git-Fehlertext aus (Nicht-Git ist None).
    umgebung.update(LC_ALL="C", LANGUAGE="C")
    try:
        lauf = subprocess.run(
            ["git", "-C", str(baum), *argumente],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            stdin=subprocess.DEVNULL, timeout=GIT_FINDE_TIMEOUT,
            env=umgebung, **_GIT_FENSTERLOS)
    except (OSError, subprocess.SubprocessError) as exc:
        raise WurzelFehler("Ticket-Papier: Git in %s nicht ausfuehrbar: %s" % (baum, exc)) from exc
    if lauf.returncode != 0:
        if "not a git repository" in lauf.stderr.lower():
            return None
        raise WurzelFehler("Ticket-Papier: Git in %s scheitert: %s" % (baum, lauf.stderr.strip()))
    return lauf.stdout.strip()


def ticket_papier_ordner(workspace_root, fremd_ordner=None, *, env=None, system_ort=None):
    """E11: Papier nur fuer echte ks-bau-Ticket-Baeume, sonst None.

    Ein erkannter ks-bau-Baum ohne passendes Papier bricht mit Grund UND
    Abhilfe ab. Maximal fuenf Git-Aufrufe, vor Ziffern-Pruefung keiner.
    """
    baum = _norm(workspace_root)
    nr = os.path.basename(baum)
    if re.fullmatch(r"[0-9]+", nr) is None:
        return None
    gemeinsame = ("rev-parse", "--path-format=absolute", "--git-common-dir", "--show-toplevel")
    ticket_daten = _ticket_git(baum, *gemeinsame)
    if ticket_daten is None:
        return None  # kein Git-Baum, damit kein erkannter ks-bau-Ticket-Baum
    zeilen = ticket_daten.splitlines()
    if len(zeilen) != 2:
        raise WurzelFehler("Ticket-Papier: unlesbare Git-Wurzeln in %s" % baum)
    common, toplevel = map(_norm, zeilen)
    klon = _norm(os.path.dirname(common))
    if tuple(klon.casefold().split("/")[-2:]) != KLON_PAAR:
        return None  # Fremd-Werkstueck/alt/Frischklon: Papier-Regel gilt nicht
    orte = systemorte(system_ort=system_ort, fremd_ordner=fremd_ordner, env=env)
    papier = ticket_ordner(PAPIER_ORDNERNAME, nr, orte.fremd_ordner, system_ort=system_ort, env=env)

    def fehler(grund):
        return WurzelFehler(
            "Ticket-Papier %s unbrauchbar: %s. Abhilfe: passenden Papier-Arbeitsbaum "
            "auf demselben Ticket-Zweig dort anlegen; KS_SYSTEM_ORT und "
            "KS_FREMD_ABLAGE pruefen oder KS_PAPIER_ROOT=<Papier-Ordner> setzen."
            % (papier, grund))

    try:
        if not os.path.isdir(papier):
            raise WurzelFehler("Papier-Ordner fehlt")
        if _vergleichsform(toplevel) != _vergleichsform(baum):
            raise WurzelFehler("Ticket-Ordner ist nicht der Kopf seines Arbeitsbaums")
        zweig = _ticket_git(baum, "rev-parse", "--abbrev-ref", "HEAD")
        if not zweig or re.fullmatch(r"ticket/" + re.escape(nr) + r"-.+", zweig) is None:
            raise WurzelFehler("Ticket-Baum steht nicht auf ticket/%s-..." % nr)
        papier_daten = _ticket_git(papier, *gemeinsame)
        daten = [] if papier_daten is None else papier_daten.splitlines()
        if len(daten) != 2 or _vergleichsform(daten[1]) != _vergleichsform(papier):
            raise WurzelFehler("Papier-Ordner ist kein eigener Git-Arbeitsbaum")
        papier_zweig = _ticket_git(papier, "rev-parse", "--abbrev-ref", "HEAD")
        if papier_zweig != zweig:
            raise WurzelFehler("Papier-Baum steht auf anderem Zweig (%s statt %s)" % (papier_zweig, zweig))
        haupt_common = _ticket_git(orte.hauptordner, "rev-parse", "--path-format=absolute",
                                  "--git-common-dir")
        if haupt_common is None or _vergleichsform(daten[0]) != _vergleichsform(haupt_common):
            raise WurzelFehler("Papier-Baum gehoert nicht zum Papier-Repo")
    except WurzelFehler as exc:
        # Auch Git-Ausfaelle im erkannten Baum tragen erwarteten Pfad und Abhilfe.
        raise fehler(str(exc)) from exc
    return papier


def _warne(meldungen: list) -> None:
    for m in meldungen:
        print("[wurzeln] WARNUNG " + m, file=sys.stderr)


def _git_toplevel(cwd: str):
    """Oberste Ebene des Git-Baums um `cwd` — oder None (kein Repo/kein git)."""
    try:
        out = subprocess.run(["git", "-C", cwd, "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True, encoding="utf-8", errors="replace",
                             timeout=15, **_GIT_FENSTERLOS)
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0 or not out.stdout.strip():
        return None
    return _norm(out.stdout.strip())


def _control_root(start_file: str, parameter, env: dict, herkunft: dict,
                  meldungen: list) -> str:
    """Vorrang fuer `control_root`: Parameter > Vorgabe. KEINE Umgebung.

    Fuer eine gesetzte Umgebungsvariable gilt hier dieselbe Zweiteilung wie bei
    den drei anderen Wurzeln (`_aus_umgebung`) — EINE Regel, nicht zwei:
    LEER wirkt nicht, wird aber gemeldet; ein WERT ist ein harter Fehler.
    (Der leere Fall wurde in Audit-Runde 2 gefunden: er war vorher still.)
    """
    gesetzt = []
    for n in ENV_CONTROL_ROOT_VERBOTEN:
        text = _env_text(env, n)
        if text is None:
            continue
        if text:
            gesetzt.append(n)
        else:
            meldungen.append(
                "control_root: Umgebungsvariable %s ist gesetzt, aber LEER — "
                "sie wirkt nicht. Fuer control_root gibt es ohnehin keinen "
                "Umgebungs-Weg; nimm --control-root." % n)
    if gesetzt:
        raise WurzelFehler(
            "control_root wird ausdruecklich NICHT aus der Umgebung gelesen "
            "(Wurzel-Vertrag Abschnitt 3: unsichtbar im Aufruf, nicht "
            "nachvollziehbar im Protokoll). Gesetzt ist aber: %s. Nimm den "
            "Parameter --control-root." % ", ".join(sorted(gesetzt)))
    if parameter is None:
        herkunft["control_root"] = QUELLE_VORGABE
        return VEROEFFENTLICHTE_FASSUNG
    herkunft["control_root"] = QUELLE_PARAMETER
    if _norm(parameter) == ".":
        # Der ausdrueckliche Schalter-Fall der Selbst-Renovierung. Bewusst
        # NICHT das Arbeitsverzeichnis: „dieser Baum" wird henne-ei-frei aus
        # dem Ort der aufrufenden Datei bestimmt (Vertrag §4.1 Punkt 1/3).
        return code_root.repo_root(start_file)
    wert = _norm(parameter)
    _pruefe_wert("control_root", wert, QUELLE_PARAMETER)
    return wert


def _dreikette(name: str, parameter, env_namen: tuple, env: dict,
               vorgabe: str, herkunft: dict, meldungen: list,
               *, pruefe_verzeichnis: bool = True,
               quelle_vorgabe: str = QUELLE_VORGABE) -> str:
    """Parameter > Umgebung > Vorgabe — fuer die vier uebrigen Wurzeln.

    ``pruefe_verzeichnis`` wird an :func:`_pruefe_wert` durchgereicht und
    schaltet zusaetzlich die weiche Vorgabe-Beobachtung (``os.path.isdir``)
    ab — fuer eine reine Adressbildung bleibt dann KEIN
    Datei-Zugriff in der Kette. Vorgabe ``True`` = bisheriges Verhalten.
    """
    if parameter is not None:
        wert = _norm(parameter)
        _pruefe_wert(name, wert, QUELLE_PARAMETER,
                     pruefe_verzeichnis=pruefe_verzeichnis)
        herkunft[name] = QUELLE_PARAMETER
        return wert
    aus_env, env_name = _aus_umgebung(env_namen, env, meldungen, name)
    if aus_env is not None:
        _pruefe_wert(name, aus_env, "Umgebung %s" % env_name,
                     pruefe_verzeichnis=pruefe_verzeichnis)
        herkunft[name] = QUELLE_UMGEBUNG
        return aus_env
    herkunft[name] = quelle_vorgabe
    wert = _norm(vorgabe)
    if pruefe_verzeichnis and not os.path.isdir(wert):
        # Vorgabe wird NICHT hart abgelehnt: sie ist der dokumentierte Rueckfall
        # und kann in einer fremden Umgebung fehlen. Still bleiben darf sie aber
        # auch nicht — der Aufrufer muss es sehen.
        meldungen.append("%s: Vorgabe %r existiert nicht — kein Abbruch "
                         "(Vorgabe ist der dokumentierte Rueckfall), aber der "
                         "Lauf arbeitet auf einem Pfad ohne Verzeichnis."
                         % (name, wert))
    return wert


def _ort_pfad(ort: str, name: str) -> str:
    """`<ort>/<name>` ohne doppelten Schraegstrich an der Laufwerks-Wurzel."""
    return ort.rstrip("/") + "/" + name


def _vergleichsform(pfad: str) -> str:
    return os.path.normcase(os.path.realpath(pfad))


def _liegt_im_ort(pfad: str, ort: str) -> bool:
    kind, dach = _vergleichsform(pfad), _vergleichsform(ort)
    return kind == dach or kind.startswith(dach.rstrip(os.sep) + os.sep)


def _system_ort(parameter, env: dict, meldungen: list):
    """(ort, quelle) der Einstellung: Parameter > `KS_SYSTEM_ORT` — sonst
    (None, None). Ein gesetzter, unbrauchbarer Wert bricht laut ab."""
    if parameter is not None:
        wert, quelle = _norm(parameter), QUELLE_PARAMETER
        benannt = quelle
    else:
        wert, env_name = _aus_umgebung(ENV_SYSTEM_ORT, env, meldungen,
                                       "system_ort")
        if wert is None:
            return None, None
        quelle, benannt = QUELLE_UMGEBUNG, "Umgebung %s" % env_name
    _pruefe_wert("system_ort", wert, benannt)
    if not _standort_absolut(wert):
        raise WurzelFehler(
            "system_ort ist ausdruecklich gesetzt (%s), aber kein "
            "laufwerks-absoluter Pfad: %r" % (benannt, wert))
    return wert, quelle


def _melde_widerspruch(wurzel: str, env: dict, env_namen: tuple, wert: str,
                       ort: str, erwartet: str, meldungen: list) -> None:
    """Die spezifische Variable gewinnt — aber nie still gegen den Ort."""
    gesetzt = ", ".join(n for n in env_namen if _env_text(env, n))
    meldungen.append(
        "%s: Umgebungsvariable %s (%r) widerspricht KS_SYSTEM_ORT/--system-ort "
        "%r (%s) — es gilt die spezifische Variable."
        % (wurzel, gesetzt, wert, ort, erwartet))


def _workspace_root(parameter, ort, env: dict, cwd: str, herkunft: dict,
                    meldungen: list) -> str:
    """Parameter > `REPO_ROOT` > Git-Baum um `cwd` > Grundkopie im Ort (nur mit
    Einstellung, :func:`_abgeleiteter_hauptordner`) > `cwd`. EINE Rechnung fuer :func:`aufloesen` und
    :func:`arbeitsbaum`."""
    # Mit Parameter ist die Vorgabe ungenutzt — dann auch kein git-Aufruf.
    baum = None if parameter is not None else _git_toplevel(cwd)
    w_vorgabe, w_quelle = baum or cwd, QUELLE_VORGABE
    if ort is not None and baum is None:
        w_vorgabe = _abgeleiteter_hauptordner(ort)
        w_quelle = QUELLE_SYSTEM_ORT
    w_root = _dreikette("workspace_root", parameter, ENV_WORKSPACE_ROOT,
                        env, w_vorgabe, herkunft, meldungen,
                        quelle_vorgabe=w_quelle)
    if ort is not None and not _liegt_im_ort(w_root, ort):
        if herkunft["workspace_root"] == QUELLE_UMGEBUNG:
            _melde_widerspruch("workspace_root", env, ENV_WORKSPACE_ROOT,
                               w_root, ort, "liegt ausserhalb", meldungen)
        elif herkunft["workspace_root"] == QUELLE_VORGABE:
            meldungen.append(
                "workspace_root: der Git-Baum um das Arbeitsverzeichnis (%r) "
                "liegt ausserhalb von KS_SYSTEM_ORT/--system-ort %r — es gilt "
                "der Arbeitsbaum." % (w_root, ort))
    return w_root


def aufloesen(start_file: str, *, control_root=None, workspace_root=None,
              test_root=None, state_root=None, papier_root=None,
              system_ort=None, env=None, cwd=None) -> Wurzeln:
    """Die fuenf Wurzeln aufloesen. `start_file` ist immer `__file__`.

    `start_file` wird nur fuer den Schalter-Fall ``control_root="."`` gebraucht,
    ist aber trotzdem Pflicht: ein Aufrufer, der ihn nicht angibt, koennte den
    Fall gar nicht bedienen — und wuerde das erst im Betrieb merken.

    Mit Ort-Einstellung (``system_ort`` / ``KS_SYSTEM_ORT``) ist
    ``<Ort>/Bau_System`` die Vorgabe fuer ``state_root`` und — nur wenn um das
    Arbeitsverzeichnis KEIN Git-Baum liegt — fuer ``workspace_root``; ein
    vorhandener Arbeitsbaum wird nie still auf den Hauptordner umgelenkt.
    ``test_root`` und ``papier_root`` folgen ``workspace_root``.

    `env`/`cwd` sind Test-Nahtstellen (Vorgabe: `os.environ` / das aktuelle
    Arbeitsverzeichnis).
    """
    env = os.environ if env is None else env
    cwd = _norm(os.getcwd() if cwd is None else cwd)
    herkunft: dict = {}
    meldungen: list = []

    c_root = _control_root(start_file, control_root, env, herkunft, meldungen)
    ort, _quelle = _system_ort(system_ort, env, meldungen)
    haupt_im_ort = None if ort is None else _abgeleiteter_hauptordner(ort)

    w_root = _workspace_root(workspace_root, ort, env, cwd, herkunft, meldungen)

    t_root = _dreikette("test_root", test_root, ENV_TEST_ROOT, env,
                        w_root, herkunft, meldungen)

    s_root = _dreikette(
        "state_root", state_root, ENV_STATE_ROOT, env,
        STATE_ROOT_VORGABE if ort is None else haupt_im_ort,
        herkunft, meldungen,
        quelle_vorgabe=QUELLE_VORGABE if ort is None else QUELLE_SYSTEM_ORT)
    if (ort is not None and herkunft["state_root"] == QUELLE_UMGEBUNG
            and _vergleichsform(s_root) != _vergleichsform(haupt_im_ort)):
        _melde_widerspruch("state_root", env, ENV_STATE_ROOT, s_root, ort,
                           "abgeleitet waere %r" % haupt_im_ort, meldungen)

    p_root = _dreikette(
        "papier_root", papier_root, ENV_PAPIER_ROOT, env, w_root, herkunft,
        meldungen,
        quelle_vorgabe=(QUELLE_SYSTEM_ORT
                        if herkunft["workspace_root"] == QUELLE_SYSTEM_ORT
                        else QUELLE_VORGABE))
    if herkunft["papier_root"] not in (QUELLE_PARAMETER, QUELLE_UMGEBUNG):
        papier = ticket_papier_ordner(w_root, env=env, system_ort=system_ort)
        if papier is not None:
            p_root = papier
            herkunft["papier_root"] = QUELLE_TICKET_PAPIER
    if (ort is not None and herkunft["papier_root"] == QUELLE_UMGEBUNG
            and not _liegt_im_ort(p_root, ort)):
        _melde_widerspruch("papier_root", env, ENV_PAPIER_ROOT, p_root, ort,
                           "liegt ausserhalb", meldungen)

    return Wurzeln(control_root=c_root, workspace_root=w_root,
                   test_root=t_root, state_root=s_root,
                   herkunft=herkunft, meldungen=tuple(meldungen),
                   papier_root=p_root)


# --- Standort-Fehler (W-ABBAU-11) -----------------------------------------------
# Das fruehere Standort-Register (Bereichs-Tabelle mit Fremd-Standorten) ist mit
# W-ABBAU-11 entfallen: der Bau-System-Ort kommt allein aus Git (unten), es gibt
# keinen zweiten Ort. Geblieben sind die Fehlerklasse und die Form-Pruefung.


class StandortRegisterFehler(WurzelFehler):
    """Der Bau-System-Ort ist nicht bestimmbar — LAUT, nie ein still
    angenommener Ort (H2)."""

# Laufwerks-absolut MIT Slash; die benannte POSIX-Erweiterung steht im Helfer.
# UNC und relative Formen bleiben ungueltig.
_STANDORT_ABSOLUT_RE = re.compile(r"^[A-Za-z]:/")


def _standort_absolut(pfad):
    """Windows-Eingaben unveraendert; POSIX-Orte nur unter POSIX zulassen."""
    return bool(_STANDORT_ABSOLUT_RE.match(pfad) or (
        os.name != "nt" and re.match(r"^/(?!/|$)", pfad)))


# --- Bau-System-Ort: gefunden, nicht nachgelesen (W-ZIELBILD-ORT-1) ----------
# Zeitgrenze des EINEN Finde-Aufrufs. Wert: 15 s — derselbe wie `_git_toplevel`
# (BAUPLAN_SYS-ZIELBILD-01 B2). Konsequenz: haengt Git, bricht jeder
# Werkzeug-Start nach 15 s LAUT ab.
GIT_FINDE_TIMEOUT = 15
# Hans-Entscheid O10 (2026-10-09): fuer den Finde-Aufruf werden die
# Git-Variablen der Umgebung ausgeblendet — sonst verschiebt ein fremdes
# GIT_DIR / GIT_COMMON_DIR den gefundenen Ort STILL (gemessen in ORT-0).
# Dieselben sieben wie scripts/hygiene_checks.py:_GIT_LEAK_VARS. Je Aufruf kopiert; die
# Umgebung des Prozesses bleibt unveraendert.
_GIT_LEAK_VARS = (
    "GIT_INDEX_FILE", "GIT_DIR", "GIT_WORK_TREE", "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_COMMON_DIR", "GIT_NAMESPACE",
)
# Hans-Entscheid O9 (2026-10-09), die EINE benannte Ausnahme von „nur finden,
# nie setzen": die Pruef-Kopie beim Veroeffentlichen bekommt den echten
# Hauptordner als Vermerk-Datei in IHREN Git-Ordner gelegt (eine Zeile;
# Schreiber: scripts/welle_merge.py:_make_isolated_candidate). Grund: der
# Elternordner ihres Git-Ordners ist ein Wegwerf-Ordner ohne Dateien und ohne
# Sperrtafel. Der Dateiname steht NUR hier — Schreiber und Leser nehmen ihn
# von dieser Stelle.
HAUPTORDNER_VERMERK = "ks_hauptordner"


def _git_umgebung():
    return {k: v for k, v in os.environ.items() if k not in _GIT_LEAK_VARS}


def _lese_hauptordner_vermerk(common):
    """Inhalt der Vermerk-Datei im Git-Ordner `common` — oder None (fehlt).

    Kein zweiter Git-Aufruf: `common` ist der schon gefundene Git-Ordner.
    Vorhanden-aber-unbrauchbar (unlesbar, leer, nicht laufwerks-absolut, kein
    Verzeichnis) bricht LAUT ab — kein stiller Rueckfall auf den gefundenen Ort.
    """
    pfad = common + "/" + HAUPTORDNER_VERMERK
    try:
        with open(pfad, encoding="utf-8") as fh:
            wert = _norm(fh.read())
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:
        raise StandortRegisterFehler(
            "Hauptordner-Vermerk %s unlesbar (%s: %s)"
            % (pfad, type(exc).__name__, exc))
    if not _standort_absolut(wert) or not os.path.isdir(wert):
        raise StandortRegisterFehler(
            "Hauptordner-Vermerk %s nennt %r - kein laufwerks-absolutes, "
            "vorhandenes Verzeichnis" % (pfad, wert))
    return wert


def _finde_bau_system_standort(start_file=__file__):
    """(main_root, dach, laufwerk) des Bau-Systems — ueber Git GEFUNDEN.

    Das ist die eine Stelle, an der das Bau-System seinen eigenen Ort bestimmt
    (W-ZIELBILD-ORT-1). Feste Reihenfolge, kein Alternativ-Zweig:
      1. eigener Baum = `code_root.repo_root(start_file)` — der Ort DIESER
         Datei, nie Arbeitsverzeichnis oder Umgebung;
      2. gemeinsamer Git-Ordner des eigenen Baums (im Hauptordner wie in jedem
         Arbeitsordner derselbe), Git-Variablen der Umgebung ausgeblendet;
         derselbe Aufruf nennt den Kopf des Arbeitsbaums — er MUSS der
         eigene Baum sein (kein KS-Baum ohne Git in fremdem Bestand);
      3. Vermerk-Datei darin (nur die Pruef-Kopie traegt eine) — sonst der
         Elternordner des Git-Ordners.
    Jede Abweichung bricht LAUT ab (StandortRegisterFehler): git fehlt oder
    laeuft in die Zeitgrenze, kein Git-Bestand, Git-Ordner bare/ausgelagert,
    Vermerk unbrauchbar. Kein Rueckfall auf Tabelle, Literal oder Umgebung —
    ein still angenommener Ort waere nach einem Umzug genau der falsche (H2).
    `start_file` ist Test-Naht (Vorgabe: diese Datei).
    """
    eigener = code_root.repo_root(start_file)
    try:
        out = subprocess.run(
            ["git", "-C", eigener, "rev-parse", "--path-format=absolute",
             "--git-common-dir", "--show-toplevel"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=GIT_FINDE_TIMEOUT, env=_git_umgebung(), **_GIT_FENSTERLOS)
    except (OSError, subprocess.SubprocessError) as exc:
        raise StandortRegisterFehler(
            "Hauptordner nicht bestimmbar: git nicht ausfuehrbar (%s: %s) - "
            "eigener Baum %s; noetig ist Git >= 2.31.0"
            % (type(exc).__name__, exc, eigener))
    zeilen = out.stdout.splitlines()
    if out.returncode != 0 or len(zeilen) != 2 or not all(
            z.strip() for z in zeilen):
        raise StandortRegisterFehler(
            "Hauptordner nicht bestimmbar: git rev-parse --git-common-dir "
            "--show-toplevel scheitert (rc=%s, %s) - eigener Baum %s; noetig "
            "ist Git >= 2.31.0"
            % (out.returncode, out.stderr.strip()[:200], eigener))
    common, toplevel = _norm(zeilen[0]), _norm(zeilen[1])
    # Der Git-Bestand um diese Datei muss der EIGENE Baum sein. Liegt ein
    # KS-Baum ohne eigenes Git als Unterordner in einem fremden Bestand, faende
    # der Aufruf sonst STILL dessen Ordner (Audit R1). Vergleich wie
    # `ist_produktions_main_root`: realpath + normcase.
    if os.path.normcase(os.path.realpath(toplevel)) \
            != os.path.normcase(os.path.realpath(eigener)):
        raise StandortRegisterFehler(
            "Hauptordner nicht bestimmbar: der eigene Baum %s ist nicht der "
            "Kopf seines Git-Arbeitsbaums (Git nennt %s) - er liegt ohne "
            "eigenes Git in einem fremden Bestand" % (eigener, toplevel))
    if os.path.basename(common) != ".git" or not os.path.isdir(common):
        raise StandortRegisterFehler(
            "Hauptordner nicht bestimmbar: gemeinsamer Git-Ordner %r ist kein "
            "Verzeichnis namens .git (bare/ausgelagert)" % common)
    main_root = _lese_hauptordner_vermerk(common)
    if main_root is None:
        main_root = _norm(os.path.dirname(common))
    dach, laufwerk = _dach_teile(main_root)
    if not _standort_absolut(main_root) or not dach:
        raise StandortRegisterFehler(
            "Hauptordner nicht bestimmbar: %r ist kein laufwerks-absoluter "
            "Ordner unterhalb der Laufwerkswurzel" % main_root)
    return main_root, dach, laufwerk


def _dach_teile(main_root: str):
    """(dach, laufwerk) eines absoluten Hauptordner-Pfads, klein geschrieben."""
    posix = main_root.startswith("/")
    return (main_root[1 if posix else 3:].lower(),
            "" if posix else main_root[:2].lower())


# --- abgeleitete Orte (W-KSBAU-2, K6 A) --------------------------------------

@dataclass(frozen=True)
class SystemOrte:
    """Die aus der Ort-Einstellung (oder der Lage des Hauptordners)
    abgeleiteten Orte samt Herkunft."""

    system_ort: str
    hauptordner: str
    arbeitsordner_dach: str
    fremd_ordner: str
    installierte_kopie: str
    herkunft: dict          # {ort: QUELLE_*}
    meldungen: tuple

    def als_zeilen(self) -> list:
        return ["%-18s %s  (%s)" % (n, getattr(self, n), self.herkunft[n])
                for n in ORT_NAMEN]


def _abgeleiteter_ort(name: str, parameter, env_namen: tuple, env: dict,
                      abgeleitet: str, ort, herkunft: dict,
                      meldungen: list) -> str:
    """Parameter > spezifische Variable > Ableitung. Ausdrueckliche Werte
    muessen Verzeichnisse sein; die Ableitung ist reine Adressbildung (die
    installierte Kopie gibt es z.B. noch nicht)."""
    if parameter is not None:
        wert = _norm(parameter)
        _pruefe_wert(name, wert, QUELLE_PARAMETER)
        herkunft[name] = QUELLE_PARAMETER
        return wert
    aus_env, env_name = _aus_umgebung(env_namen, env, meldungen, name)
    if aus_env is not None:
        _pruefe_wert(name, aus_env, "Umgebung %s" % env_name)
        herkunft[name] = QUELLE_UMGEBUNG
        if ort is not None and (_vergleichsform(aus_env)
                                != _vergleichsform(abgeleitet)):
            _melde_widerspruch(name, env, env_namen, aus_env, ort,
                               "abgeleitet waere %r" % abgeleitet, meldungen)
        return aus_env
    herkunft[name] = QUELLE_VORGABE if ort is None else QUELLE_SYSTEM_ORT
    return abgeleitet


def _abgeleiteter_hauptordner(ort) -> str:
    """Ohne Einstellung die gefundene Lage. Mit Einstellung `<Ort>/Bau_System`,
    solange es ihn gibt oder `<Ort>/kalter-stern/_haupt` fehlt; sonst dieser."""
    if ort is None:
        return _BAU_SYSTEM_MAIN_ROOT
    return grundkopie_ort(_ort_pfad(ort, HAUPTORDNER_NAME),
                          _ort_pfad(_ort_pfad(ort, PAPIER_ORDNERNAME), KLON_PAAR[1]))


def _hauptordner_vorgabe(ort, parameter) -> str:
    """Wie `_abgeleiteter_hauptordner`; bei gesetztem Parameter wird die Platte nicht gefragt."""
    if ort is not None and parameter is not None:
        return _ort_pfad(ort, HAUPTORDNER_NAME)
    return _abgeleiteter_hauptordner(ort)


# --- alte und neue Orte (W-KSBAU-6 B'8.1) -------------------------------------

def pfad_steht(pfad) -> bool:
    """Steht der Pfad (auch als toter Verweis)? Fehlend ist False; nicht lesbar ist WurzelFehler,
    nie "fehlt"."""
    try:
        os.lstat(pfad)
    except (FileNotFoundError, NotADirectoryError):
        return False
    except OSError as exc:
        raise WurzelFehler("Pfad %s nicht lesbar (%s: %s)" % (pfad, type(exc).__name__, exc)) from exc
    return True


def ordner_steht(pfad) -> bool:
    """Steht dort ein Ordner? Fehlend und gewoehnliche Datei sind False; toter Verweis, unlesbarer
    Eintrag und unlesbares Ziel sind WurzelFehler mit Pfad, nie "fehlt"."""
    if not pfad_steht(pfad):
        return False
    try:
        return stat.S_ISDIR(os.stat(pfad).st_mode)
    except (FileNotFoundError, NotADirectoryError) as exc:
        raise WurzelFehler("Pfad %s ist ein toter Verweis (Ziel fehlt)" % pfad) from exc
    except OSError as exc:
        raise WurzelFehler("Pfad %s nicht lesbar (%s: %s)" % (pfad, type(exc).__name__, exc)) from exc


def grundkopie_ort(alt: str, neu) -> str:
    """Massstab ist ein echter Klon (`.git`), nicht der blosse Ordner: `neu` nur, wenn er einer ist und
    `alt` keiner. Sonst `alt`, auch bei zwei Klonen oder unlesbarem `.git` (`neu` darf None sein)."""
    if neu is None:
        return alt
    try:
        nur_neu = pfad_steht(os.path.join(neu, ".git")) and not pfad_steht(os.path.join(alt, ".git"))
    except WurzelFehler:
        return alt
    return neu if nur_neu else alt


def code_grundkopie(ablage, *, system_ort=None, env=None) -> str:
    """ks-bau-Grundkopie zur Fremd-Ablage, Regel wie `grundkopie_ort`; der neue Ort gilt nur zur
    abgeleiteten Ablage."""
    alt = _ort_pfad(_ort_pfad(_norm(ablage), CODE_ORDNERNAME), KLON_PAAR[1])
    if ticket_orte(PAPIER_ORDNERNAME, KLON_PAAR[1], ablage, system_ort=system_ort, env=env)[1] is None:
        return alt
    neu = _ort_pfad(neues_dach(CODE_ORDNERNAME, system_ort=system_ort, env=env), KLON_PAAR[1])
    return grundkopie_ort(alt, neu)


def grundkopie_orte_je(*, system_ort=None, env=None) -> tuple:
    """(Orte des Hauptordners, Orte der Werkzeug-Kopie), je alt und neu, ob vorhanden oder nicht."""
    orte = systemorte(system_ort=system_ort, env=env)
    traeger = orte.system_ort
    haupt = (_ort_pfad(traeger, HAUPTORDNER_NAME),
             _ort_pfad(_ort_pfad(traeger, PAPIER_ORDNERNAME), KLON_PAAR[1]),
             orte.hauptordner)
    kopie = (_ort_pfad(_ort_pfad(orte.fremd_ordner, CODE_ORDNERNAME), KLON_PAAR[1]),
             _ort_pfad(_ort_pfad(traeger, CODE_ORDNERNAME), KLON_PAAR[1]))
    return tuple(dict.fromkeys(haupt)), kopie


@dataclass(frozen=True)
class Grundkopien:
    """Die zwei Grundkopien (jetzt) und alle Orte, an denen sie je liegen koennen."""

    system_ort: str
    hauptordner: str
    werkzeug_kopie: str
    haupt_orte: tuple
    kopie_orte: tuple


ORTS_HANDGRIFF = "Handgriff: KS_SYSTEM_ORT als Benutzer-Variable setzen und ein neues Fenster oeffnen"


def grundkopien(*, env=None, klone=False) -> Grundkopien:
    """Die eine Ortsregel fuer alles, was einen Ort der Grundkopien weitergibt (Rechte, Wecker, Aufgaben):
    allein `KS_SYSTEM_ORT` des laufenden Prozesses und die Regel alt/neu. Andere Orts-Variablen des
    Aufrufers (`KS_MAIN_ROOT`, `MAIN_ROOT`, `REPO_ROOT`, `KS_FREMD_ABLAGE`) zaehlen nicht.

    `klone=True`, wenn die Orte selbst ausgegeben oder eingetragen werden: dann muss an beiden ein Klon
    stehen. Wer nur alte Pfade ersetzt, braucht das nicht (ein verlassener Ort ist gerade der Anlass)."""
    env = os.environ if env is None else env
    nur = {n: env[n] for n in ENV_SYSTEM_ORT if (env.get(n) or "").strip()}
    if not nur:
        raise WurzelFehler("Grundkopien nicht bestimmbar: KS_SYSTEM_ORT fehlt in diesem Fenster. %s"
                           % ORTS_HANDGRIFF)
    orte = systemorte(env=nur)
    kopie = code_grundkopie(orte.fremd_ordner, env=nur)

    def ziel(pfad):
        return os.path.normcase(os.path.realpath(pfad))

    if ziel(orte.hauptordner) == ziel(kopie):
        raise WurzelFehler("Grundkopien nicht bestimmbar: Hauptordner und Werkzeug-Kopie sind derselbe Ort %s. "
                           "%s" % (kopie, ORTS_HANDGRIFF))
    for pfad in (orte.hauptordner, kopie) if klone else ():
        if not pfad_steht(os.path.join(pfad, ".git")):
            raise WurzelFehler("Grundkopien nicht bestimmbar: an %s steht kein Klon. %s" % (pfad, ORTS_HANDGRIFF))
    haupt_orte, kopie_orte = grundkopie_orte_je(env=nur)
    return Grundkopien(orte.system_ort, orte.hauptordner, kopie, haupt_orte, kopie_orte)


def nennt_grundkopie(pfad) -> bool:
    """Kann `pfad` in einer Grundkopie liegen (alter oder neuer Ordnername)? Ohne Ortsvariable beantwortbar:
    nein heisst, kein Umzug beruehrt ihn."""
    teile = [t.casefold() for t in re.split(r"[/\\]+", str(pfad).strip('"')) if t]
    paare = {(PAPIER_ORDNERNAME, KLON_PAAR[1]), (CODE_ORDNERNAME, KLON_PAAR[1])}
    return HAUPTORDNER_NAME.casefold() in teile or any(p in paare for p in zip(teile, teile[1:]))


def neues_dach(projekt: str, *, system_ort=None, env=None):
    """`<Ort>/<projekt>` - nur bei ausdruecklich gesetztem Ort (Parameter oder
    `KS_SYSTEM_ORT`), sonst None (kein neuer Ort)."""
    env = os.environ if env is None else env
    ort, _quelle = _system_ort(system_ort, env, [])   # Leer-Meldung traegt systemorte()
    return None if ort is None else _ort_pfad(ort, projekt)


def umzug_aktiv(projekt: str, *, system_ort=None, env=None) -> bool:
    """Sollen NEUE Ordner des Projekts am neuen Ort entstehen? Allein der
    Eintrag `<Ort>/_betrieb/umzug/<projekt>.json` entscheidet; er wird jedes Mal
    neu gelesen. Fehlt er: False. Vorhanden, aber unbrauchbar: WurzelFehler."""
    env = os.environ if env is None else env
    ort, _quelle = _system_ort(system_ort, env, [])
    if ort is None:
        return False
    pfad = _ort_pfad(_ort_pfad(ort, UMZUG_REL), projekt + ".json")
    if not pfad_steht(pfad):
        return False
    try:
        with open(pfad, encoding="utf-8") as fh:
            daten = json.load(fh)
    except (OSError, ValueError) as exc:
        raise WurzelFehler("Schalter-Eintrag %s unlesbar (%s: %s)"
                           % (pfad, type(exc).__name__, exc)) from exc
    if (not isinstance(daten, dict) or type(daten.get("version")) is not int
            or daten["version"] != UMZUG_VERSION or daten.get("projekt") != projekt
            or daten.get("neue_ordner") not in ("neu", "alt")):
        raise WurzelFehler(
            'Schalter-Eintrag %s unbrauchbar: erwartet {"version": %d, "projekt": "%s", '
            '"neue_ordner": "neu"|"alt"}, gelesen %r' % (pfad, UMZUG_VERSION, projekt, daten))
    return daten["neue_ordner"] == "neu"


def _dach_mit_neuem_ort(dach: str, abgeleitet: str) -> bool:
    """Gehoert zum wirksamen alten Dach ein neuer Ort? Nur beim abgeleiteten Dach selbst."""
    return _vergleichsform(dach) == _vergleichsform(abgeleitet)


def ticket_orte(projekt: str, nr, altes_dach, *, system_ort=None, env=None):
    """(alt, neu) des Ticket-Ordners; `neu` ist None, wenn es keinen neuen Ort gibt.

    `projekt` ist `ks-bau` (Code, `altes_dach` = Basis der Ticket-Ordner, alt
    `<dach>/<nr>`) oder `kalter-stern` (Papier, `altes_dach` = Fremd-Ablage, alt
    `<dach>/kalter-stern/<nr>`). Neu ist `<Ort>/<projekt>/<nr>`, aber nur, wenn
    `altes_dach` das aus dem Ort abgeleitete alte Dach selbst ist: Proben, Tests und
    Klone mit eigener Basis (auch unter dem Dach) lesen den neuen Ort nie mit.
    """
    nr = str(nr)
    papier = projekt == PAPIER_ORDNERNAME
    dach = _norm(altes_dach)
    alt = _ort_pfad(_ort_pfad(dach, PAPIER_ORDNERNAME) if papier else dach, nr)
    env = os.environ if env is None else env
    ort, _quelle = _system_ort(system_ort, env, [])
    if ort is None:
        return alt, None
    abgeleitet = _ort_pfad(ort, HAUPTORDNER_NAME) + (FREMD_ENDUNG if papier else DACH_ENDUNG)
    if not _dach_mit_neuem_ort(dach, abgeleitet):
        return alt, None
    return alt, _ort_pfad(_ort_pfad(ort, projekt), nr)


def ticket_ordner(projekt: str, nr, altes_dach, *, system_ort=None, env=None) -> str:
    """Der EINE Ticket-Ordner: der vorhandene; steht keiner, der Soll-Ort nach dem
    Schalter des Projekts; stehen beide, lauter Abbruch."""
    alt, neu = ticket_orte(projekt, nr, altes_dach, system_ort=system_ort, env=env)
    if neu is None:
        return alt
    vorhanden = [p for p in (alt, neu) if pfad_steht(p)]
    if len(vorhanden) > 1:
        raise WurzelFehler(
            "Ticket-Ordner zu #%s steht an beiden Orten: %s UND %s - von Hand klaeren, "
            "nichts wird geraten." % (nr, alt, neu))
    if vorhanden:
        return vorhanden[0]
    return neu if umzug_aktiv(projekt, system_ort=system_ort, env=env) else alt


def hauptordner_ort(*, system_ort=None, hauptordner=None, env=None) -> str:
    """Nur der Hauptordner: Vorrang-Kette und Widerspruchsmeldung wie in
    :func:`systemorte`, ohne Dach und Fremd-Ordner zu lesen oder zu pruefen.
    Meldungen gehen auf stderr. `env` ist Test-Naht."""
    env = os.environ if env is None else env
    meldungen: list = []
    ort, _quelle = _system_ort(system_ort, env, meldungen)
    wert = _abgeleiteter_ort("hauptordner", hauptordner, ENV_STATE_ROOT, env,
                             _hauptordner_vorgabe(ort, hauptordner), ort, {}, meldungen)
    _warne(meldungen)
    return wert


def systemorte(*, system_ort=None, hauptordner=None, arbeitsordner_dach=None,
               fremd_ordner=None, env=None) -> SystemOrte:
    """Hauptordner, Arbeitsordner-Dach, Fremd-Ordner und installierte Kopie.

    Mit Einstellung liegen sie unter dem Ort; ohne gilt die ueber Git gefundene
    Lage des Hauptordners (`system_ort` ist dann dessen Elternordner). Dach und
    Fremd-Ordner haengen an diesem abgeleiteten Hauptordner, NICHT an
    ``KS_MAIN_ROOT``/``MAIN_ROOT``; mit Einstellung haengen sie weiter am alten
    Namen ``<Ort>/Bau_System``, auch wenn die Grundkopie umbenannt ist. Dasselbe gilt
    ohne Einstellung fuer die gefundene Lage ``<Ort>/kalter-stern/_haupt`` (nicht unter
    ``*.fremd``): Ort ist dann ``<Ort>``. Die installierte Kopie hat keine eigene
    Variable. `env` ist Test-Naht.
    """
    env = os.environ if env is None else env
    herkunft: dict = {}
    meldungen: list = []
    ort, quelle = _system_ort(system_ort, env, meldungen)
    basis = _hauptordner_vorgabe(ort, hauptordner)
    namens_basis = basis if ort is None else _ort_pfad(ort, HAUPTORDNER_NAME)
    if ort is None:
        traeger = _norm(os.path.dirname(basis))
        # Umbenannte Grundkopie `<Ort>/kalter-stern/_haupt`: Dach und Ablage bleiben am alten Namen.
        ueber = _norm(os.path.dirname(traeger))
        if (tuple(basis.casefold().split("/")[-2:]) == (PAPIER_ORDNERNAME, KLON_PAAR[1])
                and not ueber.casefold().endswith(FREMD_ENDUNG)):
            traeger, namens_basis = ueber, _ort_pfad(ueber, HAUPTORDNER_NAME)
        herkunft["system_ort"] = herkunft["installierte_kopie"] = QUELLE_VORGABE
    else:
        traeger = ort
        herkunft["system_ort"] = quelle
        herkunft["installierte_kopie"] = QUELLE_SYSTEM_ORT
    haupt = _abgeleiteter_ort("hauptordner", hauptordner, ENV_STATE_ROOT, env,
                              basis, ort, herkunft, meldungen)
    dach = _abgeleiteter_ort(
        "arbeitsordner_dach", arbeitsordner_dach, ENV_ARBEITSORDNER_DACH, env,
        namens_basis + DACH_ENDUNG, ort, herkunft, meldungen)
    fremd = _abgeleiteter_ort("fremd_ordner", fremd_ordner, ENV_FREMD_ORDNER,
                              env, namens_basis + FREMD_ENDUNG, ort, herkunft,
                              meldungen)
    return SystemOrte(
        system_ort=traeger, hauptordner=haupt, arbeitsordner_dach=dach,
        fremd_ordner=fremd,
        installierte_kopie=_ort_pfad(traeger, INSTALLIERT_NAME),
        herkunft=herkunft, meldungen=tuple(meldungen))


_BAU_SYSTEM_MAIN_ROOT, BAU_SYSTEM_DACH, _BAU_SYSTEM_LAUFWERK = \
    _finde_bau_system_standort()
# Die Daecher sind Muster-Teile (`worktree_prefix_re` setzt sie in ein Regex); der
# Ort ist ein woertlicher Ordnername und wird deshalb geschuetzt —
# sonst traefe `01_Agent (Kopie)` den eigenen Arbeitsordner nicht, und ein `.`
# traefe fremde Ordner mit (Audit R1).
def _worktree_daecher(meldungen: list):
    """((laufwerk, dach), ...) des Hauptordners: aus `KS_SYSTEM_ORT`, sonst aus der
    gefundenen Lage. Mit Einstellung gelten beide Namen, `<Ort>/Bau_System` und
    `<Ort>/kalter-stern/_haupt`; der wirksame steht vorn. Ein ungueltiger Wert bricht
    laut ab, ein leerer landet in `meldungen`."""
    ort, _quelle = _system_ort(None, os.environ, meldungen)
    haupt = [_abgeleiteter_hauptordner(ort)]
    if ort is not None:
        haupt += [_ort_pfad(ort, HAUPTORDNER_NAME),
                  _ort_pfad(_ort_pfad(ort, PAPIER_ORDNERNAME), KLON_PAAR[1])]
    teile = (_dach_teile(p) for p in haupt)
    return tuple(dict.fromkeys((re.escape(laufwerk), re.escape(dach)) for dach, laufwerk in teile))


_WORKTREE_SYSTEM_ORT = tuple(os.environ.get(n) for n in ENV_SYSTEM_ORT)
try:
    _lade_meldungen: list = []
    _WORKTREE_DAECHER = _worktree_daecher(_lade_meldungen)
    if _lade_meldungen:
        _WORKTREE_DAECHER = None      # beim Gebrauch neu lesen und dort melden
except WurzelFehler:
    # Kein Ersatzwert: None heisst „beim Gebrauch neu lesen" — dort kommt
    # derselbe Fehler benannt an (CLI: exit 2) statt als Absturz beim Laden
    # bei Importeuren, die das Muster gar nicht brauchen.
    _WORKTREE_DAECHER = None
_PRODUKTIONS_MAIN_ROOTS = (_BAU_SYSTEM_MAIN_ROOT,)


def worktree_prefix_re():
    """Kompiliertes Prefix-Muster für den Hauptordner des KS-Baums.

    IGNORECASE (g:/G: beide). Ein leeres Daecher-Tupel kompiliert bewusst ein
    NIE-Treffer-Muster ((?!)) statt eines leer gemusterten Prefixes."""
    global _WORKTREE_DAECHER, _WORKTREE_SYSTEM_ORT
    # Der abgekoppelte Lauf uebernimmt die Orts-Variable erst nach dem Import.
    ort = tuple(os.environ.get(n) for n in ENV_SYSTEM_ORT)
    geaendert = ort != _WORKTREE_SYSTEM_ORT
    # Leeres Laufwerk liefert fuer POSIX genau einen fuehrenden Slash.
    daecher = _WORKTREE_DAECHER
    if daecher is None or geaendert:
        meldungen: list = []
        daecher = _worktree_daecher(meldungen)
        if geaendert:
            _WORKTREE_DAECHER = None if meldungen else daecher
            _WORKTREE_SYSTEM_ORT = ort
        for m in meldungen:
            print("[wurzeln] ⚠ " + m, file=sys.stderr)
    aeste = "|".join(drive + "/" + dach
                     for drive, dach in daecher) or r"(?!)"
    return re.compile(r"^(?:%s)/" % aeste, re.IGNORECASE)


# --- Repo-Namen des Code-Repos (#6506) ---------------------------------------
def code_repo_varianten(repo: str) -> tuple:
    """Alle gueltigen Schreibweisen von `[<Host>/]<Eigentuemer>/<Repo>`: fuer das Code-Repo beide Namen, sonst
    nur `repo`. Host und Eigentuemer bleiben stehen; eine Angabe mit Host passt nie auf eine ohne."""
    *vorn, name = repo.split("/")
    if len(vorn) not in (1, 2) or not all(vorn) or name.casefold() not in CODE_REPO_NAMEN:
        return (repo,)
    return tuple("/".join((*vorn, n)) for n in CODE_REPO_NAMEN)


def repo_passt(gefunden: str, erwartet: str) -> bool:
    """`<Eigentuemer>/<Repo>` ohne Gross-/Kleinschreibung; der Eigentuemer ist Pflicht."""
    return gefunden.casefold() in (r.casefold() for r in code_repo_varianten(erwartet))


def repo_namen_vergessen() -> None:
    """Gemerkte Repo-Namen verwerfen; die naechste :func:`repo_name_aktuell` fragt neu."""
    with _REPO_SPERRE:
        _REPO_GEMERKT.clear()


def repo_name_aktuell(repo, gh, *, ordner=None, fehler=WurzelFehler) -> str:
    """Aktueller Name des Repos, unmittelbar vor einer PR-Suche (#6506): GitHub leitet alte Namen um,
    `gh pr list --search` liefert unter ihnen aber still `[]`.

    `gh(args)` ist die gh-Naht des Aufrufers (Antwort als Text oder gelesenes JSON); ihre Fehler gehen
    unveraendert durch. Andere Repos als das Code-Repo kommen ohne Netz zurueck. Ohne `repo` gilt das Repo
    des Ordners `ordner` (sonst Arbeitsordner); `GH_REPO` liest diese Funktion nicht, wer ihm folgt, gibt es
    als `repo` an. Ein Host in `repo` steht auch vor dem Ergebnis. Eine unbrauchbare Antwort ist `fehler`;
    ein Rueckfall auf den alten Namen findet nicht statt.
    Wert 0,6 bis 1,1 s je Abfrage (Messung Bauplan, 2027-01-02): deshalb einmal je Prozess. Ein Dauerprozess
    leert den Merkspeicher je Takt (:func:`repo_namen_vergessen`), sonst suchte er nach einem Umbenennen
    still unter dem alten Namen weiter."""
    if repo is not None and len(code_repo_varianten(repo)) == 1:
        return repo
    schluessel = (("repo", code_repo_varianten(repo)[0].casefold()) if repo is not None     # beide Namen: ein Repo
                  else ("ordner", os.path.normcase(os.path.abspath(ordner or os.getcwd()))))
    with _REPO_SPERRE:
        if schluessel not in _REPO_GEMERKT:
            args = ["repo", "view", *([repo] if repo is not None else []), "--json", "nameWithOwner"]
            antwort = gh(args)
            try:
                daten = json.loads(antwort) if isinstance(antwort, str) else antwort
                name = daten["nameWithOwner"]
                if not _REPO_FORM.fullmatch(name):
                    raise ValueError("nameWithOwner hat nicht die Form <Eigentuemer>/<Repo>")
            except (ValueError, KeyError, TypeError) as exc:
                raise fehler("Aktueller Repo-Name nicht abfragbar (gh %s): unbrauchbare Antwort %.200r (%s)"
                             % (" ".join(args), antwort, exc)) from exc
            if repo is not None and repo.count("/") == 2:     # `nameWithOwner` nennt keinen Host
                name = "%s/%s" % (repo.split("/")[0], name)
            _REPO_GEMERKT[schluessel] = name
        return _REPO_GEMERKT[schluessel]


# --- Werkzeug-Klon erkennen und Loesch-Schutz (#5849) -------------------------
def _klon_endung(pfad) -> bool:
    return tuple(t.casefold() for t in Path(pfad).parts[-2:]) == KLON_PAAR


def _origin_adresse(pfad, *args):
    """(Exit, Ausgabe) eines lesenden git-Aufrufs in `pfad`; Form wie die git-Naht von herzschlag_umstellen."""
    try:
        p = subprocess.run(["git", "-C", str(pfad), *args], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL,
                           timeout=GIT_FINDE_TIMEOUT, env=_git_umgebung(), **_GIT_FENSTERLOS)
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, str(exc)
    return p.returncode, (p.stdout or "").strip()


def _origin_name(adresse: str) -> str:
    return re.split(r"[/:\\]", adresse.rstrip("/"))[-1].removesuffix(".git").casefold()


def ist_werkzeug_klon(pfad, git=None) -> bool:
    """Ist `pfad` der ks-bau-Klon? Ordner-Endung und `origin`-Name zaehlen, nie ein fester Pfad.

    git wird nur gefragt, wenn die Endung passt. Passt sie und ist die Herkunft nicht feststellbar:
    WurzelFehler - das ist kein "kein Klon"."""
    if not _klon_endung(pfad):
        return False
    return _herkunft_name(pfad, git) in CODE_REPO_NAMEN


def _herkunft_name(pfad, git=None) -> str:
    rc, adresse = (git or _origin_adresse)(pfad, "remote", "get-url", "origin")
    if rc != 0 or not adresse.strip():
        raise WurzelFehler("Herkunft (origin) von %s nicht feststellbar (git Exit %s); weder als Werkzeug-Kopie "
                           "noch als fremd behandelt. Nichts gestartet." % (pfad, rc))
    return _origin_name(adresse)


def loesch_schutz(werkzeug_ort, *, env=None, git=None) -> None:
    """Vor jedem Skript bzw. Kind, das aus dem Klon heraus raeumen kann: ohne `KS_SYSTEM_ORT`, oder wenn
    der Hauptordner die Kopie ist, fehlten Belege aus dem Hauptordner -> WurzelFehler.

    Passt die Endung und ist `origin` nicht lesbar: WurzelFehler, auch mit gesetztem Hauptordner."""
    if not ist_werkzeug_klon(werkzeug_ort, git):
        return
    env = os.environ if env is None else env
    if not any((env.get(name) or "").strip() for name in ENV_SYSTEM_ORT):
        raise WurzelFehler("Loesch-Schutz: Start aus der Werkzeug-Kopie %s ohne KS_SYSTEM_ORT; die Kopie "
                           "gaelte als Hauptordner. Nichts gestartet." % werkzeug_ort)
    orte = systemorte(env=env)
    _warne(list(orte.meldungen))
    if os.path.normcase(os.path.realpath(orte.hauptordner)) == os.path.normcase(os.path.realpath(str(werkzeug_ort))):
        raise WurzelFehler("Loesch-Schutz: der Hauptordner %s ist die Werkzeug-Kopie selbst (KS_SYSTEM_ORT, "
                           "KS_MAIN_ROOT, MAIN_ROOT pruefen). Nichts gestartet." % orte.hauptordner)


# --- Produktions-main-Erkenner (SYS-BAUSYSTEM-01 PE6, Workspace-Achse) -------
# Die Frage "ist dieser main_root der ECHTE Produktions-main oder eine
# Test-Fixture?" stand bisher als roher Ausdruck `main_root == DEFAULT_MAIN_ROOT`
# an vier operativen Stellen der Welle-Kette (Worktree-Ableitung B3,
# Bau-Freigabe-Worktree B4, Panel-Tor-Armierung B5/B6). An einem Fremd-`main` ist der
# rohe Vergleich falsch und die Tore fielen dort still auf test-skip. Kanonische
# Quelle ist der gefundene Bau-System-Ort (s.o.).
# BEWUSST NICHT aus den Daechern allein abgeleitet: ein Dach darf
# laufwerks-agnostisch sein (Zeichenklasse) und wuerde dann einen gleichnamigen
# Ordner auf einem fremden Laufwerk faelschlich als Produktion zaehlen —
# Produktions-Literal ist der EXAKTE main_root (gefunden).
# Daraus leiten sich die Veroeffentlichungs-Fassung, die state_root-Vorgabe und
# DEFAULT_MAIN_ROOT ab — eine Quelle, drei Namen (Vertrag §1: die Wurzeln sind
# begrifflich unabhaengig, fallen heute aber auf denselben Ort). Bewusst KEIN
# Env-Vorrang fuer DEFAULT_MAIN_ROOT (welle_merge vergleicht gegen diese nicht
# env-abhaengige Adresse); der Env-Vorrang KS_MAIN_ROOT/MAIN_ROOT
# der state_root-Kette bleibt unveraendert (_dreikette).
VEROEFFENTLICHTE_FASSUNG = _BAU_SYSTEM_MAIN_ROOT
STATE_ROOT_VORGABE = _BAU_SYSTEM_MAIN_ROOT
DEFAULT_MAIN_ROOT = _BAU_SYSTEM_MAIN_ROOT


def ist_produktions_main_root(main_root: str | None) -> str | None:
    """Kanonische Basis, wenn `main_root` ein echter Produktions-main ist.

    realpath+normcase-Vergleich (Alias-, Case- und Backslash-immun) gegen jeden
    ebenso normalisierten Eintrag aus _PRODUKTIONS_MAIN_ROOTS — Referenz-Muster:
    main_read.is_production_main_root (scripts/main_read.py:113-124), dort auf
    EINEN Root; hier mit Basis-Rueckgabe statt bool.
    Treffer -> der UNnormalisierte kanonische Eintrag (der gefundene
    Hauptordner), NIE der Eingabe-Pfad. Kein Treffer — tiefer Pfad, Fixture —
    oder OSError beim realpath: None
    (kein Falsch-Produktiv, fail-closed wie main_read.py:117).
    """
    if not main_root:
        return None
    try:
        echt = os.path.normcase(os.path.realpath(main_root))
    except OSError:
        return None
    for basis in _PRODUKTIONS_MAIN_ROOTS:
        try:
            ziel = os.path.normcase(os.path.realpath(basis))
        except OSError:
            continue  # ein unlesbarer Kandidat darf die anderen nicht verdecken
        if echt == ziel:
            return basis
    return None


# --- Wegwerf-Ort `_runtime/` (SYS-SCHLANK-01 E5d-1, #1399) --------------------
# EIN Ort, EIN Name: der Wegwerf-Ordner liegt kuenftig direkt am Wurzel-Ordner
# des Arbeitsbaums (`<workspace_root>/_runtime`), nicht mehr unter `plan/`.
# Vorher definierte jedes Werkzeug seinen Pfad selbst (u.a. `lauf_log._RUNTIME_DIR`,
# `langfuse_verlust_bericht._RUNTIME_DIR`); damit war derselbe Ort an vielen
# Stellen dezentral verankert. Grund (Plan E5d): `plan/` verschwindet aus dem
# versionierten Baum — ein ignorierter Ordner darin zoege den alten Pfad-Zweig mit.
RUNTIME_ORDNER = "_runtime"
PRAXIS_LAUF_ORDNER = "praxis_lauf"


def runtime_pfad(workspace_root, *teile) -> Path:
    """Der Wegwerf-Ort des Arbeitsbaums: `<workspace_root>/_runtime/<teile…>`.

    `workspace_root` ist die Wurzel, unter der der Aufrufer heute seinen Pfad
    bildet (Repo-Root/Worktree — die Wahl bleibt beim Aufrufer, nur der
    Unterpfad ist hier zentral). Ein Aufruf ohne `teile` liefert den Ordner
    selbst.

    Der Ordner wird hier NICHT angelegt: Ob ein Aufrufer `mkdir` braucht,
    entscheidet sein eigener Schreib-Vertrag (manche lesen nur). Stilles
    Anlegen waere ein Nebeneffekt beim bloßen Adressbilden.

    Rueckgabe als `pathlib.Path`: die Aufrufer rechnen heute mit `/`-Verkettung
    und `str(...)`; ein `str` wuerde jeden von ihnen zu einem Umbau zwingen.
    """
    return Path(workspace_root, RUNTIME_ORDNER, *teile)


def porcelain_dirty_paths(porcelain_stdout: str) -> list[tuple[str, str]]:
    """`git status --porcelain`-stdout → Liste (pfad, xy) getrackt-dirty.

    Der EINE Ort für die ??-Suppression (untracked blockt keinen ff-push) —
    hygiene_checks.check_8 konsolidiert hierauf (W-PC-BoardHyg-1, keine dritte
    Kopie). Reiner Parser (kein Subprozess), damit alle Aufrufer (git_frische,
    check_8, Graph-Plan-Tor) denselben Filter teilen ohne Ausführungs-Kopplung.
    (W-ABBAU-3 E3: umgezogen aus session_briefing.py, dort per Rueck-Import.)"""
    befunde: list[tuple[str, str]] = []
    for line in porcelain_stdout.splitlines():
        if not line.strip():
            continue
        xy, path = line[:2], line[3:]
        if xy == "??":   # untracked -> blockiert ff-push nicht
            continue
        befunde.append((path, xy.strip()))
    return befunde


def main(argv=None) -> int:
    """Anzeige-Lauf: zeigt, was hier und jetzt herauskaeme, und woher.

    Kein Bau-Schritt haengt daran — der Aufloeser ist eine Bibliothek. Dieser
    Einstieg existiert, damit die Vorrang-Kette ohne Testlauf sichtbar ist.
    """
    # Bewusst HIER und nicht auf Modulebene: `reconfigure` ist globaler
    # Zustand. Ein Modul, das beim blossen Import die Ausgabe seines Aufrufers
    # umstellt, ist ein Nebeneffekt-Import — genau die Bauart, gegen die A5
    # gebaut wurde.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    import argparse
    p = argparse.ArgumentParser(description="Wurzel-Aufloeser (S0-2) — zeigt "
                                            "die fuenf Wurzeln, die "
                                            "abgeleiteten Orte + Herkunft.")
    for n in WURZEL_NAMEN:
        p.add_argument("--" + n.replace("_", "-"), default=None)
    p.add_argument("--system-ort", default=None)
    a = p.parse_args(argv)
    try:
        w = aufloesen(__file__, control_root=a.control_root,
                      workspace_root=a.workspace_root,
                      test_root=a.test_root, state_root=a.state_root,
                      papier_root=a.papier_root, system_ort=a.system_ort)
        o = systemorte(system_ort=a.system_ort)
    except WurzelFehler as exc:
        print("[wurzeln] 🔴 %s" % exc, file=sys.stderr)
        return 2
    for zeile in w.als_zeilen():
        print("[wurzeln] " + zeile)
    for zeile in o.als_zeilen():
        print("[ort] " + zeile)
    # beide Laeufe lesen dieselbe Einstellung: gleiche Meldung nur einmal
    for m in dict.fromkeys(w.meldungen + o.meldungen):
        print("[wurzeln] ⚠ " + m, file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
