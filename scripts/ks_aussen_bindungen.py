"""Aussen-Zaehler der Ort-Unabhaengigkeit (W-KSBAU-8, Etappe 8.1, Ticket #3608).

Laien-Ebene: Das System soll an einen anderen Ort ziehen koennen. Dieser Zaehler
schaut NUR LESEND nach, welche Bindungen an den alten Ort ausserhalb des
Repos noch haengen (Git-Verweise, angemeldete Aufgaben, Ueberwachung, Benutzer-
Einstellungen, Umgebungen, Pfad-Variablen) und meldet je Art eine Zahl. Zeigt er
einen Treffer, ist der Exit-Code ungleich 0.

Technik: vier Klassen (Quelle: Wurzel-Vertrag §7.3 + Bauplan 8.1, hier nicht
wiederholt; die Variablen-Klassen werden aus der Tabelle des Vertrags gelesen):
K1 systemort-abhaengig (muss unter dem Soll-Ort liegen, sonst Verstoss), K2 erlaubter
Rechner-Pfad (nur Existenz, Zahl "fehlt"), K3 alter Ort (Treffer), K4 beabsichtigter
Schutzpfad (nie gezaehlt, nie gelesen). Treffer = K3-Fund oder K1-Verstoss.

Modi: `echt` prueft das Echt-System, `probe` nur, was die Probe im Wegwerf-Ort selbst
erzeugt (Git-Verweise der Probe-Repos, `--erzeugt`-Dateien, `--vorbereitet`-Texte mit fester
Satz-Pruefung, `pyvenv.cfg` im Ort, Repo-Muster). Datei-Inhalte liest nur `_lies_text` mit ERLAUBNISLISTE (nur bekannte Bindungs-Arten);
daneben lesen `ks_ort_git` (je eine Zeile `gitdir`/`.git` und `git config`) und `git grep`/`git ls-files` (gleiche Pfadliste als Pathspec) das Repo;
Zugangsdaten-Dateien (`.runner`, `.credentials*`, `.env*`, `*.key` ...) und der K4-Schutzpfad werden NIE geoeffnet
(„nicht messbar, Handgriff"). Werte von Orts-Variablen und Datei-Inhalte werden nie
ausgegeben, nur Klasse und Zahl. Das Skript schreibt nirgends.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field

try:
    from scripts import wurzeln
    from scripts import ks_bau_lauf_messung as _messlatte
    from scripts.codex_haken_einrichten import system_datei
except ImportError:  # Aufruf als `python scripts/ks_aussen_bindungen.py`
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from scripts import wurzeln
    from scripts import ks_bau_lauf_messung as _messlatte
    from scripts.codex_haken_einrichten import system_datei

# Quelle: Bauplan 8.1 Muster-Regel, woertlich; Gross-/Kleinschreibung egal (Windows-
# Pfade). Konsequenz: jede Fundstelle des Schluessel-Orts ist K4 (nicht gezaehlt).
K4_MUSTER = re.compile("(G" + ":|//g|/g)/config" + r"\.txt", re.IGNORECASE)
# Quelle: Bauplan 8.1 Art (2): die zwei Muster, einmal in der Messlatte (Konstanten
# C23/C24 und Ausschluesse dort; eine Quelle, keine Doppelpflege).
REPO_MUSTER = (_messlatte.C23_MUSTER, _messlatte.C24_MUSTER)
REPO_AUSSCHLUESSE = tuple(_messlatte.GREP_AUSSCHLUESSE)

# ERLAUBNISLISTE statt Sperrliste (Audit Runde 3, Kern Halt 2): gelesen wird nur, was eine
# bekannte Bindungs-Art ist. Alles andere (`.env.local`, `*.key`, `*.pem`, `id_rsa` ...) wird
# nicht geoeffnet. Quelle: Bauplan 8.1 Arten (Aufgaben-XML, Git-Konfiguration, Hooks, Umgebungs-
# Konfiguration). Konsequenz: eine unbekannte Datei zaehlt als "nicht gelesen", nie als sauber.
ERLAUBTE_ENDUNGEN = (".xml", ".yml", ".yaml", ".json", ".cfg", ".ini", ".toml",
                     ".ps1", ".cmd", ".bat", ".sh", ".py")
ERLAUBTE_NAMEN = (".gitconfig", "config", ".git", "gitdir", "pyvenv.cfg",
                  "commit-msg", "pre-commit", "pre-push")
# Zweite Schicht innerhalb der Erlaubnisliste: `.credentials.json`/`token.json` haben eine
# erlaubte Endung, sind aber Zugangsdaten. Namensteile (klein) und Namen, nie geoeffnet.
_VERBOTEN_NAMEN = (".runner", ".env", ".netrc", ".npmrc", ".pypirc")
_VERBOTEN_PRAEFIX = (".credentials", ".env.", ".runner")
_VERBOTEN_TEILE = ("credential", "secret", "token", "passw", "id_rsa", "id_ed25519", "id_ecdsa", "id_dsa",
                   "apikey", "api_key")
#: Schluessel-/Zertifikat-Endungen (Quelle: Audit-Einwand zu Schluesseldateien `*.key`, `*.pem`, ...). Gleiche
#: Erkennung fuer Zaehler (`darf_lesen`), `git grep`-Pathspec und Kopierfilter der Probe.
_VERBOTEN_ENDUNGEN = (".key", ".pem", ".pfx", ".p12", ".ppk", ".kdbx")
# `git grep` bekommt dieselbe Liste als Pathspec: Einschluss nur der erlaubten Arten, danach
# Ausschluss der Zugangsdaten-Namen und des K4-Schutzpfads (`**/` = jede Tiefe, Gross/Klein egal).
ERLAUBT_PATHSPEC = tuple(":(glob,icase)**/*" + e for e in ERLAUBTE_ENDUNGEN) +     tuple(":(glob,icase)**/" + n for n in ERLAUBTE_NAMEN)
# Repo-Suche (Art 2): zusaetzlich die versionierten Doku-/Text-Dateien (Regeln, Doku, Hinweise), in
# denen Orts-Literale stehen koennen (Audit Runde 1: sonst zaehlten sie still als sauber). Quelle:
# Bauplan 8.1 Art (2) "im Repo"; Zugangsdaten-Namen und K4 bleiben ausgeschlossen. Konsequenz:
# alles, was weder hier noch in der Erlaubnisliste steht, wird als "nicht gelesen" ausgewiesen.
REPO_DOKU_ENDUNGEN = (".md", ".txt", ".rst")
REPO_PATHSPEC = ERLAUBT_PATHSPEC + tuple(":(glob,icase)**/*" + e for e in REPO_DOKU_ENDUNGEN)
ZUGANGS_AUSSCHLUESSE = tuple(
    ":(exclude,glob,icase)**/" + n for n in (_VERBOTEN_NAMEN + tuple(p + "*" for p in _VERBOTEN_PRAEFIX)
                                             + tuple("*" + t + "*" for t in _VERBOTEN_TEILE)
                                             + tuple("*" + e for e in _VERBOTEN_ENDUNGEN))
) + (":(exclude,glob,icase)**/g/config.txt",)    # K4-Schutzpfad-Datei, laut Hans (2026-12-18) laengst geloescht; Ausschluss bleibt als Schutz, falls sie wieder entsteht
# Quelle: Wurzel-Vertrag §7.3 (Klasse Rechner-Pfad) + Bauplan 8.1 K2: nur Existenz.
RECHNER_ABLAGEN = (("LOCALAPPDATA", "ks-bau"), ("~", ".orca/bots"))
NICHT_MESSBAR_RUNNER ="nicht messbar, Handgriff (Zugangsdaten, Zahl der Zeilen mit altem Ort liefert Hans)"
# Quelle: Bauplan 8.1 (nicht lesbare Arten ausweisen). Konsequenz: eine Variable, die auf dem
# Rechner nicht gesetzt ist, zaehlt als "nicht messbar", nie als sauber.
NICHT_GESETZT = "nicht messbar (Variable nicht gesetzt)"
NICHT_MESSBAR_ORCA = "nicht messbar, Handgriff (Orca-Datenbank wird nie gelesen, Sichtprobe in der App)"

# Vorbereitete Texte (8.3, B-Hinweis c): `ks_ort_abgleich.py erzeugen` schreibt sie mit EINEM festen Satz in
# der ersten Zeile; `probe` prueft den Satz (Art und Ort stimmen) und zaehlt den Rest wie `--erzeugt`.
# Quelle: Bauplan 8.1 (probe: "vorbereitete Texte fuer Benutzer-Hooks, PATH und Runner-Sperrpfad").
# Konsequenz: ein Text ohne den Satz oder mit anderem Ort zaehlt als Treffer (K1), nie als sauber.
VORBEREITET_SATZ = "KS-ORT-ABGLEICH vorbereitet %s fuer Ort %s"
VORBEREITET_ARTEN = ("benutzer_hooks", "benutzer_path", "runner_sperrpfad")
_VORBEREITET_RE = re.compile(r"KS-ORT-ABGLEICH vorbereitet (\S+) fuer Ort (.+?)\s*(?:[\"',]|$)", re.M)

# Quelle: Wurzel-Vertrag §7.3, Tabelle; relativ zum Repo dieses Skripts.
VERTRAG_REL = ("docs", "referenz", "REFERENZ_Wurzel-Vertrag.md")
# Eigene Arten statt Sammel-Art (keine Doppelzaehlung).
_EIGENE_ART_VARIABLEN = {"KS_RUNNER_SPERRPFAD", "KS_TEST_PYTHON", "KS_ORCA_BIN", "KS_GH_BIN"}
_PROGRAMM_ORTE = ("KS_TEST_PYTHON", "KS_ORCA_BIN", "KS_GH_BIN")
# Quelle: Bauplan 8.3/8.6 (Rechner-Orte ausserhalb des Repos). Konsequenz: weitere
# Umgebungen findet nur `--venv`; im Modus probe sucht der Zaehler alle `pyvenv.cfg`
# im Ort (Dauer proportional zur Probe-Kopie, `.git` ausgenommen).
def prometheus_konfig(kandidaten: tuple[str, str] = (
        "C:/ProgramData/Prometheus/prometheus.yml", "C:/prometheus/prometheus.yml")) -> str:
    """Rechner-Orte (#5430): erster vorhandener, sonst neuer Ort fuer die Fehlanzeige."""
    for pfad in kandidaten:
        if os.path.isfile(pfad):
            return pfad
    return kandidaten[0]


PROMETHEUS_KONFIG = prometheus_konfig()
_VENV_FEST = ("C:/ks-runner-py",)
_ZEITLIMIT = 120  # Wartezeit fuer schtasks/git, kein Produkt-Limit


from scripts.ks_ort_git import OrtGitFehler, git_lauf  # noqa: E402
from scripts.start_hilfe import verborgen_kwargs  # noqa: E402


class AussenFehler(RuntimeError):
    pass


# --- Pfad-Hilfen -------------------------------------------------------------

_TOKEN_RE = re.compile(r"(?:[A-Za-z]:|//[A-Za-z]|(?<![\w.:/])/[A-Za-z])/[^\s\"'<>|,;)]+")


def kanon(pfad: str) -> str:
    """Kanonische Form `x:/rest` (klein, Schraegstrich, ohne End-Schraegstrich);
    die Kurzformen mit Laufwerksbuchstabe als erstem Segment (Doppel- oder Einfach-
    Schraegstrich davor) werden zu `x:/rest`. Kein Muster-Literal im Quelltext."""
    p = re.sub(r"[\\/]+", "/", pfad.strip()).lower()
    m = re.match(r"^/([a-z])(?:/|$)", p)
    if m:
        p = m.group(1) + ":" + p[2:]
    return p.rstrip("/")


def liegt_unter(pfad: str, ort: str) -> bool:
    p, o = kanon(pfad), kanon(ort)
    return p == o or p.startswith(o + "/")


def ist_absolut(pfad: str) -> bool:
    return bool(re.match(r"^([A-Za-z]:[\\/]|[\\/])", pfad.strip()))


def _system_token(token: str) -> bool:
    # Alt `Bau_System[...]`; neu die Grundkopien und Ticket-Ordner `<Ort>/<projekt>/(_haupt|<nr>)`.
    return re.search(r"/(bau_system(\.worktrees|\.fremd)?|(ks-bau|kalter-stern)/(_haupt|[0-9]+))(/|$)",
                     kanon(token)) is not None


@dataclass
class Zaehlung:
    k1: int = 0       # Verstoss: systemort-abhaengig, nicht unter dem Soll-Ort
    k3: int = 0       # alter Ort
    k4: int = 0       # Schutzpfad, nicht gezaehlt
    ok: int = 0       # unter dem Soll-Ort
    fehlt: int = 0    # K2: erlaubter Rechner-Pfad fehlt

    @property
    def treffer(self) -> int:
        return self.k1 + self.k3

    def add(self, andere: "Zaehlung") -> None:
        for f in ("k1", "k3", "k4", "ok", "fehlt"):
            setattr(self, f, getattr(self, f) + getattr(andere, f))


def klassifiziere(token: str, soll: str, alt: list, *, abgeleitet: bool = False) -> str:
    """'K4' | 'ok' | 'K3' | 'K1' | 'fremd' fuer einen Pfad. Reihenfolge: Schutzpfad
    zuerst, dann Soll-Ort, dann alter Ort, dann (nur systemort-abhaengig bzw. mit
    Bau_System-Segment) Verstoss."""
    if K4_MUSTER.search(token.replace("\\", "/")):
        return "K4"
    if liegt_unter(token, soll):
        return "ok"
    if any(liegt_unter(token, a) for a in alt):
        return "K3"
    if abgeleitet or _system_token(token):
        return "K1"
    return "fremd"


_LEER = "\x00"   # Platzhalter fuer ein Leerzeichen innerhalb eines Orts


def _schuetze_leerzeichen(text: str, orte: list) -> str:
    """Orte mit Leerzeichen enden sonst am ersten Leerzeichen (Token-Erkennung):
    ihre woertlichen Fundstellen (Schraegstrich-Form, Gross/Klein egal) bekommen
    einen Platzhalter, der vor dem Klassifizieren zurueckgetauscht wird."""
    for o in orte:
        o_s = re.sub(r"[\\/]+", "/", o.strip()).rstrip("/")
        if not re.search(r"\s", o_s):
            continue
        muster = re.compile(re.escape(o_s), re.IGNORECASE)
        text = muster.sub(lambda m: re.sub(r"\s", _LEER, m.group(0)), text)
    return text


def zaehle_text(text: str, soll: str, alt: list) -> Zaehlung:
    z = Zaehlung()
    norm = _schuetze_leerzeichen(re.sub(r"\\+", "/", text), [soll, *alt])
    for tok in _TOKEN_RE.findall(norm):
        tok = tok.replace(_LEER, " ")
        k = klassifiziere(tok, soll, alt)
        if k == "K4":
            z.k4 += 1
        elif k == "ok":
            if _system_token(tok):
                z.ok += 1
        elif k == "K3":
            z.k3 += 1
        elif k == "K1":
            z.k1 += 1
    return z


def zaehle_wert(wert: str, soll: str, alt: list, *, abgeleitet: bool) -> Zaehlung:
    z = Zaehlung()
    k = klassifiziere(wert, soll, alt, abgeleitet=abgeleitet)
    if k == "K4":
        z.k4 += 1
    elif k == "ok":
        z.ok += 1
    elif k == "K3":
        z.k3 += 1
    elif k == "K1":
        z.k1 += 1
    return z


# --- Lesen (einziger Weg zu Datei-Inhalten) -----------------------------------

#: Konto-Ordner, die nie betreten oder gelesen werden (Segment-Name, klein geschrieben). Quelle: AGENTS.md
#: „Keine Schlüssel-Dateien öffnen“ (SSH/AWS/Azure + gleichartige Konto-Ordner); Folge: Datei darunter -> nicht lesbar.
_GESCHUETZTE_ORDNER = frozenset({".ssh", ".aws", ".azure", ".gnupg", ".docker", ".kube"})
#: Dieselbe Sperre als Ausschluss-Pathspecs fuer `git grep` (eine Liste, zwei Schreibweisen; `**/` = jede Tiefe).
KONTO_AUSSCHLUESSE = tuple(":(exclude,glob,icase)**/%s/**" % n for n in sorted(_GESCHUETZTE_ORDNER)) + (
    ":(exclude,glob,icase)**/.config/gh/**", ":(exclude,glob,icase)**/*credential*/**")


def zugangs_name(name: str) -> bool:
    """Wahr, wenn ein Datei-/Ordnername nach Zugangsdaten aussieht (gleiche Liste wie `darf_lesen`)."""
    n = name.lower()
    return (n in _VERBOTEN_NAMEN or n.startswith(_VERBOTEN_PRAEFIX) or n.endswith(_VERBOTEN_ENDUNGEN)
            or any(t in n for t in _VERBOTEN_TEILE))


def geschuetzter_ordner(pfad: str) -> bool:
    """Wahr, wenn irgendein Pfad-Segment ein Konto-Ordner ist (`.ssh`, `.aws`, `.azure`, `.gnupg`, `.docker`,
    `.kube`, `.config/gh`, Credential-Ordner)."""
    seg = [t.lower() for t in pfad.replace("\\", "/").split("/") if t]
    if any(t in _GESCHUETZTE_ORDNER or "credential" in t for t in seg):
        return True
    return any(a == ".config" and b == "gh" for a, b in zip(seg, seg[1:]))


def darf_lesen(pfad: str, zusatz_endungen: tuple = ()) -> bool:
    """Erlaubnisliste (ERLAUBTE_ENDUNGEN/ERLAUBTE_NAMEN, plus die Endungen, die der Aufrufer
    fuer eine bekannte Repo-Datei nennt) UND keine Zugangsdaten-Namen UND kein K4-Schutzpfad."""
    p = pfad.replace("\\", "/")
    if K4_MUSTER.search(p) or geschuetzter_ordner(p):
        return False
    name = os.path.basename(p).lower()
    if zugangs_name(name):
        return False
    return name in ERLAUBTE_NAMEN or name.endswith(ERLAUBTE_ENDUNGEN + tuple(zusatz_endungen))


def _lies_text(pfad: str, zusatz_endungen: tuple = ()):
    """Text oder None, wenn die Datei nicht gelesen werden darf/kann."""
    if not darf_lesen(pfad, zusatz_endungen):
        return None
    try:
        with open(pfad, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return None


# --- Klassenliste aus dem Vertrag --------------------------------------------

def lese_klassenliste(vertrag_pfad: str) -> dict:
    """{VARIABLE: 'abgeleitet'|'naht'|'betrieb'|'rechner'|'schutz'} aus der Tabelle
    in §7.3 des Wurzel-Vertrags. Fehlt Tabelle oder Datei: lauter Abbruch."""
    text = _lies_text(vertrag_pfad, (".md",))   # bekannte Repo-Doku, kein Zugangsdatum
    if text is None:
        raise AussenFehler("Wurzel-Vertrag nicht lesbar: %s" % vertrag_pfad)
    m = re.search(r"^### 7\.3[^\n]*\n(.*?)(?=^#{2,3} |\Z)", text, re.S | re.M)
    if not m:
        raise AussenFehler("Abschnitt 7.3 fehlt im Wurzel-Vertrag")
    erg = {}
    for zeile in m.group(1).splitlines():
        if not zeile.startswith("|"):
            continue
        zellen = [c.strip() for c in zeile.strip().strip("|").split("|")]
        if len(zellen) < 2:
            continue
        namen = [n for n in re.findall(r"`([^`]+)`", zellen[0]) if re.fullmatch(r"[A-Z][A-Z0-9_]+", n)]
        kl = zellen[1].lower()
        if kl.startswith("abgeleitet") or "systemort-abh" in kl:
            art = "abgeleitet"
        elif "schutzpfad" in kl:
            art = "schutz"
        elif "betriebs-pfad" in kl:
            art = "betrieb"
        elif "naht" in kl:
            art = "naht"
        elif "rechner-pfad" in kl:
            art = "rechner"
        else:
            continue
        for n in namen:
            erg[n] = art
    if not erg:
        raise AussenFehler("keine Variablen in der Klassenliste (§7.3) gefunden")
    return erg


# --- Kontext und Arten --------------------------------------------------------

@dataclass
class Kontext:
    modus: str
    soll: str
    alt: list
    hauptordner: str = ""
    repo: str = ""
    env: dict = field(default_factory=dict)
    klassen: dict = field(default_factory=dict)
    schtasks_ausgabe: object = None     # str | None (None = echt abfragen, nur echt)
    prometheus_datei: str = PROMETHEUS_KONFIG
    benutzer_dateien: list = field(default_factory=list)
    user_path: object = None            # str | None
    venv_ordner: list = field(default_factory=list)
    erzeugt: list = field(default_factory=list)   # [(name, pfad)]
    vorbereitet: list = field(default_factory=list)   # [(art, pfad)], art in VORBEREITET_ARTEN
    home: str = ""                      # Benutzer-Home fuer K2-Rechner-Ablagen (Test-Naht)


def _art(name: str, klassen: str, z: Zaehlung = None, *, status: str = "gemessen",
         geprueft: int = 0, hinweis: str = "") -> dict:
    z = z or Zaehlung()
    if status == "gemessen" and geprueft == 0:
        # Quelle: Audit Runde 4/5. Konsequenz: nichts Geprueftes ist nie "gemessen, 0 Treffer".
        status = "leer (keine Eintraege geprueft)"
    return {"art": name, "klassen": klassen, "status": status, "geprueft": geprueft,
            "treffer": z.treffer, "k1": z.k1, "k3": z.k3, "k2_fehlt": z.fehlt,
            "k4_nicht_gezaehlt": z.k4, "unter_soll": z.ok, "hinweis": hinweis}


def _nicht_messbar(name: str, klassen: str, grund: str) -> dict:
    return _art(name, klassen, status=grund)


def art_git_verweise(k: Kontext) -> list:
    """core.hooksPath und gitdir-Verweise der Repos im Haupt-/Arbeitsordner-Satz."""
    from scripts import ks_ort_git as og
    haupt = k.hauptordner
    if not haupt or not os.path.exists(os.path.join(haupt, ".git")):
        return [_nicht_messbar("git_hooks_path", "K1,K3", "nicht messbar (kein Hauptordner mit .git)"),
                _nicht_messbar("git_gitdir_verweise", "K1,K3", "nicht messbar (kein Hauptordner mit .git)")]
    hooks = og._konfig(haupt, "core.hooksPath")
    zh = Zaehlung()
    if hooks is not None:
        # Relativer hooksPath gilt gegen die Wurzel des Checkouts (git-Vertrag): erst aufloesen, dann K1/K3 einordnen.
        aufgeloest_hooks = hooks if ist_absolut(hooks) else os.path.normpath(os.path.join(haupt, hooks))
        zh = zaehle_wert(aufgeloest_hooks.replace("\\", "/"), k.soll, k.alt, abgeleitet=True)
    zg = Zaehlung()
    eintr = og.eintraege(haupt)
    verw = og.verweise(haupt)
    if eintr and not verw:
        raise AussenFehler("git_gitdir_verweise: %d Eintraege unter .git/worktrees, aber kein Verweis "
                           "lesbar (geprueft=0)" % len(eintr))
    for _beschr, _roh, aufgeloest in verw:
        # JEDER Verweis (absolut oder relativ, eigen oder fremd, gesund oder nicht) wird nach
        # seinem aufgeloesten Ziel eingeordnet: Alt-Ort = K3, ausserhalb des Soll-Orts = K1.
        zg.add(zaehle_wert(aufgeloest, k.soll, k.alt, abgeleitet=True))
    ohne = [e["name"] for e in eintr if e["gitdir_roh"] is None]
    hinweis = ("%d Eintrag/Eintraege ohne lesbaren gitdir, nicht messbar, Handgriff" % len(ohne)) if ohne else ""
    if not eintr:
        hinweis = "leer: keine Eintraege unter .git/worktrees"
    zhart = _art("git_gitdir_verweise", "K1,K3", zg, geprueft=len(verw), hinweis=hinweis)
    if ohne:
        zhart["status"] = "nicht messbar (%d Eintrag/Eintraege ohne lesbaren gitdir)" % len(ohne)
    return [_art("git_hooks_path", "K1,K3", zh, geprueft=0 if hooks is None else 1),
            zhart]


def _schtasks_echt():
    if sys.platform != "win32":
        return None
    try:
        p = subprocess.run(["schtasks", "/query", "/xml", "ONE"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=_ZEITLIMIT, **verborgen_kwargs())
    except (OSError, subprocess.TimeoutExpired):
        return None
    return p.stdout if p.returncode == 0 else None


def art_aufgaben(k: Kontext) -> dict:
    text = k.schtasks_ausgabe if k.schtasks_ausgabe is not None else _schtasks_echt()
    if text is None:
        return _nicht_messbar("aufgaben_registriert", "K1,K3", "nicht messbar (schtasks nicht lesbar)")
    z = zaehle_text(text, k.soll, k.alt)
    return _art("aufgaben_registriert", "K1,K3", z, geprueft=text.count("<Task "))


def art_ueberwachung(k: Kontext) -> dict:
    if not os.path.isfile(k.prometheus_datei):
        z = Zaehlung(fehlt=1)
        return _art("ueberwachung_konfig", "K1,K2,K3", z, status="Datei fehlt (K2: nur Existenz)")
    text = _lies_text(k.prometheus_datei)
    if text is None:
        return _nicht_messbar("ueberwachung_konfig", "K1,K3", "nicht messbar (Datei nicht lesbar)")
    return _art("ueberwachung_konfig", "K1,K2,K3", zaehle_text(text, k.soll, k.alt), geprueft=1)


def art_runner(k: Kontext) -> list:
    wert = k.env.get("KS_RUNNER_SPERRPFAD")
    z = Zaehlung()
    if wert:
        z = zaehle_wert(wert, k.soll, k.alt, abgeleitet=True)
    return [_art("runner_sperrpfad", "K1,K3", z, geprueft=1 if wert else 0,
                 status="gemessen" if wert else NICHT_GESETZT,
                 hinweis="Wert nur aus KS_RUNNER_SPERRPFAD, nie ausgegeben"),
            _nicht_messbar("runner_konfiguration", "K3", NICHT_MESSBAR_RUNNER)]


def art_benutzer_hooks(k: Kontext) -> dict:
    z, n = Zaehlung(), 0
    for pfad in k.benutzer_dateien:
        text = _lies_text(pfad)
        if text is not None:
            n += 1
            z.add(zaehle_text(text, k.soll, k.alt))
    return _art("benutzer_hooks", "K1,K3", z, geprueft=n,
                hinweis="nur Muster-Suche, Ausgabe nur Zahl")


def art_pyvenv(k: Kontext) -> dict:
    z, n = Zaehlung(), 0
    for ordner in k.venv_ordner:
        cfg = os.path.join(ordner, "pyvenv.cfg")
        text = _lies_text(cfg) if os.path.isfile(cfg) else None
        if text is None:
            continue
        n += 1
        for zeile in text.splitlines():
            schl, _, wert = zeile.partition("=")
            schl, wert = schl.strip().lower(), wert.strip()
            if schl == "home":
                # relativer `home` gilt gegen den Ordner der pyvenv.cfg (nicht gegen das Arbeitsverzeichnis des Zaehlers)
                if not os.path.isdir(wert if ist_absolut(wert) else os.path.join(ordner, wert)):
                    z.fehlt += 1          # K2: Basis-Interpreter, nur Existenz
            else:
                z.add(zaehle_text(wert, k.soll, k.alt))
    return _art("pyvenv_cfg", "K2,K3", z, geprueft=n)


def art_benutzer_path(k: Kontext) -> dict:
    text = k.user_path
    if text is None and sys.platform == "win32" and k.modus == "echt":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as h:
                text = winreg.QueryValueEx(h, "Path")[0]
        except OSError:
            text = None
    if text is None:
        return _nicht_messbar("benutzer_path", "K1,K2,K3", "nicht messbar (Benutzer-PATH nicht lesbar)")
    z = Zaehlung()
    eintraege = [e for e in text.split(";") if e.strip()]
    for e in eintraege:
        if ist_absolut(e):
            zw = zaehle_wert(e, k.soll, k.alt, abgeleitet=False)
            if not (zw.treffer or zw.k4 or zw.ok) and not os.path.exists(e.strip()):
                zw.fehlt += 1          # K2: erlaubter Rechner-Pfad, nur Existenz
            z.add(zw)
    return _art("benutzer_path", "K1,K2,K3", z, geprueft=len(eintraege))


def _rechner_wert(z: Zaehlung, wert: str, k: "Kontext") -> None:
    """K2-Wert (Naht/Betriebs-Pfad/Programm-Ort): Schutzpfad zuerst (K4, nie gezaehlt),
    dann alter Ort (K3), sonst nur Existenz (Zahl "fehlt")."""
    if K4_MUSTER.search(wert.replace("\\", "/")):
        z.k4 += 1
    elif any(liegt_unter(wert, a) for a in k.alt) and not liegt_unter(wert, k.soll):
        z.k3 += 1
    elif not os.path.exists(wert):
        z.fehlt += 1


def art_programm_orte(k: Kontext) -> dict:
    z, n = Zaehlung(), 0
    for name in _PROGRAMM_ORTE:
        wert = k.env.get(name)
        if not wert:
            continue
        n += 1
        _rechner_wert(z, wert, k)
    return _art("programm_orte", "K2,K3", z, geprueft=n, status="gemessen" if n else NICHT_GESETZT,
                hinweis="Werte nie ausgegeben")


def art_rechner_ablagen(k: Kontext) -> dict:
    """K2: die zwei festen Rechner-Ablagen aus dem Vertrag, nur Existenz (Zahl "fehlt").
    Fehlt die Basis (Umgebungsvariable/Home), zaehlt das als fehlt und steht im Hinweis."""
    z, unaufloesbar = Zaehlung(), 0
    for basis, rest in RECHNER_ABLAGEN:
        wurzel = k.home if basis == "~" else k.env.get(basis)
        if not wurzel:
            z.fehlt += 1
            unaufloesbar += 1
        elif not os.path.isdir(os.path.join(wurzel, *rest.split("/"))):
            z.fehlt += 1
    return _art("rechner_ablagen", "K2", z, geprueft=len(RECHNER_ABLAGEN),
                hinweis=("%d Basis nicht gesetzt (als fehlt gezaehlt)" % unaufloesbar) if unaufloesbar else "")


def art_orts_variablen(k: Kontext) -> dict:
    z, n = Zaehlung(), 0
    for name, kl in sorted(k.klassen.items()):
        if name in _EIGENE_ART_VARIABLEN or kl == "schutz":
            continue
        wert = k.env.get(name)
        if not wert:
            continue
        n += 1
        if kl == "abgeleitet":
            z.add(zaehle_wert(wert, k.soll, k.alt, abgeleitet=True))
        else:
            _rechner_wert(z, wert, k)
    return _art("orts_variablen", "K1,K2,K3", z, geprueft=n, status="gemessen" if n else NICHT_GESETZT,
                hinweis="Klassen aus Wurzel-Vertrag 7.3; Werte nie ausgegeben")


def _dateien_unter(pfad: str):
    if os.path.isfile(pfad):
        yield pfad
        return
    if geschuetzter_ordner(pfad):
        return
    for wurzel, ordner, dateien in os.walk(pfad):
        ordner[:] = [d for d in ordner if d != ".git" and not geschuetzter_ordner(
            os.path.basename(wurzel) + "/" + d)]
        for d in dateien:
            yield os.path.join(wurzel, d)


def art_erzeugt(k: Kontext) -> list:
    erg = []
    for name, pfad in k.erzeugt:
        z, n, gesperrt = Zaehlung(), 0, 0
        for datei in _dateien_unter(pfad):
            text = _lies_text(datei)
            if text is None:
                gesperrt += 1
                continue
            n += 1
            z.add(zaehle_text(text, k.soll, k.alt))
        erg.append(_art("erzeugt:" + name, "K1,K3", z, geprueft=n,
                        hinweis="%d Datei(en) nicht gelesen (ausserhalb der Erlaubnisliste, Zugangsdaten oder Schutzpfad), nicht messbar, Handgriff" % gesperrt
                        if gesperrt else ""))
    return erg


def art_vorbereitet(k: Kontext) -> list:
    """Vorbereitete Texte (Benutzer-Hooks, PATH, Runner-Sperrpfad): feste Satz-Pruefung (Art und
    Ort der ersten Zeile) plus Orts-Zaehlung des Texts. Die Texte sind Handgriff-Vorlagen, die
    Probe fuehrt sie nie aus."""
    erg = []
    for art, pfad in k.vorbereitet:
        if art not in VORBEREITET_ARTEN:
            raise AussenFehler("unbekannte vorbereitete Art %r (erlaubt: %s)" % (art, ", ".join(VORBEREITET_ARTEN)))
        text = _lies_text(pfad)
        if text is None:
            erg.append(_nicht_messbar("vorbereitet:" + art, "K1,K3", "nicht messbar (Datei fehlt oder nicht lesbar)"))
            continue
        z = zaehle_text(text, k.soll, k.alt)
        m = _VORBEREITET_RE.search(text)
        if not m or m.group(1) != art or kanon(m.group(2).strip()) != kanon(k.soll):
            z.k1 += 1          # fester Satz fehlt oder nennt eine andere Art/einen anderen Ort
        erg.append(_art("vorbereitet:" + art, "K1,K3", z, geprueft=1,
                        hinweis="fester Satz (Art und Ort) geprueft, Handgriff-Vorlage, nie ausgefuehrt"))
    return erg


def art_repo_muster(k: Kontext) -> dict:
    """Art (2): im Repo nur die zwei Muster, die die Messlatte als C23/C24 fuehrt;
    Zeilen mit dem Schluessel-Ort (K4) zaehlen nicht."""
    if not k.repo or not os.path.exists(os.path.join(k.repo, ".git")):
        return _nicht_messbar("repo_muster", "K3", "nicht messbar (kein Git-Repo)")
    argv = ["grep", "-nIiF"] + [x for m in REPO_MUSTER for x in ("-e", m)] + \
           ["--"] + list(REPO_PATHSPEC) + list(REPO_AUSSCHLUESSE) + list(ZUGANGS_AUSSCHLUESSE) + list(KONTO_AUSSCHLUESSE)
    # EINE Hilfsfunktion `git_lauf`: gemeinsame Filterliste, auch GIT_WORK_TREE, GIT_INDEX_FILE u. a.
    p = git_lauf(argv, k.repo, extra_env={"GIT_TERMINAL_PROMPT": "0"}, timeout=_ZEITLIMIT)
    if p.returncode not in (0, 1):
        raise AussenFehler("git grep fehlgeschlagen (Exit %s): %s" % (p.returncode, p.stderr.strip()))
    z = Zaehlung()
    for zeile in p.stdout.splitlines():
        zeile = zeile.replace("\\", "/")
        z.k4 += len(K4_MUSTER.findall(zeile))
        rest = K4_MUSTER.sub("", zeile)        # Schutzpfad je Fundstelle, nicht je Zeile
        if any(m.lower() in rest.lower() for m in REPO_MUSTER):
            z.k3 += 1
    gelesen, ungelesen = _repo_dateien(k.repo)
    return _art("repo_muster", "K3,K4", z, geprueft=gelesen,
                hinweis=("%d versionierte Datei(en) ausserhalb der Erlaubnisliste nicht gelesen, "
                         "nicht messbar, Handgriff" % ungelesen) if ungelesen else "")


def _repo_dateien(repo: str) -> tuple:
    """(gelesen, ungelesen): Zahl der versionierten Dateien (ohne die Messlatten-Ausschluesse),
    die die Muster-Suche oeffnet bzw. nicht oeffnet: nur Namen aus `git ls-files`, nie Inhalte."""
    p = git_lauf(["ls-files", "-z"], repo, extra_env={"GIT_TERMINAL_PROMPT": "0"}, timeout=_ZEITLIMIT)
    if p.returncode != 0:
        raise AussenFehler("git ls-files fehlgeschlagen (Exit %s)" % p.returncode)
    aus = tuple(x[len(":(exclude)"):].rstrip("/") + "/" for x in REPO_AUSSCHLUESSE)
    n = g = 0
    for rel in p.stdout.split("\0"):
        if not rel or rel.startswith(aus):
            continue
        if darf_lesen(rel, REPO_DOKU_ENDUNGEN):
            g += 1
        else:
            n += 1
    return g, n


def messen(k: Kontext) -> dict:
    arten = []
    if k.modus == "echt":
        arten += art_git_verweise(k)
        arten += [art_aufgaben(k), art_ueberwachung(k)]
        arten += art_runner(k)
        arten += [art_benutzer_hooks(k), art_benutzer_path(k), art_programm_orte(k),
                  art_rechner_ablagen(k), art_orts_variablen(k)]
        arten.append(art_pyvenv(k))
        arten.append(_nicht_messbar("orca_liste", "K3", NICHT_MESSBAR_ORCA))
    else:
        arten += art_git_verweise(k)
        arten += art_erzeugt(k)
        arten += art_vorbereitet(k)
        arten.append(art_pyvenv(k))
        arten.append(_nicht_messbar("orca_liste", "K3", NICHT_MESSBAR_ORCA))
        arten.append(_nicht_messbar("runner_konfiguration", "K3", NICHT_MESSBAR_RUNNER))
    if k.modus == "echt":
        # Plan 8.1: `probe` prueft nur, was die Probe im Wegwerf-Ort erzeugt oder aendert; die
        # Repo-Muster (Hauptordner-Schutz u. a.) bleiben im Repo und gehoeren zu `echt`/Messlatte.
        arten.append(art_repo_muster(k))
    treffer = sum(a["treffer"] for a in arten)
    return {"modus": k.modus, "soll_ort": k.soll, "alt_orte": k.alt, "arten": arten,
            "treffer_gesamt": treffer,
            "nicht_messbar": [a["art"] for a in arten if a["status"].startswith("nicht messbar")]}


def text_ausgabe(erg: dict) -> str:
    z = ["Aussen-Zaehler Modus=%s Soll-Ort=%s" % (erg["modus"], erg["soll_ort"])]
    for a in erg["arten"]:
        z.append("%-24s %-9s treffer=%d (K1=%d K3=%d) K2-fehlt=%d K4-nicht-gezaehlt=%d geprueft=%d  %s%s" % (
            a["art"], a["klassen"], a["treffer"], a["k1"], a["k3"], a["k2_fehlt"],
            a["k4_nicht_gezaehlt"], a["geprueft"], a["status"] if a["status"] != "gemessen" else "",
            ("  [%s]" % a["hinweis"]) if a["hinweis"] else ""))
    z.append("TREFFER GESAMT: %d -> %s" % (erg["treffer_gesamt"], "ROT" if erg["treffer_gesamt"] else "GRUEN"))
    return "\n".join(z)


def _fremd_venv(hauptordner) -> str:
    """Fremd-Umgebung (Bauplan 8.6) in der Fremd-Ablage der echten Lage (bleibt am alten Namen, auch bei
    umbenannter Grundkopie); mit `--hauptordner` neben diesem, bei `<Ort>/kalter-stern/_haupt` unter `<Ort>`."""
    if not hauptordner:
        fremd = wurzeln.systemorte(env={}).fremd_ordner
    else:
        haupt = os.path.abspath(hauptordner)
        ort = os.path.dirname(haupt)
        ueber = os.path.dirname(ort)
        # Dieselbe Regel wie in `wurzeln.systemorte()` ohne Einstellung.
        if ((os.path.basename(ort).casefold(), os.path.basename(haupt).casefold())
                == (wurzeln.PAPIER_ORDNERNAME, wurzeln.KLON_PAAR[1])
                and not ueber.casefold().endswith(wurzeln.FREMD_ENDUNG)):
            ort = ueber
        fremd = os.path.join(ort, wurzeln.HAUPTORDNER_NAME + wurzeln.FREMD_ENDUNG)
    return os.path.join(os.path.abspath(fremd), "RTS-BR", "_jev_venv")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--modus", choices=("echt", "probe"), required=True)
    ap.add_argument("--ort", default=None, help="Soll-Ort; Vorgabe: KS_SYSTEM_ORT, sonst Lage des Hauptordners")
    ap.add_argument("--alt-ort", action="append", default=None,
                    help="alter Ort (mehrfach); Vorgabe: Lage des Systems ohne Einstellung")
    ap.add_argument("--hauptordner", default=None, help="Vorgabe: Soll-Ort/Bau_System")
    ap.add_argument("--repo", default=None, help="Repo fuer die Muster-Suche; Vorgabe: Hauptordner")
    ap.add_argument("--erzeugt", action="append", default=[], help="name=pfad (Datei/Ordner), mehrfach (probe)")
    ap.add_argument("--vorbereitet", action="append", default=[],
                    help="art=pfad (%s), mehrfach (probe): Ausgabe von ks_ort_abgleich.py erzeugen" % ", ".join(VORBEREITET_ARTEN))
    ap.add_argument("--venv", action="append", default=[], help="Umgebungs-Ordner (mehrfach)")
    ap.add_argument("--vertrag", default=None, help="Wurzel-Vertrag (Klassenliste)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        soll = a.ort or wurzeln.systemorte().system_ort
        alt = a.alt_ort or _alt_vorgabe()
        # Quelle: A10-Rezept (nur --ort/--alt-ort). `echt` misst das Echt-System, dessen
        # Hauptordner wurzeln kennt (ohne Einstellung); `probe` misst Soll-Ort/Bau_System.
        # Konsequenz: ohne --hauptordner liefert `echt` die Git-Zahlen der echten Lage.
        haupt = a.hauptordner or (wurzeln.hauptordner_ort(env={}) if a.modus == "echt"
                                  else os.path.join(soll, wurzeln.HAUPTORDNER_NAME))
        vertrag = a.vertrag or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), *VERTRAG_REL)
        home = os.path.expanduser("~")
        k = Kontext(modus=a.modus, soll=soll, alt=alt, hauptordner=haupt,
                    repo=a.repo or haupt, env=dict(os.environ), home=home,
                    klassen=lese_klassenliste(vertrag) if a.modus == "echt" else {},
                    prometheus_datei=PROMETHEUS_KONFIG,    # zur Laufzeit gelesen: Tests speisen ihn ein
                    benutzer_dateien=[os.path.join(home, ".claude", "settings.json"),
                                      os.path.join(home, ".codex", "hooks.json")])
        codex_system = system_datei()   # dort stehen seit T6109 E5 die KS-Haken von Codex
        if codex_system is not None:
            k.benutzer_dateien.append(str(codex_system))
        if a.modus == "echt":
            lokal = os.environ.get("LOCALAPPDATA")
            k.venv_ordner = list(_VENV_FEST) + [_fremd_venv(a.hauptordner)] + a.venv
            if lokal:
                k.venv_ordner.append(os.path.join(lokal, "ks-worker-venv"))
        else:
            k.venv_ordner = [os.path.dirname(c) for c in
                             (os.path.join(w, f) for w, d, fs in _walk_ohne_git(soll) for f in fs)
                             if os.path.basename(c) == "pyvenv.cfg"] + a.venv
            for e in a.erzeugt:
                name, _, pfad = e.partition("=")
                k.erzeugt.append((name, pfad) if pfad else (os.path.basename(e), e))
            for e in a.vorbereitet:
                art, _, pfad = e.partition("=")
                if not pfad:
                    raise AussenFehler("--vorbereitet erwartet art=pfad, bekam %r" % e)
                k.vorbereitet.append((art, pfad))
        erg = messen(k)
    except (AussenFehler, subprocess.SubprocessError, wurzeln.WurzelFehler, OrtGitFehler) as exc:
        print("FEHLER: %s" % exc, file=sys.stderr)
        return 2
    print(json.dumps(erg, ensure_ascii=True, indent=1) if a.json else text_ausgabe(erg))
    return 1 if erg["treffer_gesamt"] else 0


def _alt_vorgabe() -> list:
    """Vorgabe `--alt-ort`: Pfad UND Laufwerks-Literal des Systems ohne Einstellung
    (Bauplan 8.1). Konsequenz: Alt-Bindungen unter dem alten Laufwerk ausserhalb des
    Orts zaehlen als K3, nicht als "fremd"."""
    ort = wurzeln.systemorte(env={}).system_ort
    laufwerk = os.path.splitdrive(ort)[0]
    return [ort] + ([laufwerk + "/"] if laufwerk else [])


def _walk_ohne_git(ort: str):
    for wurzel, ordner, dateien in os.walk(ort):
        ordner[:] = [d for d in ordner if d != ".git" and not geschuetzter_ordner(
            os.path.basename(wurzel) + "/" + d)]
        yield wurzel, ordner, dateien


if __name__ == "__main__":
    sys.exit(main())
