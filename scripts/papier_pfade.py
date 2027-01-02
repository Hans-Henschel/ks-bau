# -*- coding: utf-8 -*-
"""Kalter Stern — papier_pfade (SYS-DOCFORM-01 W1).

DIE gemeinsame Pfad-Klassifikation (E3, Ticket #1397). Einziger Ort, an dem
steht, was eine aktive Vorhaben-Doc IST, welchen Typ sie hat und wo ihr Rück-Link
hinzeigt. Alle Prüf-Werkzeuge fragen HIER — keine eigenen Regexe mehr.

WARUM ES DIESES MODUL GIBT (SYS-DOCFORM-01, drei gemessene Selbstbrüche):
Dreimal hat eine Doc-Namens-/Formänderung ein Werkzeug still erblinden lassen,
weil die Regel „was ist eine Vorhaben-Doc" an mehreren Orten hand-verdrahtet war:
  1. `parse_tickets` (früheres Orient-Skript) ankerte an `## 4` → Überschrift umformuliert →
     das Aufgreifen (früheres Anmelde-Skript) blockte fail-closed JEDEN Aufgriff.
  2. `papier_check.check_d` hing an `_bauplan.md` → die 6 `BAUPLAN_*`-Docs waren
     struktur-ungeprüft, darunter der eigene Plan dieser Initiative.
  3. `_is_active_papier_doc_path` war eine handgepflegte Zweitdefinition von
     `aktive_docs()` — zwei Orte, eine Regel, garantierter Drift.
Die Lehre ist nicht „besser aufpassen" (vier Prüf-Subs haben Fall 1 übersehen),
sondern: EINE Definition, und ein maschineller Riegel dagegen, dass eine zweite
entsteht (siehe KONSUMENTEN + VERBOTENE_MUSTER + riegel_pruefen).

VERTRAG (Bau-Auflage W1/A1 — bindend):
  * Reine Pfad-Logik auf repo-relativen POSIX-Strings. KEIN Datei-IO, kein Netz,
    kein `subprocess`, keine `sys.path`-Manipulation, keine Modul-Ebenen-
    Nebenwirkungen. Importe: NUR `os.path` + `re`.
  * Grund: `welle_claim_preflight.py` ist ein HARTES, fail-closed Claim-Tor und
    wurde vom früheren Anmelde-Skript aus dem MAIN-Baum geladen, während der Plan aus dem
    Worktree kommt (Zwei-Wurzel-Falle). Ein Tor darf nicht den Modul-Zustand
    eines Melders erben. Eine IO-freie Funktion ist aus beiden Wurzeln billig
    importierbar und ohne Dateisystem testbar.
  * Ausnahme: `riegel_pruefen()` liest Dateien — sie ist NUR CLI/Selftest,
    niemals Import-Pfad. Die Vertrag-Funktionen darüber bleiben IO-frei.

ÜBERGANGSKLAUSEL (gültig bis W6): flache UND verschachtelte Ablage sind beide
gültig, und BEIDE Bauplan-/Konzept-Namensformen sind gültig. Der Bestand
erzwingt das: heute liegen 6 × `BAUPLAN_*.md` und 9 × `*_bauplan.md` flach
nebeneinander. Ohne die Klausel widerspräche der Bestand ab Minute eins.

Aufruf (identisch aus jedem Ordner):
    python3 scripts/papier_pfade.py --selftest
    python3 scripts/papier_pfade.py --konsumenten
"""

import os.path
import re

# ---------------------------------------------------------------------------
# Vertrag
# ---------------------------------------------------------------------------

# Konsumenten assertieren dagegen. Erhöhen, sobald sich die BEDEUTUNG einer
# öffentlichen Funktion ändert (nicht bei reinen Erweiterungen).
# "2" (E5e-1b, Ticket #1399): die Typ-Ordner der Altform (`konzepte/`, `bauplaene/`, `memos/`) und
# `_archive` gelten nicht mehr als Papier-Ort; `TYP_ORDNER` und `erwarteter_ordner` entfallen,
# `geschwister_ordner` verliert den Typ-Parameter.
VERTRAG_VERSION = "2"

_ARCHIV = "_archive"
# Erklaerte Quelle der inneren Papier-Ordnung (Entscheid K5): das Literal steht bewusst offen und ist
# eine ausgewiesene Restzeile der Messlatte; der Ort (Papier-Wurzel) kommt aus `wurzeln.papier_root`.
VORHABEN_ROOT = "docs/vorhaben"   # relativ; die Basis (Papier-Wurzel) kommt vom Aufrufer

# Einziger verbliebener Typ-Ordner direkt unter `<VORHABEN_ROOT>/` (Rest-Ordner, den E5d erst umzieht):
# `referenz/` -> Typ "referenz". Die Typ-Ordner `konzepte/`, `bauplaene/`, `memos/` der Altform sind
# seit PR #2865 versioniert leer und keine Papier-Orte mehr (E5e-1b).
_ORDNER_TYP = {"referenz": "referenz"}

