"""Git-Schicht der Ort-Unabhaengigkeit (W-KSBAU-8, Etappe 8.2, Ticket #3608).

Laien-Ebene: Die Arbeitsordner des Systems merken sich ihren Haupt-Ordner mit
einem festen Pfad. Zieht das System um, laufen sie nicht mehr, und der
Commit-Hook faellt STILL aus. Dieses Skript stellt beides auf relative Pfade um,
damit ein Umzug nichts mehr kaputt macht.

Technik: `soll_ist()` liest nur; `anwenden()` prueft zuerst ALLE Eintraege unter
`.git/worktrees/*` (Datei `gitdir`, nur Dateien lesen, kein git-Aufruf; bricht ab, wenn einer nicht
eigen/gesund ist), setzt `worktree.useRelativePaths`, ruft
`git worktree repair --relative-paths` (Rueckweg `--no-relative-paths`) mit
AUSDRUECKLICHEN Pfaden genau dieser eigenen, gesunden Arbeitsordner und setzt
`core.hooksPath` auf das relative `scripts/githooks`. Messbasis: Ticket-Kommentar
#3608 (8.0 (a), (b)).

`core.hooksPath` bleibt auch beim Rueckweg relativ: Der Rueckweg betrifft nur die
Verweise zwischen Arbeitsordner und Hauptordner (8.2 "rueckholbar:
--no-relative-paths"); ein absoluter hooksPath faellt nach einem Umzug still aus
(8.0 (b)) und ist nie ein Soll.

Schreibt ausschliesslich in die `.git`-Verwaltung des uebergebenen Hauptordners
und der dort registrierten Arbeitsordner. Gegen den echten Hauptordner verweigert
`anwenden` ohne `--ja-echt` (der echte Einsatz ist #3517).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import subprocess
import sys

try:
    from scripts import wurzeln
except ImportError:  # Aufruf als `python scripts/ks_ort_git.py`
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from scripts import wurzeln
from scripts.start_hilfe import verborgen_kwargs  # noqa: E402

HOOKS_PFAD_REL = "scripts/githooks"
KONFIG_RELATIV = "worktree.useRelativePaths"
# Quelle: git-Release 2.48 (Option `git worktree repair --relative-paths`).
# Konsequenz: aeltere git-Versionen kennen sie nicht; dann bricht anwenden laut
# ab (kein stiller Absolut-Fallback), Rueckfall von Hand: `git worktree repair <pfade>`.
GIT_MIN_RELATIV = (2, 48)
_GIT_TIMEOUT = 120  # Test-/Betriebs-Wartezeit, kein Produkt-Limit; Lauf ohne Netz
# Quelle: git-Doku "Environment Variables" (Repository-Orte). Konsequenz: ein von aussen gesetzter
# Hook-/Worktree-Kontext (z. B. beim Aufruf aus einem Hook) lenkt keinen git-Aufruf dieser
# Skripte auf ein fremdes Repo. EINE Liste fuer ks_ort_git, ks_aussen_bindungen und ks_umzugs_probe.
GIT_UMGEBUNG_RAUS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR",
                     "GIT_PREFIX", "GIT_OBJECT_DIRECTORY", "GIT_NAMESPACE")
_ABSOLUT_RE = re.compile(r"^([A-Za-z]:[\\/]|[\\/])")


class OrtGitFehler(RuntimeError):
    """Laut benannter Abbruch der Git-Schicht. `schritte`: schon geschriebene Einstellungen (Teiländerung),
    damit der Rückweg vollständig ist; leer = vor dem ersten Schreiben abgebrochen."""

    def __init__(self, text, schritte=None):
        super().__init__(text)
        self.schritte = list(schritte or [])


def git_umgebung() -> dict:
    """Prozess-Umgebung ohne die Repository-Ort-Variablen (`GIT_UMGEBUNG_RAUS`)."""
    return {k: v for k, v in os.environ.items() if k not in GIT_UMGEBUNG_RAUS}


_umgebung = git_umgebung


def git_lauf(args: list, cwd: str, *, extra_env: dict | None = None, timeout: int = _GIT_TIMEOUT,
             stdin_zu: bool = True):
    """EINZIGER git-Aufruf der Ort-Skripte (ks_ort_git, ks_aussen_bindungen, ks_umzugs_probe):
    setzt `git_umgebung()` immer; `extra_env` kommt nur obendrauf (z. B. GIT_TRACE, kein Repo-Ort).
    Rueckgabe: `subprocess.CompletedProcess`; Fehler beim Start/Zeitueberschreitung laufen als
    OSError/SubprocessError zum Aufrufer, der sie mit seinem Fehler-Typ benennt."""
    env = git_umgebung()
    for k, v in (extra_env or {}).items():
        if k in GIT_UMGEBUNG_RAUS:
            raise OrtGitFehler("extra_env darf den Repository-Ort nicht setzen: %s" % k)
        env[k] = v
    return subprocess.run(["git"] + [str(a) for a in args], cwd=cwd, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env, timeout=timeout,
                          stdin=subprocess.DEVNULL if stdin_zu else None, **verborgen_kwargs())


def _git(args: list, cwd: str, *, pruefen: bool = True):
    try:
        p = git_lauf(args, cwd)
    except FileNotFoundError as exc:
        raise OrtGitFehler("git nicht gefunden: %s" % exc) from exc
    if pruefen and p.returncode != 0:
        raise OrtGitFehler("git %s in %s: rc=%s %s" % (
            " ".join(args), cwd, p.returncode, (p.stderr or p.stdout).strip()))
    return p


def _ist_absolut(pfad: str) -> bool:
    return bool(_ABSOLUT_RE.match(pfad.strip()))


def git_version() -> tuple:
    out = _git(["--version"], os.getcwd()).stdout
    m = re.search(r"(\d+)\.(\d+)", out)
    if not m:
        raise OrtGitFehler("git-Version nicht lesbar: %r" % out)
    return int(m.group(1)), int(m.group(2))


def _unter(pfad: str, ort: str) -> bool:
    p, o = _norm(pfad), _norm(ort)
    return p == o or p.startswith(o.rstrip("\\/") + os.sep)


def ort_von(hauptordner: str, ort: str | None = None) -> str:
    """Der Ort des Systems; nur was darunter liegt, gilt als eigen. Ein uebergebener `ort` gilt.
    Vorgabe: Elternordner des Hauptordners (Quelle: Wurzel-Vertrag, Hauptordner liegt direkt im Ort).
    Einzige Ausnahme: genau die Grundkopie `<Ort>/ks-bau/_haupt` oder `<Ort>/kalter-stern/_haupt`
    zum ausdruecklich gesetzten Ort (`KS_SYSTEM_ORT`); dann gilt `<Ort>`."""
    if ort is not None:
        return os.path.abspath(ort)
    haupt = os.path.abspath(hauptordner)
    try:
        for projekt in (wurzeln.CODE_ORDNERNAME, wurzeln.PAPIER_ORDNERNAME):
            dach = wurzeln.neues_dach(projekt)
            if dach is not None and _norm(haupt) == _norm(dach + "/" + wurzeln.KLON_PAAR[1]):
                return os.path.dirname(os.path.dirname(haupt))
    except wurzeln.WurzelFehler as exc:
        raise OrtGitFehler(str(exc)) from exc
    return os.path.dirname(haupt)


def _lies_zeile(datei: str):
    """Erste Zeile oder None (fehlt/unlesbar/leer)."""
    try:
        with open(datei, encoding="utf-8", errors="replace") as f:
            z = f.readline().strip()
    except OSError:
        return None
    return z or None


def _loese_auf(wert: str, basis: str) -> str:
    """Absoluter Pfad eines Verweises; relative Verweise gelten ab `basis`."""
    return os.path.abspath(wert if _ist_absolut(wert) else os.path.join(basis, wert))


def eintraege(hauptordner: str, *, ort: str | None = None) -> list:
    """ALLE Eintraege unter `<hauptordner>/.git/worktrees/*`, ohne jeden Filter (auch
    prunable, auch mit fehlender/beschaedigter `.git`-Datei). Je Eintrag:
    name, gitdir_roh (None = fehlt/unlesbar), ordner (aufgeloester Arbeitsordner oder
    None), eigen (liegt unter dem Ort), probleme (Liste von Gruenden, leer = gesund).
    Nur lesend."""
    erg = []
    wt = os.path.join(hauptordner, ".git", "worktrees")
    if not os.path.isdir(wt):
        return erg
    ort = ort_von(hauptordner, ort)
    gesehen = {}
    for name in sorted(os.listdir(wt)):
        edir = os.path.join(wt, name)
        e = {"name": name, "gitdir_roh": None, "ordner": None, "eigen": False, "probleme": []}
        erg.append(e)
        if not os.path.isdir(edir):
            e["probleme"].append("Eintrag ist kein Ordner")
            continue
        roh = _lies_zeile(os.path.join(edir, "gitdir"))
        e["gitdir_roh"] = roh
        if roh is None:
            e["probleme"].append("gitdir fehlt oder ist nicht lesbar, Arbeitsordner nicht zuzuordnen")
            continue
        ziel_git = _loese_auf(roh, edir)
        ordner = os.path.dirname(ziel_git)
        e["ordner"] = ordner
        e["eigen"] = _unter(ordner, ort)
        if not e["eigen"]:
            e["probleme"].append("Arbeitsordner ausserhalb des Orts registriert")
        key = _norm(ordner)
        if key in gesehen:
            e["probleme"].append("Arbeitsordner nicht eindeutig (auch von Eintrag %s genannt)" % gesehen[key])
        gesehen.setdefault(key, name)
        if not os.path.isdir(ordner):
            e["probleme"].append("Arbeitsordner fehlt am registrierten Ort")
        else:
            z = _lies_zeile(os.path.join(ordner, ".git")) if os.path.isfile(os.path.join(ordner, ".git")) else None
            if z is None or not z.startswith("gitdir:"):
                e["probleme"].append(".git-Datei im Arbeitsordner fehlt oder ist beschaedigt")
    return erg


def probleme(hauptordner: str, *, ort: str | None = None) -> list:
    """Menschenlesbare Liste aller Eintrags-Probleme (leer = jeder Eintrag eigen und gesund)."""
    return ["%s: %s (%s)" % (e["name"], g, e["ordner"] or "Ordner unbekannt")
            for e in eintraege(hauptordner, ort=ort) for g in e["probleme"]]


def eigene_gesunde_ordner(hauptordner: str, *, ort: str | None = None) -> list:
    """Arbeitsordner aller Eintraege, die eigen und gesund sind."""
    return [e["ordner"] for e in eintraege(hauptordner, ort=ort) if e["ordner"] and not e["probleme"]]


def verweise(hauptordner: str, *, ort: str | None = None) -> list:
    """[(beschreibung, roh, aufgeloest)] ALLER gitdir-Verweise beider Richtungen: jede
    `.git/worktrees/*/gitdir` und die `.git`-Datei jedes genannten Arbeitsordners, ohne
    Verengung auf eigene/gesunde Ordner."""
    erg = []
    wt = os.path.join(hauptordner, ".git", "worktrees")
    for e in eintraege(hauptordner, ort=ort):
        if e["gitdir_roh"] is not None:
            erg.append(("Haupt->Arbeitsordner %s" % e["name"], e["gitdir_roh"],
                        _loese_auf(e["gitdir_roh"], os.path.join(wt, e["name"]))))
        g = os.path.join(e["ordner"], ".git") if e["ordner"] else None
        if g and os.path.isfile(g):
            z = _lies_zeile(g)
            if z is not None:
                if z.startswith("gitdir:"):
                    z = z[len("gitdir:"):].strip()
                erg.append(("Arbeitsordner %s->Haupt" % e["name"], z, _loese_auf(z, e["ordner"])))
    return erg


def _konfig(hauptordner: str, schluessel: str):
    p = _git(["config", "--local", "--get", schluessel], hauptordner, pruefen=False)
    return p.stdout.strip() if p.returncode == 0 else None


def soll_ist(hauptordner: str, *, relativ: bool = True, hooks: bool = True,
             ort: str | None = None) -> list:
    """Nur lesend: Liste der Abweichungen vom Soll (leer = in Ordnung). `hooks=False`
    (Fremd-Projekte, 8.7): `core.hooksPath` und der Hook-Ordner gehoeren dem Fremd-Projekt
    und sind nie Soll."""
    if not os.path.isdir(os.path.join(hauptordner, ".git")):
        raise OrtGitFehler("kein Hauptordner mit .git-Verzeichnis: %s" % hauptordner)
    abw = []
    for p in probleme(hauptordner, ort=ort):
        abw.append("Eintrag nicht eigen/gesund (anwenden bricht ab): %s" % p)
    soll_konf = "true" if relativ else "false"
    ist_konf = _konfig(hauptordner, KONFIG_RELATIV)
    if (ist_konf or "false").lower() != soll_konf:
        abw.append("%s ist %r, Soll %r" % (KONFIG_RELATIV, ist_konf, soll_konf))
    for beschr, roh, _aufg in verweise(hauptordner, ort=ort):
        if _ist_absolut(roh) == relativ:
            abw.append("gitdir-Verweis %s ist %s, Soll %s" % (
                beschr, "absolut" if relativ else "relativ",
                "relativ" if relativ else "absolut"))
    if hooks:
        ist_hooks = _konfig(hauptordner, "core.hooksPath")
        if ist_hooks != HOOKS_PFAD_REL:
            abw.append("core.hooksPath ist %r, Soll %r" % (ist_hooks, HOOKS_PFAD_REL))
        if not os.path.isdir(os.path.join(hauptordner, *HOOKS_PFAD_REL.split("/"))):
            abw.append("Hook-Ordner %s fehlt im Hauptordner" % HOOKS_PFAD_REL)
    return abw


def _norm(pfad: str) -> str:
    return os.path.normcase(os.path.realpath(pfad))


def _echte_hauptordner() -> set:
    """Der Hauptordner, wie `wurzeln` ihn heute kennt (mit und ohne gesetzte
    Ort-Einstellung)."""
    return {_norm(wurzeln.hauptordner_ort()), _norm(wurzeln.hauptordner_ort(env={}))}


def anwenden(hauptordner: str, *, relativ: bool = True, ja_echt: bool = False,
             hooks: bool = True, ort: str | None = None) -> list:
    """Bringt die Git-Schicht ins Soll; Rueckgabe: ausgefuehrte Schritte (leer,
    wenn schon im Soll = idempotent). `relativ=False` ist der Rueckweg."""
    if not ja_echt and _norm(hauptordner) in _echte_hauptordner():
        raise OrtGitFehler("anwenden gegen den echten Hauptordner nur mit --ja-echt "
                           "(echter Einsatz: #3517): %s" % hauptordner)
    if relativ and git_version() < GIT_MIN_RELATIV:
        raise OrtGitFehler("git < %d.%d kennt --relative-paths nicht; Rueckfall von Hand: "
                           "git worktree repair <pfade der Arbeitsordner>" % GIT_MIN_RELATIV)
    schritte = []
    # Gemessen: `git worktree repair --relative-paths <pfade>` schreibt auch in fremde oder
    # halb kaputte Arbeitsordner (Schreibgrenze ueber die Pfad-Liste nicht haltbar). Konsequenz:
    # VOR jedem Schreiben ALLE Eintraege unter .git/worktrees/* pruefen (kein Filter, auch
    # prunable); nur wenn jeder eigen und gesund ist, wird geschrieben.
    probl = probleme(hauptordner, ort=ort)
    if probl:
        raise OrtGitFehler("Eintraege nicht eigen/gesund, nichts geschrieben (erst `git worktree "
                           "prune` bzw. entfernen/reparieren): %s" % "; ".join(probl))
    abw = soll_ist(hauptordner, relativ=relativ, hooks=hooks, ort=ort)
    if not abw:
        return schritte
    try:
        return _schreibe(hauptordner, abw, schritte, relativ, hooks, ort)
    except OrtGitFehler as exc:
        if schritte and not exc.schritte:
            raise OrtGitFehler(str(exc), schritte) from exc
        raise


def _schreibe(hauptordner, abw, schritte, relativ, hooks, ort):
    """Schreibteil von `anwenden`; `schritte` wird laufend gefuellt (bei Abbruch: Teiländerung sichtbar)."""
    ordner = eigene_gesunde_ordner(hauptordner, ort=ort)
    soll_konf = "true" if relativ else "false"
    if (_konfig(hauptordner, KONFIG_RELATIV) or "false").lower() != soll_konf:
        _git(["config", "--local", KONFIG_RELATIV, soll_konf], hauptordner)
        schritte.append("config %s %s" % (KONFIG_RELATIV, soll_konf))
    if any(a.startswith("gitdir-Verweis") for a in abw) or any(
            a.startswith(KONFIG_RELATIV) for a in abw):
        flag = "--relative-paths" if relativ else "--no-relative-paths"
        if ordner:      # nie ohne Pfade: ohne Pfad wuerde git das Umfeld selbst waehlen
            _git(["worktree", "repair", flag] + ordner, hauptordner)
            schritte.append("worktree repair %s (%d Arbeitsordner, Pfade ausdruecklich)"
                            % (flag, len(ordner)))
    if hooks and _konfig(hauptordner, "core.hooksPath") != HOOKS_PFAD_REL:
        _git(["config", "--local", "core.hooksPath", HOOKS_PFAD_REL], hauptordner)
        schritte.append("config core.hooksPath %s" % HOOKS_PFAD_REL)
    rest = soll_ist(hauptordner, relativ=relativ, hooks=hooks, ort=ort)
    if rest:
        raise OrtGitFehler("nach anwenden bleiben Abweichungen: %s" % "; ".join(rest), schritte)
    return schritte


# --- Kern-Schalter-Wächter (SYS-FIXDIENST-01, Ticket #4768) ------------------------
# Laien-Ebene: Läuft ein Git-Befehl mit gesetzten Orts-Variablen (GIT_DIR/GIT_WORK_TREE),
# kann er `core.worktree` oder `core.bare` in die GEMEINSAME Konfig eines Haupt-Klons
# schreiben; danach zeigt der Haupt-Arbeitsbaum auf einen fremden Ordner. Dieser Baustein
# liest die beiden Einträge gezielt und meldet jede Änderung laut. Er heilt nichts.
# Technik: Auflösung des gemeinsamen Verzeichnisses mit bereinigter Umgebung
# (`git_umgebung()`), Lesen je Schlüssel mit `git config --file <config> --get`
# (gegen überlagerte Konfiguration unempfindlich), Meldungsvertrag M1–M5 im Bauplan
# `docs/vorhaben/bau-system/4768-core-worktree-waechter/BAUPLAN_SYS-FIXDIENST-01_core-worktree.md`.
KERN_SCHALTER = ("core.worktree", "core.bare")
KERN_SCHALTER_MARKE = "KERN-SCHALTER-BEFUND:"
_BARE_FALSCH = ("false", "no", "off", "0")
_NICHT_GESETZT = "nicht gesetzt"
_STAND_UNBEKANNT = "Änderungsstand unbekannt, nichts überschrieben"
# Quelle: Länge wie `gekappt(…, 200)` in welle_merge (Fetch-/Status-Grund). Konsequenz: nur
# die Anzeige ist gekappt (mit sichtbarem Marker), nie die Entscheidung.
_GRUND_MAX = 200


def _kappe(text: str, n: int = _GRUND_MAX) -> str:
    text = (text or "").strip()
    if len(text) <= n:
        return text
    return "%s… [+%d Zeichen gekappt (nicht angezeigt)]" % (text[:n], len(text) - n)


def _git_eintrag_aufwaerts(ort: str) -> bool:
    """True, wenn in `ort` oder einem Elternordner ein `.git`-Eintrag (Ordner oder Datei) liegt."""
    aktuell = os.path.abspath(ort)
    while True:
        if os.path.lexists(os.path.join(aktuell, ".git")):
            return True
        eltern = os.path.dirname(aktuell)
        if eltern == aktuell:
            return False
        aktuell = eltern


def kern_aufloesen(git_ort: str) -> tuple:
    """Gemeinsames Git-Verzeichnis von `git_ort` bestimmen.

    Rückgabe: ("ok", <absoluter config-Pfad>) | ("ausgelassen", Grund) = kein Repository |
    ("fehler", Grund). Der Text `not a git repository` allein trennt nicht (kaputter HEAD,
    gitfile ins Leere melden ihn auch, Messung K14): „kein Repository“ gilt nur, wenn
    zusätzlich kein `.git`-Eintrag in Ordner oder Eltern liegt; jeder andere Fall ist ein Fehler."""
    ort = os.path.abspath(str(git_ort))
    if not os.path.isdir(ort):
        return "fehler", "Ziel fehlt: %s" % ort
    try:
        p = git_lauf(["rev-parse", "--path-format=absolute", "--git-common-dir"], ort)
    except FileNotFoundError as exc:
        return "fehler", "git nicht gefunden: %s" % exc
    except (OSError, subprocess.SubprocessError, OrtGitFehler) as exc:
        return "fehler", "git-Aufruf gescheitert: %s" % _kappe(str(exc))
    if p.returncode == 0:
        common = (p.stdout or "").strip()
        if not common:
            return "fehler", "git meldet kein gemeinsames Verzeichnis (leere Ausgabe)"
        return "ok", os.path.join(os.path.normpath(common), "config")
    text = (p.stderr or p.stdout or "").strip()
    if "not a git repository" in text and not _git_eintrag_aufwaerts(ort):
        # Grund ohne Pfad: die Zeile bleibt zwischen Laeufen mit wechselndem Ziel gleich (Byte-Vergleiche
        # in bestehenden Tests); das Ziel kennt der Aufrufer.
        return "ausgelassen", "kein Repository"
    return "fehler", "rc=%s %s" % (p.returncode, _kappe(text))


def _kern_lesen_eins(config: str, schluessel: str) -> tuple:
    """("gesetzt", Wert) | ("fehlt", None) | ("lesefehler", Grund) – nur Datei `config`."""
    try:
        p = git_lauf(["config", "--file", config, "--get", schluessel], os.path.dirname(config))
    except (OSError, subprocess.SubprocessError, OrtGitFehler) as exc:
        return "lesefehler", _kappe(str(exc))
    if p.returncode == 0:
        # nur der abschließende Zeilenumbruch der git-Ausgabe fällt weg; Leerzeichen sind Teil des Werts
        wert = p.stdout or ""
        if wert.endswith("\n"):
            wert = wert[:-1]
        if wert.endswith("\r"):
            wert = wert[:-1]
        return "gesetzt", wert
    # exit 1 heißt „Schlüssel fehlt“ ODER „Datei fehlt“ (Messung K10): Datei zuerst prüfen.
    if p.returncode == 1 and os.path.isfile(config):
        return "fehlt", None
    return "lesefehler", "rc=%s %s" % (p.returncode, _kappe(p.stderr or p.stdout or "Datei fehlt"))


def kern_schalter_lesen(git_ort: str) -> dict:
    """Liest `core.worktree` und `core.bare` aus der gemeinsamen Config von `git_ort`.

    {"aufloesung": "ok"|"ausgelassen"|"fehler", "grund": str, "config": Pfad,
     "werte": {schluessel: (art, wert)}} – `werte` nur bei "ok"."""
    art, rest = kern_aufloesen(git_ort)
    if art != "ok":
        return {"aufloesung": art, "grund": rest, "config": "", "werte": {}}
    return {"aufloesung": "ok", "grund": "", "config": rest,
            "werte": {k: _kern_lesen_eins(rest, k) for k in KERN_SCHALTER}}


def kern_ist_befund(schluessel: str, zustand: tuple) -> bool:
    """`core.worktree` gesetzt oder `core.bare` ungleich false."""
    art, wert = zustand
    if art != "gesetzt":
        return False
    if schluessel == "core.bare":
        return (wert or "").strip().lower() not in _BARE_FALSCH
    return True


def kern_blockgruende(git_ort: str) -> list:
    """Landeweg (E1, M5): leere Liste = Hauptordner in Ordnung, sonst je Grund eine Meldung.
    Der Hauptordner ist per Definition ein Repository: jede Nicht-Bestimmbarkeit blockiert."""
    lesung = kern_schalter_lesen(git_ort)
    if lesung["aufloesung"] != "ok":
        return ["Kern-Schalter nicht bestimmbar: %s — %s" % (lesung["grund"], _STAND_UNBEKANNT)]
    gruende = []
    for schluessel in KERN_SCHALTER:
        zustand = lesung["werte"][schluessel]
        if zustand[0] == "lesefehler":
            gruende.append("Kern-Schalter nicht lesbar: %s — %s" % (zustand[1], _STAND_UNBEKANNT))
        elif kern_ist_befund(schluessel, zustand):
            if schluessel == "core.worktree":
                gruende.append("core.worktree gesetzt auf %s in %s — %s" % (
                    zustand[1], lesung["config"], _STAND_UNBEKANNT))
            else:
                gruende.append("core.bare=%s in %s — %s" % (
                    zustand[1], lesung["config"], _STAND_UNBEKANNT))
    return gruende


def _text(zustand: tuple) -> str:
    return zustand[1] if zustand[0] == "gesetzt" else _NICHT_GESETZT


def _pfad_fuer_befehl(pfad: str) -> str:
    # POSIX-Single-Quotes (shlex.quote): jedes Argument ein Wort, keine Expansion von $ ` & % usw.
    return shlex.quote(pfad)


class KernWaechter:
    """Vorher/Nachher-Vergleich um einen Lauf (E2). `vorher` wird beim Anlegen einmal gelesen
    (Auflösung einmal, Config-Pfad absolut); `nachher_vergleich()` liest dieselbe Datei erneut.
    Meldungen gehen sofort auf stderr; `befund_zeilen` sammelt alle Befundzeilen (M1)."""

    def __init__(self, ziel):
        self.ziel = None if ziel is None else str(ziel)
        self.befund_zeilen: list = []
        self.warn_zeilen: list = []     # Wächter-Warnungen aus dem Adapter-Ziel: ändern den Exit nie
        self.config = ""
        self._git_bash_hinweis = False
        self.vorher: dict = {}
        if self.ziel is None:
            return
        try:
            art, rest = kern_aufloesen(self.ziel)
        except Exception as exc:  # noqa: BLE001 — Wächter darf den Lauf nie verdrängen
            art, rest = "fehler", "%s: %s" % (type(exc).__name__, _kappe(str(exc)))
        if art == "ok":
            self.config = rest
            self.vorher = {k: _kern_lesen_eins(rest, k) for k in KERN_SCHALTER}
            self._lesefehler_melden("vorher", self.vorher)
        elif art == "ausgelassen":
            self._schreibe("HINWEIS (Kern-Wächter): ausgelassen — %s" % rest)
        else:
            self._schreibe("WARNUNG (Kern-Wächter): Auflösung gescheitert — %s" % rest)

    @staticmethod
    def _schreibe(zeile: str) -> None:
        try:
            sys.stderr.write(zeile + "\n")
            sys.stderr.flush()
        except Exception:  # noqa: BLE001 — Melden darf nie werfen
            pass

    def _lesefehler_melden(self, wann: str, werte: dict) -> None:
        for k in KERN_SCHALTER:
            if werte[k][0] == "lesefehler":
                self._schreibe("WARNUNG (Kern-Wächter): %s %s nicht lesbar (%s) — ungemessen, "
                               "kein Befund möglich" % (k, wann, werte[k][1]))

    def _befund_zeile(self, schluessel: str, vorher: tuple, nachher: tuple) -> str:
        if vorher[0] == "gesetzt":
            befehl = "git config --file %s %s %s" % (
                _pfad_fuer_befehl(self.config), schluessel, _pfad_fuer_befehl(vorher[1]))
        else:
            befehl = "git config --file %s --unset %s" % (_pfad_fuer_befehl(self.config), schluessel)
        return ("%s Änderung an %s im Laufzeitfenster dieses Laufs (%s → %s) — "
                "Reparatur-Vorschlag: %s" % (KERN_SCHALTER_MARKE, schluessel, _text(vorher),
                                             _text(nachher), befehl))

    def eintragen(self, zeilen) -> list:
        """Befundzeilen (z. B. aus dem Adapter-stderr) übernehmen; neue gehen auf stderr."""
        neu = []
        for z in zeilen or []:
            z = str(z).strip()
            if not z:
                continue
            liste = self.befund_zeilen if z.startswith(KERN_SCHALTER_MARKE) else self.warn_zeilen
            if z not in liste:
                liste.append(z)
                neu.append(z)
                self._schreibe(z)
                if liste is self.befund_zeilen and not self._git_bash_hinweis:
                    self._git_bash_hinweis = True
                    self._schreibe("HINWEIS (Kern-Wächter): Rücksetz-Befehle gelten für Git-Bash "
                                   "(POSIX-Single-Quotes).")
        return neu

    def nachher_vergleich(self) -> list:
        """Liest die Config erneut und meldet jede neue Änderung (M1). Kein Selbst-Heilen."""
        if not self.config:
            return []
        nachher = {k: _kern_lesen_eins(self.config, k) for k in KERN_SCHALTER}
        self._lesefehler_melden("nachher", nachher)
        zeilen = []
        for k in KERN_SCHALTER:
            v, n = self.vorher[k], nachher[k]
            if "lesefehler" in (v[0], n[0]) or v == n:
                continue
            # M1: jede Änderung im Laufzeitfenster wird gemeldet (auch Entfernen / bare→false).
            zeilen.append(self._befund_zeile(k, v, n))
        return self.eintragen(zeilen)


def kern_waechter(ziel) -> KernWaechter:
    """Wächter für den Ordner `ziel` anlegen (liest `vorher`)."""
    return KernWaechter(ziel)


def _haupt_vorgabe() -> str:
    return wurzeln.hauptordner_ort()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("modus", choices=("pruefen", "anwenden"))
    ap.add_argument("--hauptordner", default=None,
                    help="Vorgabe: wurzeln.hauptordner_ort()")
    ap.add_argument("--ort", default=None,
                    help="Ort, unter dem die Arbeitsordner liegen; Vorgabe: ort_von(hauptordner)")
    ap.add_argument("--no-relative-paths", action="store_true",
                    help="Rueckweg: absolute Verweise (nur die Verweise, nicht hooksPath)")
    ap.add_argument("--ja-echt", action="store_true",
                    help="anwenden auch gegen den echten Hauptordner")
    ap.add_argument("--fremd", action="store_true",
                    help="Grundkopie eines Fremd-Projekts (8.7): core.hooksPath und Hook-Ordner sind nie Soll")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    haupt = a.hauptordner or _haupt_vorgabe()
    relativ = not a.no_relative_paths
    try:
        if a.modus == "pruefen":
            abw = soll_ist(haupt, relativ=relativ, hooks=not a.fremd, ort=a.ort)
            ergebnis = {"hauptordner": haupt, "abweichungen": abw}
            code = 1 if abw else 0
        else:
            schritte = anwenden(haupt, relativ=relativ, ja_echt=a.ja_echt, hooks=not a.fremd, ort=a.ort)
            ergebnis = {"hauptordner": haupt, "schritte": schritte}
            code = 0
    except OrtGitFehler as exc:
        print("FEHLER: %s" % exc, file=sys.stderr)
        for s in exc.schritte:
            print("BEREITS GESCHRIEBEN: %s" % s, file=sys.stderr)
        if exc.schritte:
            print("Rueckweg: python scripts/ks_ort_git.py anwenden --no-relative-paths --ja-echt --hauptordner %s; "
                  "core.hooksPath zuruecksetzen: git -C <hauptordner> config --local --unset core.hooksPath"
                  % (haupt + (" --ort %s" % a.ort if a.ort else "")),
                  file=sys.stderr)
        return 2
    if a.json:
        print(json.dumps(ergebnis, ensure_ascii=True))
    else:
        for z in ergebnis.get("abweichungen", ergebnis.get("schritte", [])):
            print(z)
        print("OK" if code == 0 else "ABWEICHUNG: %d" % len(ergebnis["abweichungen"]))
    return code


if __name__ == "__main__":
    sys.exit(main())
