"""Umzugs-Probe der Ort-Unabhaengigkeit (W-KSBAU-8, Etappe 8.9, Abnahme A9, Ticket #3608).

Laien-Ebene: Bevor das System wirklich umzieht (#3517), spielt dieses Skript den Umzug an einer
KOPIE durch: Hauptordner, zwei Arbeitsordner und ein Fremd-Projekt werden in einen Wegwerf-Ordner
kopiert, dort bekommt das System den neuen Ort, und eine Liste von zehn Pruefzeilen sagt je
"ja" oder "nein" mit einer Zahl. Das echte System wird nur gelesen, nie veraendert.
Was nur Hans ausfuehren kann (Aufgabe anlegen, Ueberwachung, Orca), prueft der Modus
`nachpruefen` danach nur lesend nach.

Technik (Modus `probe`): (a) Original-Staende (`.git`-Dateien) hashen; (b) Kopien nach
`--wegwerf-ort` (Hauptordner samt `.git`, zwei Arbeitsordner, Fremd-Probe); (c) SICHERHEITS-SCHRITT
(Messung 8.0 (a), Ticket #3608) VOR jedem git-Schreiben: in der Kopie alle nicht kopierten
`.git/worktrees/*`-Eintraege (Hauptordner und Fremd-Probe) entfernen, die kopierten und die `.git`-Datei
der Arbeitsordner-Kopien auf die Kopie setzen, `core.hooksPath` in der Kopie relativ setzen
(`git config --file`), danach Pruefung "0 Pfade auf das Original" (gitdir-Verweise, `.git/config`,
`alternates`), sonst Abbruch ohne git-Schreiben; (d) `ks_ort_abgleich.py anwenden` als Kindprozess mit
`KS_SYSTEM_ORT` NUR in dessen Umgebung (`--ja-echt`, weil die Ort-Einstellung die Kopie als "echt"
ausweist; Schutz: Schritt (c) und die Ort-Pruefung dieses Skripts); (e) Pruefzeilen (1)-(10) und `S`
(Sicherheits-Schritt), `O` (Git-Verweisdateien der Original-Arbeitsordner unveraendert, nicht das ganze Original); jede Zeile erscheint immer (nicht gelaufen = nein).
Exit 0 nur, wenn jede Zeile "ja" ist, sonst 1; Abbruch/Fehler 2. Schreibt nur nach `--wegwerf-ort`
(Entfernen nur in den eigenen Kopien). Grenzen: gleicher Rechner; Aufgabe/Ueberwachung/Orca nur im
Modus `nachpruefen`; die Umgebung (6) wird im Wegwerf-Ort GEBAUT und installiert
`requirements-adapter.txt` (Netz und Zeit noetig; Zwischenspeicher und TEMP liegen im Wegwerf-Ort).
`nachpruefen` prueft nur den Probe-Ort (Soll aus `<wegwerf>/_probe/probe_ergebnis.json`), nie den
echten neuen Ort: der echte Umzug wird mit `ks_ort_abgleich.py pruefen --ort <neu>` und
`ks_aussen_bindungen.py --modus echt --ort <neu> --alt-ort <alt>` nachgeprueft.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape as xml_escape

try:
    from scripts import wurzeln
    from scripts import ks_ort_git as og
    from scripts import ks_ort_abgleich as oa
    from scripts import ks_aussen_bindungen as ab
    from scripts import ks_claude_verlauf as cv
    from scripts import ks_paths
except ImportError:  # Aufruf als `python scripts/ks_umzugs_probe.py`
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from scripts import wurzeln
    from scripts import ks_ort_git as og
    from scripts import ks_ort_abgleich as oa
    from scripts import ks_aussen_bindungen as ab
    from scripts import ks_claude_verlauf as cv
    from scripts import ks_paths
from scripts.start_hilfe import verborgen_kwargs  # noqa: E402

PROBE_ORDNER = "_probe"
ERGEBNIS_DATEI = "probe_ergebnis.json"
ABGLEICH_ZIEL = "abgleich"
# Quelle: Betriebs-Wartezeit je git-Aufruf wie `ks_ort_git._GIT_TIMEOUT` (lokal, ohne Netz, kein Produkt-Limit).
# Konsequenz: laeuft ein git-Aufruf laenger, ist die Zeile "nein" mit dieser Ursache.
_GIT_ZEIT = og._GIT_TIMEOUT
# Quelle: Prometheus-Doku "HTTP API", `GET /api/v1/status/config` (Antwort `data.yaml`); Port 9090 laut
# tools/monitoring/README.md (`--web.listen-address=127.0.0.1:9090`). In diesem Bau NICHT abgerufen
# (Messweg 8.0 (g)); Konsequenz: weicht die Antwort-Form ab oder antwortet der Dienst nicht, steht
# "nicht messbar", nie "ja".
PROMETHEUS_URL = "http://127.0.0.1:9090/api/v1/status/config"
_URL_ZEIT = 10      # Wartezeit lokaler Dienst (kein Produkt-Limit)
_GIT_ID = ["-c", "user.name=ks-umzugs-probe", "-c", "user.email=probe@example.invalid",
           "-c", "commit.gpgsign=false", "-c", "maintenance.auto=false", "-c", "gc.auto=0"]


class ProbeFehler(RuntimeError):
    """Laut benannter Abbruch."""


# --- kleine Helfer -------------------------------------------------------------------

def _norm(pfad: str) -> str:
    return og._norm(pfad)


def _unter(pfad: str, ort: str) -> bool:
    return og._unter(pfad, ort)


def _kanon(pfad: str) -> str:
    return ab.kanon(pfad)


def _sha(pfad: str):
    try:
        with open(pfad, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except OSError:
        return None


def _git(args: list, cwd: str, *, env=None, pruefen: bool = False):
    try:
        p = og.git_lauf(args, cwd, extra_env=env, timeout=_GIT_ZEIT)
    except (OSError, subprocess.SubprocessError) as exc:
        raise ProbeFehler("git %s in %s nicht ausfuehrbar: %s" % (" ".join(args[:3]), cwd, exc)) from exc
    if pruefen and p.returncode != 0:
        raise ProbeFehler("git %s in %s: rc=%s %s" % (" ".join(args[:3]), cwd, p.returncode, (p.stderr or p.stdout).strip()))
    return p


def _kind(skript: str, args: list, env: dict):
    return subprocess.run([sys.executable, "-B", skript] + [str(x) for x in args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env, stdin=subprocess.DEVNULL, **verborgen_kwargs())


def _zeile(nr: str, ok, zahl, text: str, status=None) -> dict:
    """Eine Pruefzeile; `status`: 'ja' | 'nein' | 'offen' | 'nicht messbar' (Vorgabe aus `ok`)."""
    return {"nr": nr, "status": status or ("ja" if ok else "nein"), "zahl": zahl, "text": text}


# --- Original-Stand (nur lesen) ------------------------------------------------------

def original_stand(haupt: str, arbeitsordner: list) -> dict:
    """{relpfad: sha256} der Verweis-Dateien, die ein git-Schreiben der Probe im Original verraten wuerde: `.git/config`,
    `.git/worktrees/*/gitdir` des Hauptordners und die `.git`-Datei jedes Original-Arbeitsordners. Bewusst NICHT `HEAD`/`index`/
    Refs: die aendern sich im laufenden System durch fremde Sitzungen, ohne dass die Probe etwas tat (Konsequenz: ein Schreiben
    der Probe in Refs oder Index des Originals faende dieser Nachweis nicht; die Probe fuehrt in Originalen nie git aus)."""
    erg = {}
    g = os.path.join(haupt, ".git")
    erg["haupt/.git/config"] = _sha(os.path.join(g, "config"))
    wt = os.path.join(g, "worktrees")
    if os.path.isdir(wt):
        for name in sorted(os.listdir(wt)):
            erg["haupt/.git/worktrees/%s/gitdir" % name] = _sha(os.path.join(wt, name, "gitdir"))
    for a in arbeitsordner:
        erg["arbeit/%s/.git" % os.path.basename(a)] = _sha(os.path.join(a, ".git"))
    return erg


# --- Kopieren ------------------------------------------------------------------------

#: Beim Kopieren ausgelassene Zugangsdaten (nur Pfadnamen, nie Inhalt; Kern Halt 2). Die Probe nennt die Zahl.
AUSGELASSEN: list = []
#: Beim Kopieren ausgelassene symbolische Links (nur Pfadnamen).
LINKS_AUSGELASSEN: list = []
#: Wiederherstellbare Zwischenspeicher: Namen, die die Kopie nie mitnimmt. Grund (Messung Probelauf 2026-12-08, Ticket #3608):
#: `.pytest_cache` im echten Hauptordner war fuer das Konto unlesbar (WinError 5), die ganze Kopie brach ab. Diese Ordner entstehen
#: bei jedem Test-/Lint-Lauf neu und tragen nichts, was ein Umzug braucht. Quelle: die Werkzeuge selbst (pytest, Python, mypy, ruff,
#: hypothesis legen sie als reine Zwischenspeicher an). Konsequenz: Die Probe-Kopie hat sie nicht; ihre Zahl steht in Zeile S.
#: Jede andere unlesbare Datei bricht die Kopie laut ab (`kopiere_baum`), sie wird nie still uebersprungen.
ZWISCHENSPEICHER = (".pytest_cache", "__pycache__", ".mypy_cache", ".ruff_cache", ".hypothesis")
#: Beim Kopieren ausgelassene Zwischenspeicher (nur Pfadnamen).
ZWISCHENSPEICHER_AUSGELASSEN: list = []


def pruefe_schreibpfad(pfad: str, wegwerf: str) -> str:
    """EINE Pruefung fuer jeden Schreibzugriff der Probe: der AUFGELOESTE Pfad (`realpath`, folgt Links) muss unter dem
    Wegwerf-Ort liegen, sonst Abbruch. Bei einem Link auf eine Datei ausserhalb wird nie geschrieben."""
    if not _unter(os.path.realpath(pfad), os.path.realpath(wegwerf)):
        raise ProbeFehler("Schreiben ausserhalb des Wegwerf-Orts verweigert: %s" % pfad)
    return pfad


def _ignoriere_zugang(verzeichnis: str, namen: list) -> list:
    """`copytree(ignore=)`: Zugangsdaten-Namen und Konto-Ordner werden nie kopiert (Liste aus `ks_aussen_bindungen`)."""
    aus = []
    for n in namen:
        voll = os.path.join(verzeichnis, n)
        if n in ZWISCHENSPEICHER and not os.path.islink(voll):
            aus.append(n)
            ZWISCHENSPEICHER_AUSGELASSEN.append(voll)
            continue
        if os.path.islink(voll):
            # Links werden nie kopiert und nie verfolgt (ein Link im Original koennte beim Schreiben ins Original fuehren);
            # gezaehlt und in der Ausgabe genannt.
            aus.append(n)
            LINKS_AUSGELASSEN.append(voll)
            continue
        if ab.zugangs_name(n) or ab.geschuetzter_ordner(n) or ab.geschuetzter_ordner(voll):
            aus.append(n)
            AUSGELASSEN.append(voll)
    return aus


def _kopiere_datei(src, dst):
    """Eine Datei kopieren (wie `shutil.copy2`, Inhalt und Zeitstempel); eigener Einstiegspunkt, damit ein Lesefehler pro Datei
    sichtbar zu `kopiere_baum` zurueckkommt (Sammel-Fehler von `copytree`) und nie still uebergangen wird."""
    return shutil.copy2(src, dst)


def kopiere_baum(quelle: str, ziel: str, wegwerf: str) -> None:
    """Kopie eines Ordners; ueberschreibt nie, schreibt nur unter `wegwerf`; laesst Zugangsdaten aus."""
    if not _unter(ziel, wegwerf):
        raise ProbeFehler("Kopie-Ziel liegt nicht im Wegwerf-Ort: %s" % ziel)
    if os.path.lexists(ziel):
        raise ProbeFehler("Kopie-Ziel existiert schon, nicht ueberschrieben: %s" % ziel)
    os.makedirs(os.path.dirname(ziel), exist_ok=True)
    try:
        shutil.copytree(quelle, ziel, symlinks=False, ignore=_ignoriere_zugang, copy_function=_kopiere_datei)
    except shutil.Error as exc:
        # copytree sammelt alle Fehler und meldet sie am Ende: Zahl und erster Pfad stehen in der Meldung (nie still uebersprungen).
        fehler = exc.args[0] if exc.args and isinstance(exc.args[0], list) else []
        if fehler:
            raise ProbeFehler("Kopieren von %s nach %s fehlgeschlagen: %d Datei(en)/Ordner nicht kopierbar, erste: %s (%s)"
                              % (quelle, ziel, len(fehler), fehler[0][0], fehler[0][2])) from exc
        raise ProbeFehler("Kopieren von %s nach %s fehlgeschlagen: %s" % (quelle, ziel, exc)) from exc
    except OSError as exc:
        raise ProbeFehler("Kopieren von %s nach %s fehlgeschlagen: %s" % (quelle, ziel, exc)) from exc


def _schreibe_zeile(pfad: str, text: str, wegwerf: str = None) -> None:
    """Ersetzt den Inhalt einer Datei der Kopie. Quelle: Messung im Bau (Windows): git legt die `.git`-Datei eines
    Arbeitsordners als VERSTECKTE Datei an, `open(.., 'w')` scheitert daran mit Errno 13. Konsequenz: eine vorhandene Datei
    wird ueber `r+b` (Inhalt ersetzen, Attribute bleiben) beschrieben; nur eine neue Datei wird angelegt."""
    if wegwerf is not None:
        pruefe_schreibpfad(pfad, wegwerf)
    daten = (text + "\n").encode("utf-8")
    if os.path.isfile(pfad):
        with open(pfad, "r+b") as f:
            f.write(daten)
            f.truncate()
    else:
        with open(pfad, "wb") as f:
            f.write(daten)


def _lies(pfad: str) -> str:
    try:
        with open(pfad, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def _entferne_eintrag(w_haupt: str, name: str, wegwerf: str) -> None:
    ziel = os.path.join(w_haupt, ".git", "worktrees", name)
    pruefe_schreibpfad(ziel, wegwerf)
    if not _unter(ziel, wegwerf) or _norm(ziel) == _norm(wegwerf):
        raise ProbeFehler("Entfernen ausserhalb des Wegwerf-Orts verweigert: %s" % ziel)
    shutil.rmtree(ziel)


def zaehle_auf_original(w_haupt: str, originale: list, ohne_hooks: bool = False) -> dict:
    """Zahl der Pfade auf das Original in der KOPIE, getrennt nach Quelle (nie Inhalte ausgeben):
    gitdir-Verweise beider Richtungen, `.git/config`, `objects/info/alternates`. Liest NUR Dateien, ruft nie git auf.
    `ohne_hooks`: die Zeile `hooksPath` der Konfiguration zaehlt nicht (sie setzt der erste git-Schreibschritt um;
    danach zaehlt der Lauf mit `ohne_hooks=False` voll)."""
    erg = {"gitdir_verweise": 0, "config": 0, "alternates": 0}
    wegwerf = og.ort_von(w_haupt)
    for _b, _roh, aufgeloest in og.verweise(w_haupt):
        if not _unter(aufgeloest, wegwerf):
            erg["gitdir_verweise"] += 1
    g = os.path.join(w_haupt, ".git")
    for schluessel, datei in (("config", "config"), ("alternates", os.path.join("objects", "info", "alternates"))):
        text = _lies(os.path.join(g, datei))
        if ohne_hooks and schluessel == "config":
            text = "\n".join(z for z in text.splitlines() if not z.strip().lower().startswith("hookspath"))
        text = _kanon(text.replace("\\", "/"))
        erg[schluessel] = sum(text.count(_kanon(o)) for o in originale)
    return erg


def _umsetzen_haupt(w_haupt: str, wegwerf: str, orig_eintraege: list, kopiert: dict) -> tuple:
    """Dateiebene (kein git): fremde Eintraege entfernen, kopierte auf die Kopie setzen."""
    ort_k = og.ort_von(w_haupt)
    if _norm(ort_k) != _norm(wegwerf):
        raise ProbeFehler("Kopie des Hauptordners liegt nicht direkt im Wegwerf-Ort: %s" % w_haupt)
    name_von_ordner = {_norm(e["ordner"]): e["name"] for e in orig_eintraege if e["ordner"]}
    behalten = {}
    for orig, kopie in kopiert.items():
        name = name_von_ordner.get(orig)
        if name is None:
            raise ProbeFehler("Arbeitsordner nicht im Hauptordner registriert: %s" % orig)
        behalten[name] = kopie
    wt = os.path.join(w_haupt, ".git", "worktrees")
    entfernt = []
    if os.path.isdir(wt):
        for name in sorted(os.listdir(wt)):
            if name not in behalten:
                _entferne_eintrag(w_haupt, name, wegwerf)
                entfernt.append(name)
    umgesetzt = []
    for name, kopie in sorted(behalten.items()):
        edir = os.path.join(wt, name)
        if not os.path.isdir(edir):
            raise ProbeFehler("Eintrag %s fehlt in der Kopie" % name)
        _schreibe_zeile(os.path.join(edir, "gitdir"), os.path.join(kopie, ".git").replace("\\", "/"), wegwerf)
        _schreibe_zeile(os.path.join(kopie, ".git"), "gitdir: " + edir.replace("\\", "/"), wegwerf)
        umgesetzt.append(name)
    return entfernt, umgesetzt


def _summe(z: dict) -> int:
    return sum(z.values())


def sicherheits_schritt(w_haupt: str, wegwerf: str, orig_eintraege: list, kopiert: dict, originale: list,
                        w_fremd: str = None) -> dict:
    """Messung 8.0 (a). Reihenfolge strikt: (1) Dateiebene umsetzen (kein git), (2) ALLE Kopien (Hauptordner und
    Fremd-Probe: Verweise, Konfiguration, `objects/info/alternates`) direkt lesen und auf Pfade zum Original
    pruefen, (3) NUR bei 0 Treffern der erste git-Schreibbefehl (`git config --file` hooksPath), (4) volle Nachpruefung
    inkl. hooksPath. Bei Treffern in (2) laeuft nie ein git-Schreibbefehl (`git_geschrieben` False).
    `kopiert`: {Original-Arbeitsordner (norm): Kopie}. Schreibt nur in den Kopien."""
    entfernt, umgesetzt = _umsetzen_haupt(w_haupt, wegwerf, orig_eintraege, kopiert)
    fremd_entfernt = []
    if w_fremd:
        wtf = os.path.join(w_fremd, ".git", "worktrees")
        if os.path.isdir(wtf):
            for name in sorted(os.listdir(wtf)):
                _entferne_eintrag(w_fremd, name, wegwerf)
                fremd_entfernt.append(name)
    vorab = {"haupt": zaehle_auf_original(w_haupt, originale, ohne_hooks=True),
             # Fremd-Kopie: `core.hooksPath` zaehlt VOLL (nur die Hauptordner-Kopie setzt der erste git-Schritt um; die
             # Fremd-Kopie wird nie umgesetzt, ein Verweis aufs Original waere ein echter Fund -> Abbruch vor jedem git-Schreiben)
             "fremd": zaehle_auf_original(w_fremd, originale, ohne_hooks=False) if w_fremd else None}
    vorab_summe = _summe(vorab["haupt"]) + (_summe(vorab["fremd"]) if vorab["fremd"] else 0)
    erg = {"entfernt": entfernt, "umgesetzt": umgesetzt, "fremd_entfernt": fremd_entfernt, "vorab": vorab,
           "git_geschrieben": False}
    if vorab_summe:
        erg.update(auf_original=vorab["haupt"], fremd_auf_original=vorab["fremd"], summe=vorab_summe)
        return erg
    # core.hooksPath der Kopie relativ (sonst liefen die echten Hooks): ausdrueckliche Datei, nie das Umfeld.
    pruefe_schreibpfad(os.path.join(w_haupt, ".git", "config"), wegwerf)
    _git(["config", "--file", os.path.join(w_haupt, ".git", "config"), "core.hooksPath", og.HOOKS_PFAD_REL], wegwerf, pruefen=True)
    erg["git_geschrieben"] = True
    z = zaehle_auf_original(w_haupt, originale)
    zf = zaehle_auf_original(w_fremd, originale, ohne_hooks=False) if w_fremd else None
    erg.update(auf_original=z, fremd_auf_original=zf, summe=_summe(z) + (_summe(zf) if zf else 0))
    return erg


def fremd_hooks_hinweis(w_fremd: str, originale: list) -> int:
    """Fremd-Probe: 1, wenn `core.hooksPath` der Kopie auf das Original zeigt (Datei gelesen, kein git). Nur Anzeige in
    Zeile S; der Abbruch kommt aus `zaehle_auf_original` (Fremd-Kopie ohne Ausnahme fuer hooksPath)."""
    text = _kanon(_lies(os.path.join(w_fremd, ".git", "config")).replace("\\", "/"))
    for z in text.splitlines():
        if z.strip().startswith("hookspath") and any(_kanon(o) in z for o in originale):
            return 1
    return 0


# --- Pruefzeilen -----------------------------------------------------------------------

def _hook_spur(stderr: str, original_haupt: str) -> int:
    """Zahl der Hook-Laeufe `commit-msg`, die git in der Ablaufverfolgung meldet (nie auf das Original)."""
    n = 0
    for z in stderr.splitlines():
        if "run_command" in z and "commit-msg" in z:
            if _kanon(original_haupt) in _kanon(z.replace("\\", "/")):
                return -1
            n += 1
    return n


def zeile_1_2(w_haupt: str, wegwerf: str, arbeit_kopien: list, orig_haupt: str, abgleich_rc, pruefen_rc) -> list:
    """(1) Worktree-Liste, Status, ein Commit je Arbeitsordner, Abgleich `pruefen`; (2) Hook greift sichtbar."""
    p = _git(["worktree", "list", "--porcelain"], w_haupt)
    pfade = [x[len("worktree "):].strip() for x in p.stdout.splitlines() if x.startswith("worktree ")]
    draussen = [x for x in pfade if not _unter(x, wegwerf)]
    status_ok = commit_ok = hooks = 0
    haken_original = False
    for a in arbeit_kopien:
        s = _git(["--no-optional-locks", "status", "--porcelain"], a)
        status_ok += 1 if s.returncode == 0 else 0
        env = {"GIT_TRACE": "1"}
        c = _git(_GIT_ID + ["commit", "--allow-empty", "-q", "-m", "Umzugs-Probe (Wegwerf-Kopie)"], a, env=env)
        commit_ok += 1 if c.returncode == 0 else 0
        n = _hook_spur(c.stderr, orig_haupt)
        if n < 0:
            haken_original = True
        else:
            hooks += n
    z1 = _zeile("1", abgleich_rc == 0 and pruefen_rc == 0 and not draussen and len(pfade) == len(arbeit_kopien) + 1
                and status_ok == len(arbeit_kopien) and commit_ok == len(arbeit_kopien), commit_ok,
                "git worktree list: %d Pfade, %d ausserhalb des neuen Orts; Status ok %d/%d; Commit ok %d/%d; "
                "Abgleich anwenden rc=%s, pruefen rc=%s" % (len(pfade), len(draussen), status_ok, len(arbeit_kopien),
                                                           commit_ok, len(arbeit_kopien), abgleich_rc, pruefen_rc))
    z2 = _zeile("2", hooks >= len(arbeit_kopien) and not haken_original and bool(arbeit_kopien), hooks,
                "commit-msg-Hook lief sichtbar %d mal (erwartet >= %d), Hook des Originals gelaufen: %s"
                % (hooks, len(arbeit_kopien), "ja" if haken_original else "nein"))
    return [z1, z2]


def _datei_zaehlung(dateien: list, soll: str, alt: list):
    z = ab.Zaehlung()
    n = 0
    for d in dateien:
        t = ab._lies_text(d)
        if t is not None:
            n += 1
            z.add(ab.zaehle_text(t, soll, alt))
    return z, n


def zeile_3(ziel: str, soll: str, alt: list) -> dict:
    ordner = os.path.join(ziel, "aufgaben")
    dateien = [os.path.join(ordner, f) for f in sorted(os.listdir(ordner))] if os.path.isdir(ordner) else []
    xmls = [d for d in dateien if d.endswith(".task.xml")]
    z, n = _datei_zaehlung(dateien, soll, alt)
    # XML maskiert `&` u. a.: der Ort zaehlt, wenn er roh ODER XML-maskiert im Text steht.
    ort = oa.ort_win(soll)
    ohne_ort = [os.path.basename(d) for d in xmls if ort not in _lies(d) and xml_escape(ort) not in _lies(d)]
    return _zeile("3", n > 0 and z.treffer == 0 and not ohne_ort and bool(xmls), z.treffer,
                  "Aufgaben-Dateien: %d gelesen (%d Vorlagen), Treffer alter Ort/ausserhalb: %d, ohne neuen Ort: %d"
                  % (n, len(xmls), z.treffer, len(ohne_ort)))


def zeile_4(ziel: str, soll: str, alt: list) -> dict:
    """rule_files-Text und erzeugte Regeldatei: kein alter Ort, jeder rule_files-Pfad im neuen Ort, Laufwerks-Filter mit
    allen Laufwerken des Orts (`pruefe_ueberwachung`-Mass)."""
    rf = os.path.join(ziel, "ueberwachung", "prometheus_rule_files.yml")
    rg = os.path.join(ziel, "ueberwachung", "ks_gruppen.rules.yml")
    z, n = _datei_zaehlung([rf, rg], soll, alt)
    pfade = re.findall(r"^\s*-\s*['\"]?(.+?)['\"]?\s*$", _lies(rf), re.M)
    im_ort = [x for x in pfade if ab.liegt_unter(x, soll)]
    lw = oa.laufwerks_buchstaben(["C:", os.path.splitdrive(soll)[0].upper()])
    filt = [m.group(1).upper() for m in oa.VOLUME_FILTER_RE.finditer(_lies(rg))]
    lw_fehlt = [f for f in filt if not set(lw) <= set(f)]
    ok = n == 2 and z.treffer == 0 and bool(pfade) and len(im_ort) == len(pfade) and bool(filt) and not lw_fehlt
    return _zeile("4", ok, z.treffer,
                  "Ueberwachungs-Regeln: %d Dateien, Treffer alter Ort: %d, rule_files-Pfade im neuen Ort: %d von %d, "
                  "Laufwerks-Filter: %d, ohne Laufwerk(e) %s: %d" % (n, z.treffer, len(im_ort), len(pfade), len(filt), lw, len(lw_fehlt)))


def zeile_5(abgleich_repo: str, soll: str, alt: list, w_haupt: str, ziel: str, env: dict) -> tuple:
    """Aussen-Zaehler Modus probe, Soll-Ort = Probe-Ort, `--alt-ort` = Ort des Echt-Systems."""
    args = ["--modus", "probe", "--ort", soll, "--hauptordner", w_haupt, "--repo", w_haupt, "--json"]
    for a in alt:
        args += ["--alt-ort", a]
    for name in ("aufgaben", "ueberwachung", "orca", "umgebungen", "codex"):
        if os.path.isdir(os.path.join(ziel, name)):
            args += ["--erzeugt", "%s=%s" % (name, os.path.join(ziel, name))]
    for art, rel in (("benutzer_hooks", "benutzer/benutzer_hooks.ps1"), ("benutzer_path", "benutzer/benutzer_path.ps1"),
                     ("runner_sperrpfad", "runner/runner_sperrpfad.ps1")):
        args += ["--vorbereitet", "%s=%s" % (art, os.path.join(ziel, *rel.split("/")))]
    k = _kind(os.path.join(abgleich_repo, "scripts", "ks_aussen_bindungen.py"), args, env)
    try:
        erg = json.loads(k.stdout)
    except ValueError:
        return _zeile("5", False, None, "Aussen-Zaehler lieferte kein JSON (rc=%s): %s" % (k.returncode, k.stderr.strip()[:300])), None
    rot = ["%s=%d" % (a["art"], a["treffer"]) for a in erg["arten"] if a["treffer"]]
    nm = len(erg.get("nicht_messbar", []))
    return _zeile("5", erg["treffer_gesamt"] == 0 and k.returncode == 0, erg["treffer_gesamt"],
                  "Aussen-Zaehler (probe): Treffer %d%s; nicht messbar (Handgriff): %d" % (
                      erg["treffer_gesamt"], (" [" + ", ".join(rot) + "]") if rot else "", nm)), erg


def umgebung_im_wegwerf_ort(wurzel: str, basis: dict) -> dict:
    """Umgebung des Umgebungsbaus: `UV_CACHE_DIR`, `PIP_CACHE_DIR`, `TEMP`, `TMP` zeigen auf `<wurzel>/_cache/...` (unter dem
    Wegwerf-Ort). Grund (Audit Bau 3): ohne das schrieben `uv`/`pip` in die Zwischenspeicher und in TEMP des Benutzers, die Probe
    schriebe also ausserhalb des Wegwerf-Orts. Quelle der Variablen-Namen: uv-Doku (`UV_CACHE_DIR`), pip-Doku (`PIP_CACHE_DIR`),
    Windows (`TEMP`/`TMP`). Konsequenz: der erste Lauf baut ohne warmen Zwischenspeicher, `uv`/`pip` laden neu (Netz, Zeit)."""
    cache = os.path.join(wurzel, "_cache")
    env = dict(basis)
    for name, unter in (("UV_CACHE_DIR", "uv"), ("PIP_CACHE_DIR", "pip"), ("TEMP", "temp"), ("TMP", "temp")):
        ziel = os.path.join(cache, unter)
        pruefe_schreibpfad(ziel, wurzel)
        os.makedirs(ziel, exist_ok=True)
        env[name] = ziel
    return env


def baue_umgebung(wurzel: str, weg: str, req_datei: str = None) -> dict:
    """(6) Das ERZEUGTE Rezept (`ks_ort_abgleich.rezept_umgebung`, dieselbe Quelle wie `rezepte.ps1`) laeuft im Wegwerf-Ort
    mit Installation einer kleinen Anforderungs-Datei (`req_datei`, Vorgabe `requirements-adapter.txt`); „ja“ nur bei Exit 0,
    pyvenv.cfg, Praefix im Wegwerf-Ort UND `pip check` (bzw. `uv pip check`) ok. `weg`: auto = das Rezept waehlt (uv wenn
    vorhanden); uv = uv Pflicht; venv = uv fuer diesen Lauf aus dem PATH genommen (Rueckfall-Zweig des Rezepts)."""
    ziel = os.path.join(wurzel, "venv-probe")
    if not _unter(ziel, wurzel):
        raise ProbeFehler("Umgebungs-Ziel liegt nicht im Wegwerf-Ort: %s" % ziel)
    uv = shutil.which("uv")
    if weg == "uv" and not uv:
        return {"ok": False, "text": "uv angefordert, aber nicht gefunden", "weg": "uv"}
    ps = shutil.which("pwsh") or shutil.which("powershell")
    if not ps or not req_datei or not os.path.isfile(req_datei):
        return {"ok": False, "weg": "kein Lauf", "text": "Rezept nicht ausfuehrbar: PowerShell=%s, Anforderungs-Datei=%s"
                % ("ja" if ps else "fehlt", "ja" if req_datei and os.path.isfile(req_datei) else "fehlt")}
    skript = os.path.join(wurzel, "venv-rezept.ps1")
    with open(skript, "w", encoding="utf-8") as f:
        f.write("\n".join(oa.rezept_umgebung(ziel, ("-r", req_datei.replace("\\", "/")))) + "\n")
    env = umgebung_im_wegwerf_ort(wurzel, dict(os.environ))
    if weg == "venv" and uv:
        uvdir = os.path.normcase(os.path.normpath(os.path.dirname(uv)))
        env["PATH"] = os.pathsep.join(q for q in env.get("PATH", "").split(os.pathsep)
                                      if os.path.normcase(os.path.normpath(os.path.expandvars(q))) != uvdir)
    p = subprocess.run([ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", skript], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, env=env, **verborgen_kwargs())
    py = os.path.join(ziel, "Scripts", "python.exe") if os.name == "nt" else os.path.join(ziel, "bin", "python")
    cfg = os.path.isfile(os.path.join(ziel, "pyvenv.cfg"))
    prefix, check_rc = "", None
    # Welcher Zweig wirklich lief, sagt die pyvenv.cfg (uv schreibt eine Zeile `uv = <Version>`), nicht die Erwartung.
    cfg_text = _lies(os.path.join(ziel, "pyvenv.cfg"))
    uv_gebaut = any(z.strip().lower().startswith("uv") and "=" in z for z in cfg_text.splitlines())
    benutzt = "uv" if uv_gebaut else "python -m venv + pip"
    if p.returncode == 0 and os.path.isfile(py):
        q = subprocess.run([py, "-c", "import sys; print(sys.prefix)"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, **verborgen_kwargs())
        prefix = q.stdout.strip()
        argv = [uv, "pip", "check", "--python", py] if (uv_gebaut and uv) else [py, "-m", "pip", "check"]
        check_rc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                                  stdin=subprocess.DEVNULL, env=env, **verborgen_kwargs()).returncode
    im_ort = bool(prefix) and _unter(prefix, wurzel)
    ok = p.returncode == 0 and cfg and im_ort and check_rc == 0
    return {"ok": ok, "weg": benutzt, "text": "Rezept (%s, mit Installation) ausgefuehrt: rc=%s, pyvenv.cfg=%s, Praefix im Wegwerf-Ort: %s, "
            "pip check rc=%s" % (benutzt, p.returncode, "ja" if cfg else "nein", "ja" if im_ort else "nein", check_rc)}


def zeile_7(abgleich_repo: str, wurzel: str, alt: list, codex: str, env: dict) -> dict:
    """Zwei-Orte-Test (A11): `erzeugen` fuer zwei verschiedene Orte, Dateien nach Ersatz des Orts gleich."""
    baeume = []
    orte = []
    for n in ("ort_a", "ort_b"):
        ort = os.path.join(wurzel, n)
        os.makedirs(os.path.join(ort, wurzeln.HAUPTORDNER_NAME), exist_ok=True)
        ziel = os.path.join(wurzel, "ziel_" + n)
        args = ["erzeugen", "--ort", ort, "--ziel", ziel, "--repo", abgleich_repo, "--codex-datei", codex, "--json"]
        for a in alt:
            args += ["--alt-ort", a]
        k = _kind(os.path.join(abgleich_repo, "scripts", "ks_ort_abgleich.py"), args, env)
        if k.returncode != 0:
            return _zeile("7", False, None, "erzeugen fuer %s fehlgeschlagen (rc=%s): %s" % (n, k.returncode, k.stderr.strip()[:300]))
        baeume.append(_baum(ziel))
        orte.append(ort)
    a, b = baeume
    for t in (a, b):
        t.pop("protokoll.jsonl", None)

    def norm(inhalt: bytes, ort: str) -> str:
        t = inhalt.decode("utf-8", errors="replace")
        for form in sorted({ort, oa.ort_win(ort), oa.ort_slash(ort), json.dumps(ort)[1:-1]}, key=len, reverse=True):
            t = t.replace(form, "{O}")
        return t

    fehlt = sorted(set(a) ^ set(b))
    diff = [k for k in a if k in b and norm(a[k], orte[0]) != norm(b[k], orte[1])]
    drin = sum(1 for k in a if norm(a[k], orte[0]) != a[k].decode("utf-8", errors="replace"))
    return _zeile("7", len(a) > 0 and not fehlt and not diff and drin > 0, len(diff) + len(fehlt),
                  "Zwei Orte: %d Dateien, Unterschiede ausser dem Ort: %d, nur in einem Satz: %d, Dateien mit Ort: %d"
                  " (ausgenommen: protokoll.jsonl, enthaelt Zeitstempel)"
                  % (len(a), len(diff), len(fehlt), drin))


def _baum(ordner: str) -> dict:
    erg = {}
    for w, _d, fs in os.walk(ordner):
        for f in fs:
            p = os.path.join(w, f)
            with open(p, "rb") as h:
                erg[os.path.relpath(p, ordner).replace("\\", "/")] = h.read()
    return erg


def zeile_8(ziel: str, soll: str, alt: list) -> dict:
    pfad = os.path.join(ziel, "runner", "runner_sperrpfad.ps1")
    text = _lies(pfad)
    z, n = _datei_zaehlung([pfad], soll, alt)
    drin = oa.ort_win(soll) in text and "KS_RUNNER_SPERRPFAD" in text
    return _zeile("8", n == 1 and z.treffer == 0 and drin, z.treffer,
                  "Runner-Sperrpfad: Treffer alter Ort: %d, nennt den neuen Ort und die Variable: %s" % (z.treffer, "ja" if drin else "nein"))


def zeile_9(ziel: str, soll: str, alt: list) -> dict:
    dateien = [os.path.join(ziel, "benutzer", "benutzer_path.ps1"), os.path.join(ziel, "benutzer", "benutzer_hooks.ps1")]
    z, n = _datei_zaehlung(dateien, soll, alt)
    pfad_text = _lies(dateien[0])
    nennt = "KS_SYSTEM_ORT" in pfad_text and oa.ort_win(soll) in pfad_text
    return _zeile("9", n == 2 and z.treffer == 0 and nennt, z.treffer,
                  "Benutzer-PATH/Hooks (vorbereiteter Text, nach Hans' Handgriff prueft `nachpruefen`): Treffer alter Ort: %d, "
                  "setzt KS_SYSTEM_ORT auf den neuen Ort: %s" % (z.treffer, "ja" if nennt else "nein"))


def zeile_10(ziel: str, soll: str, alt: list, w_haupt: str) -> dict:
    pfad = os.path.join(ziel, "codex", "trockenlauf.json")
    try:
        with open(pfad, encoding="utf-8") as f:
            daten = json.load(f)
    except (OSError, ValueError):
        return _zeile("10", False, None, "Codex-Trockenlauf-Datei fehlt oder ist kein JSON: %s" % pfad)
    ausgabe = daten.get("ausgabe") or ""
    z = ab.zaehle_text(ausgabe, soll, alt)
    einstieg = oa.ort_slash(w_haupt) + "/scripts/hooks/codex_user_einstieg.py"
    nennt = einstieg.lower() in ausgabe.replace("\\", "/").lower()
    return _zeile("10", daten.get("exit") == 0 and z.treffer == 0 and nennt, z.treffer,
                  "Codex-Trockenlauf: exit=%s, Treffer alter Ort: %d, Hook-Befehle nennen den Probe-Ort: %s"
                  % (daten.get("exit"), z.treffer, "ja" if nennt else "nein"))


def zeile_10b(wurzel: str, claude_projekte: str, orig_arbeit: list, kopie_arbeit: list) -> dict:
    """8.8 an einer Kopie eines Projektordners: Verlauf unter neuem Namen als Kopie, Quelle unveraendert."""
    if not os.path.isdir(claude_projekte):
        return _zeile("10b", False, 0, "Claude-Projekte-Ordner nicht vorhanden: %s" % claude_projekte)
    for alt_a, neu_a in zip(orig_arbeit, kopie_arbeit):
        name = cv.kodiere(alt_a)
        quelle = os.path.join(claude_projekte, name)
        if not os.path.isdir(quelle):
            continue
        tmp = os.path.join(wurzel, "claude-projekte")
        kopiere_baum(quelle, os.path.join(tmp, name), wurzel)         # Original nur gelesen
        vorher = cv._groesse(os.path.join(tmp, name))
        eintr = [e for e in cv.plan(tmp, alt_a, neu_a) if e["alt"] == name]
        if not eintr:
            return _zeile("10b", False, 0, "kein Ordner zum Umbenennen gefunden fuer %s" % name)
        erg = cv.kopiere(tmp, eintr)
        neu = os.path.join(tmp, eintr[0]["neu"])
        ok = (erg[0]["status"] == "kopiert" and os.path.isdir(neu) and cv._groesse(os.path.join(tmp, name)) == vorher
              and cv._groesse(neu) == vorher and eintr[0]["neu"] == cv.kodiere(neu_a))
        return _zeile("10b", ok, erg[0].get("dateien") or 0,
                      "Claude-Verlauf (8.8) an einer Kopie: %s -> %s, Status: %s, Quelle unveraendert: %s"
                      % (name, eintr[0]["neu"], erg[0]["status"], "ja" if cv._groesse(os.path.join(tmp, name)) == vorher else "nein"))
    return _zeile("10b", False, 0, "kein Claude-Verlauf-Ordner fuer die Probe-Arbeitsordner gefunden in %s" % claude_projekte)


# --- Hauptablauf ------------------------------------------------------------------------

def _pruefe_wegwerf(wegwerf: str, quellen: list, echter_ort: str) -> str:
    w = os.path.realpath(wegwerf)
    if _norm(w) == _norm(echter_ort):
        raise ProbeFehler("--wegwerf-ort ist der Ort des Echt-Systems: %s" % wegwerf)
    if _unter(w, echter_ort):
        raise ProbeFehler("--wegwerf-ort liegt im Ort des Echt-Systems (%s): Pfade der Kopie waeren von denen des Originals nicht zu "
                          "unterscheiden, Wegwerf-Ort ausserhalb waehlen" % echter_ort)
    for q in quellen:
        if _unter(w, q) or _unter(q, w):
            raise ProbeFehler("--wegwerf-ort liegt in oder ueber einer Quelle (%s): die Kopie wuerde sich selbst kopieren" % q)
    if os.path.isdir(w) and any(n for n in os.listdir(w)):
        raise ProbeFehler("--wegwerf-ort ist nicht leer (nichts wird ueberschrieben oder geloescht): %s" % wegwerf)
    return w


def probe(a) -> tuple:
    orig_haupt = os.path.abspath(a.quelle_haupt or wurzeln.hauptordner_ort(env={}))
    if not os.path.isdir(os.path.join(orig_haupt, ".git")):
        raise ProbeFehler("kein Hauptordner mit .git-Verzeichnis: %s" % orig_haupt)
    orig_ort = og.ort_von(orig_haupt)
    alt = a.alt_ort or [orig_ort] + ([os.path.splitdrive(orig_ort)[0] + "/"] if os.path.splitdrive(orig_ort)[0] else [])
    repo = os.path.abspath(a.repo or os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    eintr = og.eintraege(orig_haupt)
    gesund = {_norm(e["ordner"]): e for e in eintr if e["ordner"] and not e["probleme"]}
    if a.arbeitsordner:
        orig_arbeit = [os.path.abspath(x) for x in a.arbeitsordner]
    else:      # ⚠ BAUCH: die ersten zwei gesunden Eintraege nach Namen (keine Groessen-Wahl)
        orig_arbeit = [e["ordner"] for e in eintr if e["ordner"] and not e["probleme"]][:2]
    if len(orig_arbeit) != 2:
        raise ProbeFehler("die Probe braucht zwei Arbeitsordner (gefunden: %d); --arbeitsordner zweimal angeben" % len(orig_arbeit))
    for o in orig_arbeit:
        if _norm(o) not in gesund:
            raise ProbeFehler("Arbeitsordner nicht gesund im Hauptordner registriert: %s" % o)
    fremd_quelle = os.path.abspath(a.fremd_probe) if a.fremd_probe else None
    if fremd_quelle is None:
        for f in oa.fremd_projekte(os.path.join(orig_ort, wurzeln.HAUPTORDNER_NAME + wurzeln.FREMD_ENDUNG)):
            if f["haupt"]:
                fremd_quelle = f["haupt"]
                break
    quellen = [orig_haupt] + orig_arbeit + ([fremd_quelle] if fremd_quelle else [])
    wegwerf = _pruefe_wegwerf(a.wegwerf_ort, quellen, orig_ort)
    originale = [orig_ort]      # nur der Ort selbst: ein Laufwerks-Literal waere in der Kopie auf demselben Laufwerk ueberall

    vorher = original_stand(orig_haupt, orig_arbeit)
    os.makedirs(wegwerf, exist_ok=True)
    w_haupt = os.path.join(wegwerf, wurzeln.HAUPTORDNER_NAME)
    dach = os.path.join(wegwerf, wurzeln.HAUPTORDNER_NAME + wurzeln.DACH_ENDUNG)
    kopiert = {}
    kopie_arbeit = []
    AUSGELASSEN.clear()
    LINKS_AUSGELASSEN.clear()
    ZWISCHENSPEICHER_AUSGELASSEN.clear()
    kopiere_baum(orig_haupt, w_haupt, wegwerf)
    for o in orig_arbeit:
        k = os.path.join(dach, os.path.basename(o))
        kopiere_baum(o, k, wegwerf)
        kopiert[_norm(o)] = k
        kopie_arbeit.append(k)
    w_fremd = None
    if fremd_quelle:
        w_fremd = os.path.join(wegwerf, wurzeln.HAUPTORDNER_NAME + wurzeln.FREMD_ENDUNG,
                               os.path.basename(os.path.dirname(fremd_quelle)), os.path.basename(fremd_quelle))
        kopiere_baum(fremd_quelle, w_fremd, wegwerf)
    probe_dir = os.path.join(wegwerf, PROBE_ORDNER)
    ziel = os.path.join(probe_dir, ABGLEICH_ZIEL)
    os.makedirs(ziel, exist_ok=True)
    codex = os.path.join(probe_dir, "codex_hooks.json")
    _schreibe_zeile(codex, '{"hooks": {}}')

    # (c) Sicherheits-Schritt VOR jedem git-Schreiben
    sich = sicherheits_schritt(w_haupt, wegwerf, eintr, kopiert, originale, w_fremd)
    fremd_s = {"entfernt": sich["fremd_entfernt"],
               "hooks_auf_original": fremd_hooks_hinweis(w_fremd, originale) if w_fremd else 0}
    sicher_ok = sich["summe"] == 0
    zeilen = [_zeile("S", sicher_ok, sich["summe"],
                     "Sicherheits-Schritt vor dem ersten git-Schreiben: %d Eintraege entfernt (Hauptordner), %d (Fremd-Probe), "
                     "%d umgesetzt, Pfade auf das Original: %d %s; Fremd-Probe hooksPath auf das Original: %d; "
                     "Zugangsdaten beim Kopieren ausgelassen (nie kopiert): %d %s; symbolische Links nicht kopiert: %d; "
                     "wiederherstellbare Zwischenspeicher nicht kopiert: %d"
                     % (len(sich["entfernt"]), len(fremd_s["entfernt"]), len(sich["umgesetzt"]), sich["summe"],
                        sich["auf_original"], fremd_s["hooks_auf_original"], len(AUSGELASSEN), AUSGELASSEN, len(LINKS_AUSGELASSEN),
                        len(ZWISCHENSPEICHER_AUSGELASSEN)))]
    info = {"orig_haupt": orig_haupt, "alt_orte": alt, "wegwerf_ort": wegwerf, "vorlagen_repo": repo,
            "arbeitsordner_original": orig_arbeit, "arbeitsordner_kopie": kopie_arbeit, "fremd_probe": fremd_quelle,
            "venv": None, "abgleich_geaendert": None}
    env = og.git_umgebung()
    env["KS_SYSTEM_ORT"] = wegwerf         # NUR in der Umgebung der Kindprozesse (nie im Elternprozess)
    if sicher_ok:
        abgl = os.path.join(repo, "scripts", "ks_ort_abgleich.py")
        # Eigene lokale Herkunft: die Installations-Probe braucht weder Netz
        # noch Anmeldung und kopiert keinen Inhalt aus der privaten Herkunft.
        seed = pruefe_schreibpfad(os.path.join(probe_dir, "ks-bau-quelle"), wegwerf)
        quelle = pruefe_schreibpfad(os.path.join(probe_dir, "ks-bau.git"), wegwerf)
        os.makedirs(seed)
        _git(["init", "-q", "-b", "main"], seed, pruefen=True)
        for name in ("scripts", "agents"):
            os.makedirs(os.path.join(seed, name))
            _schreibe_zeile(os.path.join(seed, name, "probe.txt"), "Lokales Probe-Material\n", wegwerf)
        _git(["add", "."], seed, pruefen=True)
        _git(_GIT_ID + ["commit", "-q", "-m", "Lokale Installations-Probe"], seed, pruefen=True)
        _git(["clone", "--bare", seed, quelle], probe_dir, pruefen=True)
        basis = ["--ort", wegwerf, "--ziel", ziel, "--repo", repo, "--hauptordner", w_haupt, "--codex-datei", codex,
                 "--ks-bau-url", quelle]
        for x in alt:
            basis += ["--alt-ort", x]
        k1 = _kind(abgl, ["anwenden"] + basis + ["--ja-echt", "--json"], env)
        k2 = _kind(abgl, ["pruefen"] + basis + ["--json"], env)
        info["abgleich_geaendert"] = k1.stdout[:2000]
        zeilen += zeile_1_2(w_haupt, wegwerf, kopie_arbeit, orig_haupt, k1.returncode, k2.returncode)
        if k1.returncode != 0:
            zeilen[-2]["text"] += " | anwenden: " + (k1.stderr or k1.stdout).strip()[:300].replace("\n", " ")
        u = baue_umgebung(probe_dir, a.venv_weg, os.path.join(repo, "requirements-adapter.txt"))
        info["venv"] = u["weg"] if "weg" in u else None
        zeilen += [zeile_3(ziel, wegwerf, alt), zeile_4(ziel, wegwerf, alt)]
        z5, _erg = zeile_5(repo, wegwerf, alt, w_haupt, ziel, env)
        zeilen.append(z5)
        zeilen.append(_zeile("6", u["ok"], 1 if u["ok"] else 0, u["text"]))
        zeilen.append(zeile_7(repo, os.path.join(probe_dir, "zwei"), alt, codex, env))
        zeilen += [zeile_8(ziel, wegwerf, alt), zeile_9(ziel, wegwerf, alt), zeile_10(ziel, wegwerf, alt, w_haupt),
                   zeile_10b(probe_dir, a.claude_projekte or ks_paths.claude_projects_dir(), orig_arbeit, kopie_arbeit)]
    else:
        for nr, was in (("1", "Git/Worktrees"), ("2", "Hook"), ("3", "Aufgaben-Dateien"), ("4", "Ueberwachung"), ("5", "Aussen-Zaehler"),
                        ("6", "Umgebung"), ("7", "Zwei-Orte-Test"), ("8", "Runner-Sperrpfad"), ("9", "PATH/Orte"),
                        ("10", "Codex"), ("10b", "Claude-Verlauf")):
            zeilen.append(_zeile(nr, False, None, "nicht gelaufen (%s): Sicherheits-Schritt rot, es wurde nichts geschrieben" % was))
    nachher = original_stand(orig_haupt, orig_arbeit)
    geaendert = sorted(k for k in set(vorher) | set(nachher) if vorher.get(k) != nachher.get(k))
    zeilen.append(_zeile("O", not geaendert, len(geaendert),
                         "Git-Verweisdateien des Originals vorher/nachher gleich: %d Dateien verglichen (.git/config, "
                         ".git/worktrees/*/gitdir des Hauptordners, .git-Datei der zwei Arbeitsordner; nicht der ganze Ordner), "
                         "veraendert: %d" % (len(vorher), len(geaendert))))
    zeilen.sort(key=_sortierschluessel)
    return zeilen, info


def _sortierschluessel(z: dict):
    nr = z["nr"]
    m = re.match(r"(\d+)(.*)", nr)
    return (1, int(m.group(1)), m.group(2)) if m else (0 if nr == "S" else 2, 0, nr)


def ausgabe(zeilen: list, kopf: str) -> str:
    z = [kopf]
    for x in zeilen:
        z.append("(%s) %-13s zahl=%s  %s" % (x["nr"], x["status"], "-" if x["zahl"] is None else x["zahl"], x["text"]))
    return "\n".join(z)


# --- nachpruefen (nur lesend) -------------------------------------------------------------

def _ohne_deklaration(text: str) -> str:
    """XML-Text ohne BOM und ohne `<?xml ...?>` (die Kodierungs-Angabe von schtasks passt nicht zum str)."""
    return re.sub(r"^\s*<\?xml[^>]*\?>", "", text.lstrip("\ufeff"), count=1)


def _xml_wert(wurzel, pfad_name: str):
    for e in wurzel.iter():
        if e.tag.split("}")[-1] == pfad_name:
            return (e.text or "").strip()
    return None


def pruefe_aufgabe(xml_ist: str, datei_soll: str) -> dict:
    """Angemeldete Aufgabe (`schtasks /query /xml`) gegen die erzeugte Datei: Befehl, Argumente, Startort."""
    try:
        ist = ET.fromstring(_ohne_deklaration(xml_ist))  # noqa: S314 - XML der lokalen schtasks-Abfrage
        soll = ET.fromstring(_ohne_deklaration(_lies(datei_soll)))  # noqa: S314 - Selbst erzeugte Aufgaben-XML als Sollwert
    except ET.ParseError as exc:
        return {"ok": False, "text": "XML nicht lesbar: %s" % exc}
    felder = ("Command", "Arguments", "WorkingDirectory")
    abw = [f for f in felder if _feld_ungleich(f, _xml_wert(ist, f), _xml_wert(soll, f))]
    return {"ok": not abw, "text": "Felder verglichen: %s (Command als eingesetzt: nur Dateiname); abweichend: %s"
                                   % (", ".join(felder), ", ".join(abw) or "keine")}


def _feld_ungleich(feld: str, ist, soll) -> bool:
    """`Command` wird bei der Registrierung bewusst eingesetzt (Interpreter-Pfad, Anleitung 16_herzschlag.md): verglichen wird
    nur der Dateiname (ohne Verzeichnis); Orts-Felder (`Arguments`, `WorkingDirectory`) streng."""
    if feld == "Command" and ist is not None and soll is not None:
        return _kanon_wert(ist).rsplit("/", 1)[-1] != _kanon_wert(soll).rsplit("/", 1)[-1]
    if feld == "Arguments":
        return _kanon_argumente(ist) != _kanon_argumente(soll)
    return _kanon_wert(ist) != _kanon_wert(soll)


def _kanon_wert(w):
    """Pfad-Feld (`WorkingDirectory`, Dateiname): Trenner, Gross/Klein und Endstrich vereinheitlicht."""
    return None if w is None else w.replace("\\", "/").rstrip("/").lower()


def _kanon_argumente(w):
    """`Arguments`: Gross-/Kleinschreibung bleibt (`-B` ist nicht `-b`); nur PFAD-Teile (Wort mit Laufwerk oder Trenner, ggf. in
    Anfuehrungszeichen) werden wie `_kanon_wert` vereinheitlicht (Trenner, Laufwerksbuchstabe, Gross/Klein nur im Pfad)."""
    if w is None:
        return None
    teile = []
    for roh in _zerlege_argumente(w):
        ist_pfad = bool(re.match(r"^[A-Za-z]:", roh)) or "\\" in roh or "/" in roh
        teile.append(_kanon_wert(roh) if ist_pfad else roh)
    return teile


def _zerlege_argumente(w: str) -> list:
    """Windows-artige Zerlegung: Leerraum trennt, Anfuehrungszeichen halten ein Argument zusammen (und fallen weg).
    So bleibt `-B "C:/KS Ort/start.py"` (2 Argumente) verschieden von `-B C:/KS Ort/start.py` (3 Argumente)."""
    teile, akt, in_anf, offen = [], [], False, False
    for ch in w:
        if ch == '"':
            in_anf, offen = not in_anf, True
        elif ch.isspace() and not in_anf:
            if offen:
                teile.append("".join(akt))
                akt, offen = [], False
        else:
            akt.append(ch)
            offen = True
    if offen:
        teile.append("".join(akt))
    return teile


def pruefe_ueberwachung(yaml_text: str, regeldatei: str, soll: str, laufwerke=None, lies=None) -> dict:
    """Geladene Konfiguration: jede Zeile unter `rule_files` nennt Pfade nur im neuen Ort und die erzeugte Regeldatei;
    die Regeldateien selbst filtern Laufwerke (`volume=~"[..]:"`) mit allen Laufwerken des Soll-Orts (`laufwerke`,
    Vorgabe: Laufwerk von `soll` + C:). `lies(pfad)` -> Text oder None (Vorgabe: Datei lesen)."""
    zeilen = yaml_text.replace("\r", "").split("\n")
    pfade, drin = [], False
    for z in zeilen:
        if re.match(r"^rule_files\s*:", z):
            drin = True
            continue
        if drin:
            m = re.match(r"^\s*-\s*['\"]?(.+?)['\"]?\s*$", z)
            if m:
                pfade.append(m.group(1))
            elif z.strip() and not z.startswith((" ", "\t", "-")):
                drin = False
    soll_pfade = []
    for z in _lies(regeldatei).splitlines():
        m = re.match(r"^\s*-\s*['\"]?(.+?)['\"]?\s*$", z)
        if m:
            soll_pfade.append(m.group(1))
    draussen = [p for p in pfade if not ab.liegt_unter(p, soll)]
    gleich = bool(soll_pfade) and sorted(_kanon(p) for p in pfade) == sorted(_kanon(p) for p in soll_pfade)
    if laufwerke is None:
        laufwerke = ["C:", os.path.splitdrive(soll)[0].upper()]
    noetig = oa.laufwerks_buchstaben(laufwerke)
    lies = lies or _lies_oder_none
    fehlt, unlesbar, filter_zahl = 0, 0, 0
    for pf in pfade:
        t = lies(pf)
        if t is None:
            unlesbar += 1
            continue
        for m in oa.VOLUME_FILTER_RE.finditer(t):
            filter_zahl += 1
            if not set(noetig) <= set(m.group(1).upper()):
                fehlt += 1
    lw_ok = bool(pfade) and unlesbar == 0 and filter_zahl > 0 and fehlt == 0
    return {"ok": bool(pfade) and not draussen and gleich and lw_ok,
            "text": "rule_files der geladenen Konfiguration: %d Pfade, ausserhalb des neuen Orts: %d, gleich der erzeugten Regeldatei: %s; "
                    "Laufwerks-Filter: %d gefunden, ohne Laufwerk(e) %s: %d, Regeldatei nicht lesbar: %d"
                    % (len(pfade), len(draussen), "ja" if gleich else "nein", filter_zahl, noetig, fehlt, unlesbar)}


def _lies_oder_none(pfad: str):
    try:
        with open(pfad, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return None


def _prometheus_yaml(url: str, datei) -> tuple:
    """(text|None, ursache)."""
    if datei:
        t = _lies(datei)
        return (t, "") if t else (None, "Konfigurationsdatei leer oder unlesbar: %s" % datei)
    try:
        with urllib.request.urlopen(url, timeout=_URL_ZEIT) as r:  # noqa: S310 - Prometheus-Endpunkt aus eigener Umzugs-CLI-Konfiguration
            daten = json.loads(r.read().decode("utf-8"))
        return daten["data"]["yaml"], ""
    except (OSError, urllib.error.URLError, ValueError, KeyError, TypeError) as exc:
        return None, "Dienst nicht erreichbar oder Antwort-Form unbekannt (%s)" % type(exc).__name__


def _hat_schreibrecht(zeile: str) -> bool:
    """Rechte-Gruppen `(..)` NACH `(DENY)` der Zeile: Schreibrecht, wenn eine davon W, M, F, WD, AD oder WA nennt."""
    rest = zeile.lower().split("(deny)", 1)[-1]
    gruppen = re.findall(r"\(([a-z,]+)\)", rest)
    return any(r in ("w", "m", "f", "wd", "ad", "wa") for g in gruppen for r in g.split(","))


RUNNER_SID = "S-1-5-20"
# Bekannte Namensformen der SID S-1-5-20 (englisch, deutsch; Quelle: docs/belege/startkoordination/e0_b2_rechte_probe_ausgabe.txt
# zeigt `NT-AUTORITAET\Netzwerkdienst` auf diesem Rechner). Nur ASCII-Teile: die OEM-Codepage macht aus `Ä` Ersatzzeichen.
_RUNNER_NAMEN = ("network service", "networkservice", "netzwerkdienst", RUNNER_SID.lower())


def runner_konto_namen() -> tuple:
    """Namen des Runner-Dienstkontos (SID S-1-5-20) kleingeschrieben: die bekannten Formen PLUS der auf diesem Rechner
    aufgeloeste Name (`SecurityIdentifier.Translate`, nur lesend; Ausfall -> nur die bekannten Formen)."""
    namen = list(_RUNNER_NAMEN)
    try:
        q = subprocess.run(["powershell", "-NoProfile", "-Command",
                            "([System.Security.Principal.SecurityIdentifier]'%s').Translate([System.Security.Principal.NTAccount]).Value" % RUNNER_SID],
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           stdin=subprocess.DEVNULL, timeout=_URL_ZEIT, **verborgen_kwargs())
        wert = q.stdout.strip().lower().split("\\")[-1] if q.returncode == 0 else ""
        if wert and wert not in namen:
            namen.append(wert)
    except (OSError, subprocess.SubprocessError):
        pass
    return tuple(namen)


def pruefe_sperre(icacls_text: str, konto: tuple = None) -> dict:
    """Ausgabe von `icacls <Sperrpfad>` (nur lesend): 'ja' nur, wenn ein Deny-Eintrag `(DENY)` fuer das Runner-Konto
    (SID S-1-5-20, sprachneutral: englischer, deutscher und aufgeloester Name sowie die SID selbst) mit Schreibrecht
    (`W` oder `(OI)(CI)` + `W`) vorhanden ist. Quelle der Form: Windows-`icacls`-Ausgabe `KONTO:(DENY)(W)`."""
    namen = tuple(n.lower() for n in (konto if konto is not None else runner_konto_namen()))
    treffer = [z for z in icacls_text.splitlines() if any(n in z.lower() for n in namen) and "(deny" in z.lower()]
    schreib = [z for z in treffer if _hat_schreibrecht(z)]
    return {"ok": bool(schreib), "zahl": len(schreib),
            "text": "Zugriffssperre (icacls, nur lesend): Deny-Eintraege fuer das Runner-Konto (%s) mit Schreibrecht: %d" % (RUNNER_SID, len(schreib))}


ZEILE_9_ARTEN = ("benutzer_path", "benutzer_hooks", "programm_orte", "orts_variablen", "runner_sperrpfad")


WORKFLOW_REL = (".github", "workflows", "ks-tests-pc.yml")
_FESTER_SPERRPFAD_RE = re.compile(r"else \{ '([^']+)' \}")


def wirksamer_sperrpfad(env: dict, repo: str) -> tuple:
    """(wert, quelle) wie der Workflow ihn bestimmt: `KS_RUNNER_SPERRPFAD` > `KS_SYSTEM_ORT` > fester Sperrpfad.
    Der feste Rueckfall wird aus `.github/workflows/ks-tests-pc.yml` gelesen (Quelle: Wurzel-Vertrag K4, Haupt-PC);
    fehlt die Datei oder die Zeile, ist das ein lauter Abbruch (kein stiller Ersatzwert)."""
    if env.get("KS_RUNNER_SPERRPFAD"):
        return env["KS_RUNNER_SPERRPFAD"], "KS_RUNNER_SPERRPFAD"
    if env.get("KS_SYSTEM_ORT"):
        return env["KS_SYSTEM_ORT"], "KS_SYSTEM_ORT"
    datei = os.path.join(repo, *WORKFLOW_REL)
    for zeile in _lies(datei).splitlines():
        if "$probeOrdner = if" in zeile:
            m = _FESTER_SPERRPFAD_RE.search(zeile)
            if m:
                return m.group(1), "fester Sperrpfad (Workflow-Datei)"
    raise ProbeFehler("fester Sperrpfad nicht aus %s lesbar" % datei)


def zeile_9_nachpruefen(arten: list, sperr: tuple = None, soll: str = None, alt: list = None) -> dict:
    """Pruefzeile (9) aus den Zaehler-Arten. 'ja' nur, wenn JEDE der fuenf Arten vorhanden ist und `status="gemessen"`,
    `geprueft>0` (oder ausgewiesen leer: Status NICHT_GESETZT mit geprueft 0), `treffer=0` und `k2_fehlt=0` hat
    (Audit Bau 3: Treffer-Summe 0 allein verdeckte nicht messbare Arten). Sonst 'nein' (Treffer/fehlende Programm-Orte)
    bzw. 'offen' (Handgriff: nicht gemessen) mit Grund je Art."""
    nach = {x.get("art"): x for x in arten}
    treffer = sum(int(x.get("treffer") or 0) for x in arten)
    luecken, teile = [], []
    for name in ZEILE_9_ARTEN:
        x = nach.get(name)
        if x is None:
            luecken.append("%s: Art fehlt im Zaehler-Ergebnis" % name)
            continue
        status, geprueft, k2 = x.get("status"), int(x.get("geprueft") or 0), int(x.get("k2_fehlt") or 0)
        leer = status == ab.NICHT_GESETZT and geprueft == 0
        if not ((status == "gemessen" and geprueft > 0) or leer):
            luecken.append("%s: nicht nachgewiesen (Status %r, geprueft %d)" % (name, status, geprueft))
        if k2:
            luecken.append("%s: %d Programm-/Ort-Angabe(n) nicht lesbar (K2 fehlt)" % (name, k2))
        teile.append("%s=%d%s" % (name, int(x.get("treffer") or 0), " leer" if leer else ""))
    if sperr and soll:
        wert, quelle = sperr
        ausserhalb = not ab.liegt_unter(wert, soll)
        treffer += 1 if ausserhalb else 0
        teile.append("wirksamer Sperrpfad aus %s: %s" % (quelle, "ausserhalb des Soll-Orts" if ausserhalb else "unter dem Soll-Ort"))
    text = "Benutzer-PATH/Hooks/Programm-Orte (Zaehler echt, nur lesend): Treffer %d [%s]" % (treffer, ", ".join(teile))
    if treffer:
        return _zeile("9", False, treffer, text)
    if luecken:
        return _zeile("9", None, None, "Handgriff offen: %s; %s" % ("; ".join(luecken), text), status="offen")
    return _zeile("9", True, 0, text)


def nachpruefen(a) -> list:
    wegwerf = os.path.realpath(a.wegwerf_ort)
    ergebnis = os.path.join(wegwerf, PROBE_ORDNER, ERGEBNIS_DATEI)
    try:
        with open(ergebnis, encoding="utf-8") as f:
            info = json.load(f)
    except (OSError, ValueError) as exc:
        raise ProbeFehler("Ergebnis der Probe nicht lesbar (%s): erst `probe` laufen lassen: %s" % (ergebnis, exc)) from exc
    alt = info.get("alt_orte") or []
    ziel = os.path.join(wegwerf, PROBE_ORDNER, ABGLEICH_ZIEL)
    zeilen = []
    # Aufgabe
    if not a.aufgabe_name:
        zeilen.append(_zeile("A", None, None, "Handgriff offen: Probe-Aufgabe nicht angegeben (--aufgabe-name, --aufgabe-datei)", status="offen"))
    else:
        datei = os.path.join(ziel, "aufgaben", a.aufgabe_datei or "")
        if not a.aufgabe_datei or not os.path.isfile(datei):
            raise ProbeFehler("--aufgabe-datei fehlt oder liegt nicht unter %s" % os.path.join(ziel, "aufgaben"))
        if a.schtasks_xml_datei:
            xml_ist = _lies(a.schtasks_xml_datei)
        else:
            p = subprocess.run(["schtasks", "/query", "/tn", a.aufgabe_name, "/xml"], capture_output=True, text=True,
                               encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, **verborgen_kwargs())
            xml_ist = p.stdout if p.returncode == 0 else ""
        if not xml_ist.strip():
            zeilen.append(_zeile("A", None, None, "nicht messbar: Aufgabe %s nicht lesbar (nicht angelegt?)" % a.aufgabe_name, status="nicht messbar"))
        else:
            r = pruefe_aufgabe(xml_ist, datei)
            z = ab.zaehle_text(xml_ist, info["wegwerf_ort"], alt)
            zeilen.append(_zeile("A", r["ok"] and z.treffer == 0, z.treffer, "Aufgabe %s: %s; Treffer alter Ort: %d" % (a.aufgabe_name, r["text"], z.treffer)))
    # Ueberwachung
    text, ursache = _prometheus_yaml(a.prometheus_url, a.prometheus_konfig_datei)
    if text is None:
        zeilen.append(_zeile("U", None, None, "nicht messbar: %s (Handgriff: Dienst auf die erzeugte Regeldatei umstellen)" % ursache, status="nicht messbar"))
    else:
        r = pruefe_ueberwachung(text, os.path.join(ziel, "ueberwachung", "prometheus_rule_files.yml"), info["wegwerf_ort"])
        zeilen.append(_zeile("U", r["ok"], 0 if r["ok"] else 1, r["text"]))
    # Zugriffssperre am neuen Ort (nur lesend): `icacls <Sperrpfad>`
    sperr = info["wegwerf_ort"]
    if a.icacls_datei:
        ic = _lies(a.icacls_datei)
    else:
        try:
            q = subprocess.run(["icacls", sperr], capture_output=True, text=True, encoding="utf-8", errors="replace",
                               stdin=subprocess.DEVNULL, timeout=_URL_ZEIT, **verborgen_kwargs())
            ic = q.stdout if q.returncode == 0 else ""
        except (OSError, subprocess.SubprocessError):
            ic = ""
    if not ic.strip():
        zeilen.append(_zeile("Z", None, None, "Handgriff offen: Zugriffssperre nicht lesbar (`icacls %s`; Handgriff `runner_sperrpfad.ps1` "
                                              "noch nicht ausgefuehrt oder kein Windows)" % sperr, status="offen"))
    else:
        r = pruefe_sperre(ic)
        if r["ok"]:
            zeilen.append(_zeile("Z", True, r["zahl"], r["text"]))
        else:
            zeilen.append(_zeile("Z", None, 0, "Handgriff offen: " + r["text"] + " (kein Deny-Eintrag fuer den Runner-Dienst gefunden)",
                                 status="offen"))
    # Orca: Sichtprobe
    zeilen.append(_zeile("R", None, None, "Orca-Liste: Handprobe durch Hans (Sichtprobe in der App), kein Skript-Beleg; Befehle: %s"
                         % os.path.join(ziel, "orca", "orca_befehle.ps1"), status="offen"))
    # (9) Benutzer-PATH und Programm-Orte: Zaehler `echt` (nur lesend)
    if a.benutzer_zaehler == "aus":
        zeilen.append(_zeile("9", None, None, "Benutzer-Zaehler nicht gelaufen (--benutzer-zaehler aus)", status="offen"))
    else:
        args = ["--modus", "echt", "--ort", info["wegwerf_ort"], "--hauptordner", os.path.join(info["wegwerf_ort"], wurzeln.HAUPTORDNER_NAME), "--json"]
        for x in alt:
            args += ["--alt-ort", x]
        k = _kind(os.path.join(info["vorlagen_repo"], "scripts", "ks_aussen_bindungen.py"), args, og.git_umgebung())
        try:
            erg = json.loads(k.stdout)
            arten = [x for x in erg["arten"] if x["art"] in ("benutzer_path", "benutzer_hooks", "programm_orte", "orts_variablen", "runner_sperrpfad")]
            try:
                sperr = wirksamer_sperrpfad(dict(os.environ), info["vorlagen_repo"])
            except (ProbeFehler, OSError) as exc:
                sperr = None
                arten.append({"art": "runner_sperrpfad", "status": "nicht messbar (%s)" % exc, "geprueft": 0,
                              "treffer": 0, "k2_fehlt": 0})
                arten[:] = [x for i, x in enumerate(arten) if not (x["art"] == "runner_sperrpfad" and i < len(arten) - 1)]
            zeilen.append(zeile_9_nachpruefen(arten, sperr, info["wegwerf_ort"], alt))
        except (ValueError, KeyError):
            zeilen.append(_zeile("9", None, None, "nicht messbar: Zaehler lieferte kein JSON (rc=%s)" % k.returncode, status="nicht messbar"))
    return zeilen


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("modus", choices=("probe", "nachpruefen"))
    ap.add_argument("--wegwerf-ort", required=True, help="leerer Ordner: der NEUE Ort der Probe (alles Geschriebene liegt hier)")
    ap.add_argument("--quelle-haupt", default=None, help="Hauptordner des Echt-Systems (nur gelesen); Vorgabe: wurzeln ohne Einstellung")
    ap.add_argument("--arbeitsordner", action="append", default=None, help="Original-Arbeitsordner (genau zwei); Vorgabe: die ersten zwei gesunden")
    ap.add_argument("--fremd-probe", default=None, help="Grundkopie eines Fremd-Projekts (nur gelesen); Vorgabe: das erste vorhandene")
    ap.add_argument("--alt-ort", action="append", default=None, help="alter Ort (mehrfach); Vorgabe: Ort des Hauptordners + Laufwerk")
    ap.add_argument("--repo", default=None, help="Repo mit Skripten und Vorlagen; Vorgabe: Repo dieses Skripts")
    ap.add_argument("--claude-projekte", default=None, help="Claude-Projekte-Ordner (nur gelesen); Vorgabe: ks_paths")
    ap.add_argument("--venv-weg", choices=("auto", "uv", "venv"), default="auto", help="Umgebung (6): uv wenn vorhanden, sonst venv")
    ap.add_argument("--aufgabe-name", default=None, help="nachpruefen: Name der von Hans angelegten Probe-Aufgabe")
    ap.add_argument("--aufgabe-datei", default=None, help="nachpruefen: erzeugte Datei unter aufgaben/ (z. B. pr-tag.task.xml)")
    ap.add_argument("--schtasks-xml-datei", default=None, help="nachpruefen: XML-Ausgabe von `schtasks /query /tn <Name> /xml` aus Datei statt Abfrage")
    ap.add_argument("--icacls-datei", default=None, help="nachpruefen: Ausgabe von `icacls <Wegwerf-Ort>` aus Datei statt Abfrage")
    ap.add_argument("--prometheus-url", default=PROMETHEUS_URL)
    ap.add_argument("--prometheus-konfig-datei", default=None, help="nachpruefen: geladene Konfiguration aus Datei statt Dienst")
    ap.add_argument("--benutzer-zaehler", choices=("echt", "aus"), default="echt", help="nachpruefen (9): Zaehler `echt` (nur lesend)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        if a.modus == "probe":
            zeilen, info = probe(a)
            kopf = "Umzugs-Probe Wegwerf-Ort=%s Original=%s Vorlagen/Skripte=%s" % (info["wegwerf_ort"], info["orig_haupt"], info["vorlagen_repo"])
            with open(os.path.join(info["wegwerf_ort"], PROBE_ORDNER, ERGEBNIS_DATEI), "w", encoding="utf-8", newline="\n") as f:
                json.dump(dict(info, zeilen=zeilen), f, ensure_ascii=True, indent=1)
            rot = [z for z in zeilen if z["status"] != "ja"]
        else:
            zeilen = nachpruefen(a)
            kopf = "Umzugs-Probe nachpruefen Wegwerf-Ort=%s (nur lesend)" % a.wegwerf_ort
            rot = [z for z in zeilen if z["status"] == "nein"]
    except (ProbeFehler, og.OrtGitFehler, wurzeln.WurzelFehler, OSError) as exc:
        print("FEHLER: %s" % exc, file=sys.stderr)
        return 2
    if a.json:
        print(json.dumps({"zeilen": zeilen}, ensure_ascii=True, indent=1))
    else:
        print(ausgabe(zeilen, kopf))
        offen = [z["nr"] for z in zeilen if z["status"] in ("offen", "nicht messbar")]
        print("%s: %d Zeile(n) nicht ja%s" % ("ROT" if rot else "GRUEN", len(rot),
                                              ("; Handgriff offen/nicht messbar: " + ", ".join(offen)) if offen and a.modus == "nachpruefen" else ""))
    return 1 if rot else 0


if __name__ == "__main__":
    sys.exit(main())