# Der Übersichts-Anker von `<VORHABEN_ROOT>/`. Liegt per Definition FLACH.
PLAN_DOC = "RENOVATION_PLAN.md"

# Namensformen. Neue Präfix-Form (BAUPLAN_X.md) UND die Alt-Suffix-Form
# (X_bauplan.md) sind bis W6 gültig — beide liegen heute im Bestand.
# Bewusst case-sensitiv: `ECC_REFERENZ.md` ist KEINE kanonische Referenz-
# Namensform und bleibt unklassifiziert (typ None), statt still eingemeindet zu
# werden. Alt-Suffix-Formen nur dort, wo sie im Bestand belegt sind
# (`_bauplan.md`, `_konzept.md`) — keine erfundene Vertragsfläche.
_NAMENSFORMEN = (
    ("bauplan", re.compile(r"^BAUPLAN_.+\.md$")),
    ("bauplan", re.compile(r"^.+_bauplan\.md$")),
    ("konzept", re.compile(r"^KONZEPT_.+\.md$")),
    ("konzept", re.compile(r"^.+_konzept\.md$")),
    ("memo", re.compile(r"^MEMO_.+\.md$")),
    ("referenz", re.compile(r"^REFERENZ_.+\.md$")),
)

# KANONISCHE Ziel-Namensform je Typ (SYS-DOCFORM-01 W1b — „zulässige Namens-
# grammatik je Typ, maschinell getestet"). NUR die Präfix-Form; die Alt-Suffix-
# Formen (`_bauplan`/`_konzept`) sind Übergangs-Bestand, den W2–W5 auf diese
# Grammatik umbenennt. `kanon_name_ok` prüft, dass ein GEPLANTER neuer Name dem
# Zielschema genügt — die W1b-Manifest-Zeilen werden im Selftest dagegen geprüft,
# damit kein Move-Ziel eine Namensform bekommt, die der Klassifikator nachher
# nicht wieder als seinen Typ erkennt.
KANON_NAMENSFORM = {
    "konzept": re.compile(r"^KONZEPT_[A-Za-z0-9][A-Za-z0-9_.-]*\.md$"),
    "bauplan": re.compile(r"^BAUPLAN_[A-Za-z0-9][A-Za-z0-9_.-]*\.md$"),
    "memo": re.compile(r"^MEMO_[A-Za-z0-9][A-Za-z0-9_.-]*\.md$"),
    "referenz": re.compile(r"^REFERENZ_[A-Za-z0-9][A-Za-z0-9_.-]*\.md$"),
}


def _norm(rel):
    """rel → repo-relativer POSIX-String ohne führendes `./`. Nie None."""
    s = str(rel).replace("\\", "/").strip()
    while s.startswith("./"):
        s = s[2:]
    return s


def _zerlegen(rel):
    """(Ordner, Name) für neue Vorhaben-Tiefe, flache Anker-Docs und den Rest-Ordner `referenz/`.

    Kein freier Abstieg. Archiv/Belege/Laufzeit bleiben außerhalb des Vertrages.
    Ein `plan/…`-Pfad und ein Pfad unter `konzepte/`, `bauplaene/`, `memos/`, `_archive` gelten nicht
    als aktiv (die Ordner sind abgeschafft; `unbekannte_vorhaben_tiefe` meldet sie laut).
    """
    s = _norm(rel)
    prefix = VORHABEN_ROOT + "/"
    if not s.startswith(prefix):
        return None
    rest = s[len(prefix):]
    if not rest:
        return None
    teile = rest.split("/")
    if len(teile) == 1:
        ordner, name = "", teile[0]
    elif len(teile) == 2:
        ordner, name = teile
        if ordner not in _ORDNER_TYP:  # Altform-Ordner, _archive, bench_data, Unbekanntes
            return None
    elif vorhaben_ordner(s) is not None:
        ordner, name = "/".join(teile[:-1]), teile[-1]
    else:
        return None  # tiefer als ein Typ-Ordner → nicht aktiv
    if not name.endswith(".md"):
        return None
    if name.startswith("_"):
        return None
    return ordner, name


def ist_aktive_papier_doc(rel):
    """True, wenn `rel` eine aktive Vorhaben-Doc benennt (flach, in `referenz/` oder in der neuen
    Tiefe). Definition siehe `_zerlegen`."""
    return _zerlegen(rel) is not None


def doc_typ(rel):
    """"konzept" | "bauplan" | "memo" | "referenz" | None.

    Liegt die Doc in `referenz/`, GEWINNT der Ordner. Sonst entscheidet die Namensform
    (flach und in der neuen Tiefe).
    """
    zerlegt = _zerlegen(rel)
    if zerlegt is None:
        return None
    ordner, name = zerlegt
    if ordner in _ORDNER_TYP:
        return _ORDNER_TYP[ordner]
    for typ, regex in _NAMENSFORMEN:
        if regex.match(name):
            return typ
    return None


def ist_papier_bauplan(rel):
    """True für Vorhaben-Baupläne — beide Namensformen, flach und in der neuen Tiefe."""
    return doc_typ(rel) == "bauplan"


def kanon_name_ok(typ, name_or_rel):
    """True, wenn `name_or_rel` (Basename ODER voller Vorhaben-Pfad) der KANONISCHEN
    Ziel-Namensform des Typs genügt (Präfix-Form). Für W1b-Manifest-Abnahme:
    jedes geplante Move-Ziel muss hier True liefern, sonst würde der Klassifikator
    die umbenannte Doc nachher nicht wieder als ihren Typ lesen.

    TYP-TREU (Codex-W1b-4): wird ein VOLLER aktiver Vorhaben-Pfad übergeben, muss sein
    per `doc_typ` bestimmter Typ zum geforderten `typ` passen — sonst gäbe die
    reine Basename-Prüfung ein irreführendes True (z.B. `memos/KONZEPT_X.md` mit
    typ="konzept": Basename passt, aber `doc_typ` liest wegen Ordner-Präzedenz
    "memo"). Unbekannter Typ → False (kein stilles Grün).

    ASCII-GRAMMATIK (Codex-W1b-5, bewusst): der Namensrumpf ist auf
    `[A-Za-z0-9_.-]` beschränkt. Das ist strenger als „`KONZEPT_*.md`", spiegelt
    aber die gelebte Dateinamens-Konvention von `<VORHABEN_ROOT>/` (keine Umlaute/Leer-
    zeichen: `Haertung`, `Ausfuehrungsbefunde`) — eine Ziel-Grammatik, kein
    Ist-Filter. Als bindende Regel steht sie in `REFERENZ_Doc-Typen-und-Ordner`."""
    regex = KANON_NAMENSFORM.get(typ)
    if regex is None:
        return False
    s = _norm(name_or_rel)
    if "/" in s and _zerlegen(s) is not None and doc_typ(s) != typ:
        return False
    name = s.rsplit("/", 1)[-1]
    return bool(regex.match(name))


def rueck_link_ziel(rel):
    """Der Pfad, den die `> ⬆`-Zeile von `rel` auf den RENOVATION_PLAN tragen
    muss: flach `RENOVATION_PLAN.md`, tiefer je Ebene ein `../`.
    Für Nicht-Vorhaben-Pfade das flache Ziel (Aufrufer prüfen vorher `ist_aktive_papier_doc`)."""
    zerlegt = _zerlegen(rel)
    if zerlegt is None or not zerlegt[0]:
        return PLAN_DOC
    return "../" * len(zerlegt[0].split("/")) + PLAN_DOC


# E3 Zielbild (BAUPLAN_SYS-SCHLANK-01): genau zwei Ordner unter vorhaben,
# Ticket-Präfix \d+-; keine Begrenzung der Ticketnummer oder Bereichsliste.
_VORHABEN_TICKET = re.compile(r"^\d+-.+$")
# Bestehende Nicht-Papier-Bestände, E5d entscheidet deren Ort. Kein lebendes Papier.
_KEIN_PLANPAPIER = frozenset({"_archive", "_runtime", "temp_reports", "belege",
                             "bench_data", "repo_runtime_data", "_hook_backup"})


def vorhaben_ordner(rel):
    """Gültiger neuer Vorhaben-Ordner als repo-relativer String, sonst None."""
    s = _norm(rel)
    teile = s.split("/")
    if (len(teile) != 5 or teile[:2] != ["docs", "vorhaben"]
            or any(t.startswith("_") or t in _KEIN_PLANPAPIER or t in ("", ".", "..")
                   for t in teile[2:])
            or not _VORHABEN_TICKET.fullmatch(teile[3])):
        return None
    if not teile[-1].endswith(".md"):
        return None
    return "/".join(teile[:-1])


# Ausnahmen der Tiefen-Erkennung, EINE Stelle.
# Wert: zwei flache Anker-Dateien (`<VORHABEN_ROOT>/<name>`) und fünf Rest-Ordner-Namen.
# Quelle: BAUPLAN_SYS-SCHLANK-01_Papier-Ordnung.md „Werte und Grenzen“ (Tiefe, Ausnahme-Liste:
#   RENOVATION_PLAN.md + RENOVATION_ARCHIV.md) und der Aufbau-Teil (Rest-Ordner, die E5d erst umzieht).
# Folge: jede andere Datei unter <VORHABEN_ROOT>, die weder in gültiger neuer Tiefe noch flach/`referenz/` liegt,
#   meldet `unbekannte_vorhaben_tiefe` laut (papier_check --gate, Exit != 0) — auch jede Datei (gleich welcher
#   Endung, `.gitkeep` eingeschlossen) unter den abgeschafften Ordnern `konzepte/`, `bauplaene/`, `memos/`,
#   `_archive` (E5e-1b; `_archive` steht seither nicht mehr in TIEFE_REST_ORDNER). Ein Rest-Ordner-Name
#   schweigt NUR als erstes Segment unter <VORHABEN_ROOT>/ (`<VORHABEN_ROOT>/<rest>/…`), bis E5d ihn umzieht;
#   tiefer im Pfad (z. B. `<bereich>/<nr>-x/referenz/…`) meldet er.
TIEFE_AUSNAHME_DATEIEN = frozenset({"RENOVATION_PLAN.md", "RENOVATION_ARCHIV.md"})
TIEFE_REST_ORDNER = frozenset({"_hook_backup", "bench_data", "repo_runtime_data", "referenz"})
# Einziger erlaubter Anlagen-Unterordner direkt im Ticket-Ordner (Mockups, `brief_preflight.mockup_check`;
# Quelle: Hausordnung 3.9). Dateien dort sind Anlagen, keine aktiven Plan-Papiere; jeder andere Unterordner meldet.
TIEFE_ANLAGEN_ORDNER = "mockups"


def unbekannte_vorhaben_tiefe(rel):
    """True für JEDE Datei unter <VORHABEN_ROOT>, die weder in gültiger neuer Tiefe noch flach oder in `referenz/`
    (`_zerlegen`) noch auf der Ausnahme-Liste noch unter einem Rest-Ordner liegt —
    gleich welcher Name oder Endung (Werte, Quelle, Folge: TIEFE_*)."""
    s = _norm(rel)
    if not s.startswith(VORHABEN_ROOT + "/"):
        return False
    teile = s.split("/")[2:]
    if not teile or teile[0] in TIEFE_REST_ORDNER:
        return False
    if len(teile) == 1 and teile[0] in TIEFE_AUSNAHME_DATEIEN:
        return False
    if _zerlegen(s) is not None:
        return False
    # Neue Tiefe: jede Datei direkt in einem gültigen Ticket-Ordner (Papier ist per _zerlegen schon erkannt).
    if len(teile) == 3 and vorhaben_ordner("/".join([VORHABEN_ROOT, *teile[:-1], "x.md"])) is not None:
        return False
    if (len(teile) == 4 and teile[2] == TIEFE_ANLAGEN_ORDNER
            and vorhaben_ordner("/".join([VORHABEN_ROOT, *teile[:2], "x.md"])) is not None):
        return False
    return True


# Wert: ks-bau -> bau-system; Quelle: BAUPLAN W-KSBAU-4, Etappe 4.3.
# Konsequenz: KS-Bau-Planpapier bleibt im Bereich bau-system unter VORHABEN_ROOT;
# andere Projekt-Marken behalten ihren Produktnamen als Bereich.
PROJEKT_BEREICH = {"ks-bau": "bau-system"}


def plan_pfad(nr, name, datei, marken=()) -> str:
    """Reine Bereichs-/Pfadwahl, erzeugt weder Datei noch Ordner.

    projekt:<name> wählt <name>, außer ks-bau -> bau-system (PROJEKT_BEREICH).
    Ohne Projekt-Marke bleibt der Bereich bau-system.
    """
    projekte = [m[len("projekt:"):] for m in marken if m.startswith("projekt:")]
    if len(projekte) > 1:
        raise ValueError("Mehrdeutige projekt:-Marken: " + ", ".join(projekte))
    bereich = PROJEKT_BEREICH.get(projekte[0], projekte[0]) if projekte else "bau-system"
    for label, wert in (("Bereich", bereich), ("Name", name), ("Datei", datei)):
        if not wert or wert in (".", "..") or any(c in wert for c in "/\\\x00\r\n") or wert.startswith("_"):
            raise ValueError(f"Ungültiger {label}: {wert!r}")
    if not re.fullmatch(r"\d+", str(nr)) or int(nr) <= 0:
        raise ValueError("Ticketnummer muss positiv sein")
    rel = f"{VORHABEN_ROOT}/{bereich}/{nr}-{name}/{datei}"
    if vorhaben_ordner(rel) is None or doc_typ(rel) not in ("bauplan", "konzept", "memo"):
        raise ValueError(f"Kein Planpapier-Pfad: {rel}")
    return rel


# Glob der neuen Tiefe relativ zu VORHABEN_ROOT: `<bereich>/<nr>-<name>`. EINE Stelle (Wert: dieses Muster;
# Quelle: Bauplan SYS-SCHLANK-01 Aufbau-Teil; Folge: Discovery und `vorhaben_neu_globs()` driften nicht).
VORHABEN_NEU_WURZEL = "*/[0-9]*-*"


def vorhaben_neu_globs():
    """Discovery-Globs NUR der neuen Tiefe (`<bereich>/<nr>-<name>/*.md`)."""
    return (f"{VORHABEN_ROOT}/{VORHABEN_NEU_WURZEL}/*.md",)


def papier_globs(root=None):
    """Discovery-Kandidaten (flach, `referenz/`, neue Tiefe); jeder Konsument filtert mit dem Klassifikator."""
    roots = (VORHABEN_ROOT,) if root is None else (root,)
    return tuple(f"{r}/{w}/*.md" if w != "." else f"{r}/*.md"
                 for r in roots for w in discovery_wurzeln(r))


def bauplan_globs():
    """Eine gemeinsame Kandidatenmenge für session_label/Hygiene/Docwacht."""
    return papier_globs()


def geschwister_ordner(rel):
    """Suchordner eines Geschwisters: der Ticket-Ordner der neuen Tiefe, sonst None
    (flache Anker-Docs und `referenz/` haben keine Geschwister-Papiere)."""
    return vorhaben_ordner(_norm(rel))


def discovery_wurzeln(root=VORHABEN_ROOT):
    """Die Ordner, in denen aktive Vorhaben-Docs liegen dürfen — relativ zu
    VORHABEN_ROOT, "." = flach.

    BEWUSST eine Allowlist statt `os.walk`: ein Walk würde `_archive`,
    `_hook_backup/` und `bench_data/` einsammeln und wäre tiefen-unbegrenzt —
    ein neuer Ordner käme still in den Prüf-Scope. Was hier nicht steht, wird
    nicht geprüft, und das ist eine Entscheidung, kein Zufall.
    """
    return (".", "referenz") + ((VORHABEN_NEU_WURZEL,) if root == VORHABEN_ROOT else ())


# ---------------------------------------------------------------------------
# Konsumenten-Register + Riegel (A6 — der strukturelle Teil)
# ---------------------------------------------------------------------------

# Die Konsumenten-Landkarte als CODE, nicht als Prosa. Wer eine Doc-Form ändert,
# hat damit eine MECHANISCHE Antwort auf „wer liest das?" statt einer
# Grep-Sorgfaltspflicht — die drei Selbstbrüche oben entstanden alle daran, dass
# diese Frage niemand gestellt hat.
#   art "hart"   = fail-closed Tor. Bricht es, blockt es Arbeit.
#   art "melder" = advisory. Bricht es, meldet es still nichts mehr (gefährlicher).
KONSUMENTEN = (
    {"modul": "scripts/papier_check.py", "symbol": "aktive_docs / check_d / _is_active_papier_doc_path",
     "art": "melder", "wurzel": "worktree"},
    # welle_claim_preflight.py (hart, Lader `_code_root` des früheren Anmelde-Skripts) entfiel mit W-ABBAU-4D (#1004).
    {"modul": "scripts/gate_vorflug_backtest.py", "symbol": "_collect_docs",
     "art": "melder", "wurzel": "worktree"},
)

# Flach-verdrahtete Muster, die KEIN Konsument tragen darf — jedes einzelne ist
# eine Regel-Zweitdefinition und damit ein Drift-Ort. Literale Teilstrings, kein
# Regex: der Riegel soll offensichtlich sein, nicht clever.
#
# EHRLICHE GRENZE (nicht überschätzen): das ist eine Regressions-Wache gegen die
# VIER BEKANNTEN Muster, KEINE Struktur-Garantie. `glob.glob(os.path.join(DOCS,
# '*.md'))`, `startswith('BAUPLAN_')` oder `Path(DOCS).iterdir()` rutschen
# durch. Der dauerhafte Wert liegt im KONSUMENTEN-Register darüber; der Riegel
# fängt nur die Wiederholung genau der Fehler, die uns dreimal getroffen haben.
# Eine überschätzte Wache ist gefährlicher als keine.
VERBOTENE_MUSTER = (
    VORHABEN_ROOT + "/[^/]*_bauplan",
    "os.listdir(DOCS)",
    f'"{VORHABEN_ROOT}/*.md"',
    'endswith("_bauplan.md")',
)


def _repo_root():
    """Repo-Root über `__file__` (dieses Modul liegt in scripts/). Reine
    String-Rechnung, kein IO — Import bleibt nebenwirkungsfrei."""
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def konsumenten_report():
    """Die Landkarte als Text (CLI `--konsumenten`)."""
    zeilen = [f"papier_pfade — Vertrag v{VERTRAG_VERSION} · Konsumenten-Register",
              "=" * 70,
              f"Wer die {VORHABEN_ROOT}/-Pfad-Regel liest. Vor JEDER Doc-Form-Änderung",
              "(Umbenennung, Umzug, Überschrift, Marker) diese Liste abarbeiten.",
              ""]
    for k in KONSUMENTEN:
        marke = "HART  " if k["art"] == "hart" else "melder"
        zeilen.append(f"  [{marke}] {k['modul']}")
        zeilen.append(f"           {k['symbol']}")
        zeilen.append(f"           geladen aus: {k['wurzel']}")
    zeilen.append("")
    zeilen.append("Verbotene Muster (Riegel-Test greppt die Module oben dagegen):")
    for m in VERBOTENE_MUSTER:
        zeilen.append(f"  · {m}")
    zeilen.append("")
    zeilen.append("GRENZE: Regressions-Wache gegen genau diese vier Muster —")
    zeilen.append("        keine Struktur-Garantie. Register schlägt Riegel.")
    return "\n".join(zeilen)


def riegel_pruefen(repo_root=None):
    """Greppt die registrierten Konsumenten gegen VERBOTENE_MUSTER.
    → Liste von Treffer-Strings (leer = sauber).

    LIEST DATEIEN — ausschließlich CLI/Selftest, nie Import-Pfad (siehe Vertrag).
    Fehlende Datei → Treffer (fail-loud: ein Register, das ins Leere zeigt, ist
    kaputt und darf nicht still grün sein).
    """
    root = repo_root or _repo_root()
    treffer = []
    for k in KONSUMENTEN:
        pfad = os.path.join(root, k["modul"].replace("/", os.sep))
        try:
            with open(pfad, "r", encoding="utf-8") as fh:
                text = fh.read()
        except OSError as exc:
            treffer.append(f"{k['modul']}: NICHT LESBAR ({exc.__class__.__name__}) "
                           f"- Register zeigt ins Leere")
            continue
        for muster in VERBOTENE_MUSTER:
            if muster in text:
                zeile = next((i + 1 for i, ln in enumerate(text.splitlines())
                              if muster in ln), None)
                treffer.append(f"{k['modul']}:{zeile} - verbotenes Muster: {muster}")
    return treffer


# ---------------------------------------------------------------------------
# Selbsttest
# ---------------------------------------------------------------------------

def _selftest():
    fails = []

    # ASCII-only in der Ausgabe: dieses Modul darf `sys.stdout` NICHT
    # rekonfigurieren (Vertrag: keine Modul-Ebenen-Nebenwirkungen), und die
    # Windows-Konsole ist cp1252 — ein `✗` würde den Selbsttest mit einem
    # UnicodeEncodeError abbrechen, statt die Fehler zu zeigen.
    def pruef(name, ist, soll):
        if ist != soll:
            fails.append(f"  FAIL {name}: ist={ist!r} soll={soll!r}")

    # 1 — aktiv: flach, `referenz/`, neue Tiefe
    for p in (f"{VORHABEN_ROOT}/KONZEPT_X.md",
              f"{VORHABEN_ROOT}/referenz/REFERENZ_X.md",
              f"{VORHABEN_ROOT}/bau-system/1500-probe/BAUPLAN_X.md",
              f"{VORHABEN_ROOT}/RENOVATION_PLAN.md"):
        pruef(f"aktiv {p}", ist_aktive_papier_doc(p), True)

    # 2 — nicht aktiv: Archiv, Backup, bench_data, `_`-Präfix, Tiefe, fremd
    for p in ("plan/konzepte/KONZEPT_X.md",  # Ausnahme (a): alter Pfad als negatives Beispiel
              f"{VORHABEN_ROOT}/konzepte/KONZEPT_X.md",  # Ausnahme (a): abgeschaffter Ordner, nicht aktiv
              f"{VORHABEN_ROOT}/bauplaene/BAUPLAN_X.md",  # Ausnahme (a)
              f"{VORHABEN_ROOT}/memos/MEMO_X.md",  # Ausnahme (a)
              f"{VORHABEN_ROOT}/{_ARCHIV}/alt.md",  # Ausnahme (a)
              f"{VORHABEN_ROOT}/_hook_backup/x.md",
              f"{VORHABEN_ROOT}/bench_data/x.md",
              f"{VORHABEN_ROOT}/_x.md",
              f"{VORHABEN_ROOT}/referenz/tief/x.md",
              f"{VORHABEN_ROOT}/referenz/_x.md",
              f"{VORHABEN_ROOT}/KONZEPT_X.txt",
              VORHABEN_ROOT,
              "RENOVATION.md"):
        pruef(f"nicht aktiv {p}", ist_aktive_papier_doc(p), False)

    # 3 — Bauplan: BEIDE Namensformen + Ordner (heilt den dritten Selbstbruch)
    pruef("bauplan neu flach", ist_papier_bauplan(f"{VORHABEN_ROOT}/BAUPLAN_SYS-DOCFORM-01.md"), True)
    pruef("bauplan alt flach", ist_papier_bauplan(f"{VORHABEN_ROOT}/SYS-GOV-01_x_bauplan.md"), True)
    pruef("bauplan in neuer tiefe", ist_papier_bauplan(f"{VORHABEN_ROOT}/bau-system/1500-probe/BAUPLAN_X.md"), True)
    pruef("bauplan im abgeschafften ordner nicht aktiv",
          ist_papier_bauplan(f"{VORHABEN_ROOT}/bauplaene/BAUPLAN_X.md"), False)
    pruef("konzept ist kein bauplan", ist_papier_bauplan(f"{VORHABEN_ROOT}/KONZEPT_X.md"), False)
    pruef("archiv-bauplan nicht aktiv", ist_papier_bauplan(f"{VORHABEN_ROOT}/{_ARCHIV}/X_bauplan.md"), False)

    # 3b — E5e-1b: abgeschaffte Ordner melden laut (unbekannte Vorhaben-Tiefe), auch Nicht-.md
    for p in (f"{VORHABEN_ROOT}/bauplaene/BAUPLAN_X.md", f"{VORHABEN_ROOT}/konzepte/KONZEPT_X.md",
              f"{VORHABEN_ROOT}/memos/MEMO_X.md", f"{VORHABEN_ROOT}/{_ARCHIV}/alt.md",
              f"{VORHABEN_ROOT}/bauplaene/.gitkeep", f"{VORHABEN_ROOT}/konzepte/bild.png"):
        pruef(f"unbekannte tiefe {p}", unbekannte_vorhaben_tiefe(p), True)
    for p in (f"{VORHABEN_ROOT}/bau-system/1500-x/mockups/M.md", f"{VORHABEN_ROOT}/bau-system/1500-x/mockups/M.png"):
        pruef(f"mockup schweigt {p}", unbekannte_vorhaben_tiefe(p), False)
        pruef(f"mockup nicht aktiv {p}", ist_aktive_papier_doc(p), False)
    pruef("anderer unterordner meldet", unbekannte_vorhaben_tiefe(f"{VORHABEN_ROOT}/bau-system/1500-x/sonstwas/X.md"), True)
    pruef("referenz schweigt", unbekannte_vorhaben_tiefe(f"{VORHABEN_ROOT}/referenz/REFERENZ_X.md"), False)
    pruef("neue tiefe schweigt", unbekannte_vorhaben_tiefe(f"{VORHABEN_ROOT}/bau-system/1500-x/BAUPLAN_X.md"), False)

    # 4 — doc_typ: Namensform flach
    pruef("typ konzept alt", doc_typ(f"{VORHABEN_ROOT}/SYS-PREFLIGHT-01_x_konzept.md"), "konzept")
    pruef("typ memo", doc_typ(f"{VORHABEN_ROOT}/MEMO_X.md"), "memo")
    pruef("typ referenz", doc_typ(f"{VORHABEN_ROOT}/REFERENZ_X.md"), "referenz")
    pruef("typ unbekannt (IDEE_)", doc_typ(f"{VORHABEN_ROOT}/IDEE_X.md"), None)
    pruef("typ unbekannt (PLAN-Anker)", doc_typ(f"{VORHABEN_ROOT}/RENOVATION_PLAN.md"), None)
    # `ECC_REFERENZ.md` ist bewusst NICHT referenz (case-sensitiv, keine
    # kanonische Namensform) — sonst würde die Alt-Form still eingemeindet.
    pruef("typ ECC_REFERENZ bleibt None", doc_typ(f"{VORHABEN_ROOT}/ECC_REFERENZ.md"), None)

    # 5 — Ordner-vor-Name-Präzedenz (die Union-Regel)
    pruef("abgeschaffter ordner ohne typ", doc_typ(f"{VORHABEN_ROOT}/memos/BAUPLAN_X.md"), None)
    pruef("referenz-ordner schlaegt name", doc_typ(f"{VORHABEN_ROOT}/referenz/BAUPLAN_X.md"), "referenz")
    pruef("ordner ohne namensform", doc_typ(f"{VORHABEN_ROOT}/referenz/Irgendwas.md"), "referenz")

    # 6 — rueck_link_ziel für beide Layouts
    pruef("ziel flach", rueck_link_ziel(f"{VORHABEN_ROOT}/KONZEPT_X.md"), "RENOVATION_PLAN.md")
    pruef("ziel referenz", rueck_link_ziel(f"{VORHABEN_ROOT}/referenz/REFERENZ_X.md"), "../RENOVATION_PLAN.md")
    pruef("ziel neue tiefe", rueck_link_ziel(f"{VORHABEN_ROOT}/bau-system/1500-x/BAUPLAN_X.md"),
          "../../RENOVATION_PLAN.md")

    # 8 — Windows-Trenner + `./`-Präfix müssen dasselbe ergeben
    pruef("backslash", ist_aktive_papier_doc(r"docs\vorhaben\KONZEPT_X.md"), True)
    pruef("dot-slash", ist_aktive_papier_doc(f"./{VORHABEN_ROOT}/KONZEPT_X.md"), True)

    # 9 — E3 erweitert die bisherige Discovery um genau die neue Tiefe.
    pruef("wurzeln", set(discovery_wurzeln()), {".", "referenz", "*/[0-9]*-*"})

    # 11 — Namensgrammatik (W1b): kanonische Ziel-Form je Typ akzeptiert,
    #      Alt-Suffix/Fremd-Präfix/Cross-Typ abgelehnt, unbekannter Typ False.
    for typ, gut in (("konzept", "KONZEPT_X.md"), ("bauplan", "BAUPLAN_X.md"),
                     ("memo", "MEMO_X.md"), ("referenz", "REFERENZ_X.md")):
        pruef(f"kanon ok {typ}", kanon_name_ok(typ, gut), True)

    # ALLE 21 W1b-Rename-Ziele (Codex-W1b-6: der versprochene Manifest-Riegel).
    # Jedes muss (a) kanonisch sein UND (b) im Zielordner von doc_typ wieder als
    # sein Typ gelesen werden (typ-treu). Die 26 „nur Umzug"-Docs behalten ihren
    # bereits kanonischen Namen und sind über die doc_typ-Tests oben abgedeckt.
    RENAME_ZIELE = {
        "konzept": ("KONZEPT_SYS-PREFLIGHT-01_plan-start-preflight.md",
                    "KONZEPT_Bauplan-Wettbewerb-Judge.md",
                    "KONZEPT_Bausystem-Autonomer-Loop.md",
                    "KONZEPT_Bausystem-Layout-Zentralisierung.md",
                    "KONZEPT_Feature-Landkarte.md",
                    "KONZEPT_Zwei-Kanal-Modell.md",
                    "KONZEPT_Set-D-Cockpit-Sammlung.md"),
        "bauplan": ("BAUPLAN_SYS-COSTVIEW-001_teil2.md",
                    "BAUPLAN_SYS-ENF-01_enforcement-haertung.md",
                    "BAUPLAN_SYS-GOV-01_cross-set-governance.md",
                    "BAUPLAN_SYS-GOV-02_proposal-lifecycle-complete.md",
                    "BAUPLAN_SYS-GOV-03_proposal-lifecycle-wiring.md",
                    "BAUPLAN_SYS-LOOP-01_autonomer-loop.md",
                    "BAUPLAN_SYS-PANEL-01_bauplan-wettbewerb.md",
                    "BAUPLAN_SYS-PREFLIGHT-01_plan-start-preflight.md",
                    "BAUPLAN_SYS-STATUS-001_phase3_ui_vertiefung.md"),
        "memo": ("MEMO_SYS-BENCH-LIVE-KL-BLATT-v0.md",
                 "MEMO_SYS-BENCH-LIVE-KL-BLATT-v0.1.md",
                 "MEMO_Set-D-Cockpit-Stellungnahme.md"),
        "referenz": ("REFERENZ_ECC-Architektur.md",
                     "REFERENZ_Doc-Vorlagen.md"),
    }
    _rename_summe = sum(len(v) for v in RENAME_ZIELE.values())
    pruef("rename-ziele-summe = 21", _rename_summe, 21)
    for typ, ziele in RENAME_ZIELE.items():
        for ziel in ziele:
            pruef(f"rename kanon {ziel}", kanon_name_ok(typ, ziel), True)
            pruef(f"rename typ-treu {ziel}",
                  doc_typ(f"{VORHABEN_ROOT}/bau-system/1500-x/{ziel}"), typ)

    pruef("kanon lehnt alt-suffix", kanon_name_ok("bauplan", "SYS-GOV-01_x_bauplan.md"), False)
    pruef("kanon lehnt alt-prefix (IDEE_)", kanon_name_ok("konzept", "IDEE_Feature-Landkarte.md"), False)
    pruef("kanon lehnt ECC_REFERENZ", kanon_name_ok("referenz", "ECC_REFERENZ.md"), False)
    pruef("kanon nimmt pfad", kanon_name_ok("konzept", f"{VORHABEN_ROOT}/bau-system/1500-x/KONZEPT_X.md"), True)
    # TYP-TREU: voller Pfad mit widersprechendem Typ → False (Codex-W1b-4)
    pruef("kanon typ-untreu abgelehnt",
          kanon_name_ok("konzept", f"{VORHABEN_ROOT}/referenz/KONZEPT_X.md"), False)
    pruef("kanon unbekannter typ", kanon_name_ok(None, "KONZEPT_X.md"), False)

    # 10 — RIEGEL: kein Konsument trägt eine flach-verdrahtete Zweitdefinition
    treffer = riegel_pruefen()
    if treffer:
        fails.append("  FAIL Riegel (VERBOTENE_MUSTER) - Zweitdefinition gefunden:")
        fails.extend(f"      {t}" for t in treffer)

    if fails:
        print(f"papier_pfade --selftest: {len(fails)} FEHLER")
        print("\n".join(fails))
        return 1
    print("papier_pfade --selftest: alle Prüfungen grün "
          f"(Vertrag v{VERTRAG_VERSION}, {len(KONSUMENTEN)} Konsumenten, "
          f"{len(VERBOTENE_MUSTER)} Riegel-Muster)")
    return 0


def main(argv=None):
    import argparse
    p = argparse.ArgumentParser(
        description=f"Pfad-Klassifikation der {VORHABEN_ROOT}/-Welt (Set-R).")
    p.add_argument("--selftest", action="store_true",
                   help="Selbsttest inkl. Riegel gegen VERBOTENE_MUSTER")
    p.add_argument("--konsumenten", action="store_true",
                   help="Konsumenten-Landkarte ausgeben")
    p.add_argument("--typ", metavar="REL",
                   help="Typ eines repo-relativen Pfades ausgeben")
    args = p.parse_args(argv)
    if args.konsumenten:
        print(konsumenten_report())
        return 0
    if args.typ:
        rel = args.typ
        print(f"{rel}\n  aktiv:     {ist_aktive_papier_doc(rel)}\n"
              f"  typ:       {doc_typ(rel)}\n"
              f"  bauplan:   {ist_papier_bauplan(rel)}\n"
              f"  rueck-link: {rueck_link_ziel(rel)}")
        return 0
    if args.selftest:
        return _selftest()
    p.print_help()
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main())
