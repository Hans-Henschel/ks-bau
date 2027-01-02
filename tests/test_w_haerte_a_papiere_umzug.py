"""W-HAERTE-A (Ticket #495, SYS-HAERTE-01 Paket A): `landen` zieht die Papiere des Tickets selbst um.

Beispiele 1 bis 11 des Bauplans `BAUPLAN_SYS-HAERTE-01_W-HAERTE-A.md` (Abschnitt Abnahme), je
mindestens ein Test, Testname `test_beispiel_<nr>_<kurz>`. Geschrieben VOR dem Bau von einem anderen
Modell als dem Bauer (Trennung Test-Schreiber/Bauer). Diese Datei enthaelt keine Implementierung.

Aufbau: dieselbe Fake-Welt wie `test_schlank_w3_landen.py` (bare origin + Klon + Ticket-Ordner,
`gh` als Attrappe), erweitert um `gh issue list` (Ticket-Zustaende fremder Nummern). Die aktiven
Papiere liegen schon auf `main` (nicht im Ticket-Diff): so loest die Welt keine Papier-Vorab-Pruefung
aus, die ein `papier_check.py` im Ticket-Ordner braeuchte, das die Spiel-Welt nicht hat. Beispiel 9
nutzt die Fremd-Repo-Welt aus `test_ticket_sitzung_fremd.py`.

Soll-Zustand heute (vor dem Bau): rot, wo die Faehigkeit fehlt (Beispiele 1, 2, 3, 7, 8, 11 und
die positiven Teile von 10); gruen duerfen die Gegenproben 4, 5, 6, 9 und 10 (ohne Umzugs-Liste)
sein.

Was die Attrappe NICHT beweist (ehrlich): echtes GitHub (Offenbleiben durch `Refs`, echte
Ticket-Abfrage); die Abfrage-Art fuer fremde Ticket-Zustaende legt der Bau fest (E-3), die Attrappe
beantwortet `gh issue view <nr> --json state` und `gh issue list --state all --json number,state`.
"""
import os
import posixpath
import re
from urllib.parse import unquote

import pytest

from test_schlank_w3_beispiele import git
import test_schlank_w3_landen as _landen
import test_ticket_sitzung_fremd as _fremd
from test_ticketweg_e2 import MARKE, issue_setzen
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_ARCHIV = _ort_wurzeln.ARCHIV_ORDNER
_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="landen laeuft in einer echten Git-Welt (bare origin, Klon, Fake-gh) samt Umzug-Commit; der Fremd-Fall als echter Kindprozess",
    zustaendig="#495",
)

welt = _landen.welt                                    # Fixture: gleicher Aufbau wie die Nachbar-Tests
integritaet_im_main = _landen.integritaet_im_main      # autouse: sauberer Integritaets-Checker in main
tool, ticket, gh_state = _landen.tool, _landen.ticket, _landen.gh_state
w = _fremd.w                                           # Fixture: Fremd-Repo-Welt (nur Beispiel 9)

PAPIER = f"{_REL_VORHABEN}/bau-system/1500-t/BAUPLAN_X.md"
ARCHIV = f"{_ARCHIV}/vorhaben/BAUPLAN_X.md"
PAPIER_Z = f"{_REL_VORHABEN}/bau-system/1500-t/BAUPLAN_Z.md"
PAPIER_V = f"{_REL_VORHABEN}/bau-system/1500-t/BAUPLAN_V.md"
ARCHIV_ALT = f"{_ARCHIV}/vorhaben/BAUPLAN_ALT.md"
REGEL = "docs/rules/regel.md"
SCRIPTS_MD = "docs/tech/SCRIPTS.md"
REFERENZ_Y = f"{_REL_VORHABEN}/referenz/REFERENZ_Y.md"
UMZUG_COMMIT = "Ticket #42: Papiere-Umzug (landen)"

# Die Attrappe kennt `gh issue list` nicht; fremde Ticket-Zustaende kommen aus `issues[<nr>]["state"]`.
_VOR_READY = 'elif argv[:2] == ["pr", "ready"]:'
assert _landen.FAKE.count(_VOR_READY) == 1
FAKE_MIT_LISTE = _landen.FAKE.replace(
    _VOR_READY,
    'elif argv[:2] == ["issue", "list"]:\n'
    '    print(json.dumps([{"number": int(n), "state": v.get("state", "OPEN")}\n'
    '                      for n, v in s.get("issues", {}).items()]))\n' + _VOR_READY)


@pytest.fixture
def bau(welt, monkeypatch):
    """`welt` mit `gh issue list`, Git-Identitaet und gitleaks-Attrappe (Systemgrenze Fremd-CLI)."""
    monkeypatch.setattr(_landen, "FAKE", FAKE_MIT_LISTE)
    (welt["tmp"] / "fake_gh.py").write_text(FAKE_MIT_LISTE, encoding="utf-8")
    bin_ordner = welt["tmp"] / "bin"
    bin_ordner.mkdir()
    if os.name == "nt":
        (bin_ordner / "gitleaks.cmd").write_text("@exit /b 0\n", encoding="utf-8")
    else:
        leck = bin_ordner / "gitleaks"
        leck.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        leck.chmod(0o755)
    welt["env"].update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
                       GIT_COMMITTER_EMAIL="t@t", PATH=str(bin_ordner) + os.pathsep + welt["env"]["PATH"])
    return welt


# --- Hilfen ---------------------------------------------------------------------------------

def papier(ticket_feld="#42", zusatz=""):
    return "# BAUPLAN X\n\n**Ticket:** %s\n\n## Ziel\n\nText.\n%s" % (ticket_feld, zusatz)


def in_main(wlt, dateien):
    """Dateien auf main legen und pushen (vor `start`, damit der Ticket-Zweig sie erbt)."""
    klon = wlt["klon"]
    for rel, text in dateien.items():
        pfad = klon / rel
        pfad.parent.mkdir(parents=True, exist_ok=True)
        pfad.write_bytes(text.encode("utf-8"))
    git(klon, "add", "-A")
    git(klon, "commit", "-m", "Papiere auf main")
    git(klon, "push", "origin", "main")


def dauerwissen_setzen(ordner, wert):
    """Uebergabe: vorhandenen Abschnitt `## Dauerwissen` entfernen; bei `wert` nicht None neu anhaengen."""
    pfad = ordner / "Uebergabe.md"
    zeilen, behalten, drin = pfad.read_text(encoding="utf-8").splitlines(), [], False
    for z in zeilen:
        if re.match(r"^##[ \t]+Dauerwissen\s*$", z):
            drin = True
            continue
        if drin and z.startswith("## "):
            drin = False
        if not drin:
            behalten.append(z)
    text = "\n".join(behalten) + "\n"
    if wert is not None:
        text += "\n## Dauerwissen\n\n%s\n" % wert
    pfad.write_text(text, encoding="utf-8")


def aufbau(wlt, dateien, dauerwissen="keins", offen=(), zu=()):
    """Papiere auf main, Ticket-Zustaende gesetzt, Ticket #42 gestartet, Uebergabe mit/ohne Dauerwissen."""
    in_main(wlt, dateien)
    issue_setzen(wlt, "42", state="OPEN")
    for n in offen:
        issue_setzen(wlt, str(n), state="OPEN")
    for n in zu:
        issue_setzen(wlt, str(n), state="CLOSED")
    ordner = ticket(wlt)
    dauerwissen_setzen(ordner, dauerwissen)
    return ordner


def standard_dateien(**zusatz):
    dateien = {
        PAPIER: papier(),
        REGEL: "# Regel\n\nSiehe [Plan](../vorhaben/bau-system/1500-t/BAUPLAN_X.md).\n",
    }
    dateien.update(zusatz)
    return dateien


def ausgabe(p):
    return p.stdout + p.stderr


def verfolgt_md(ordner):
    return [z for z in git(ordner, "ls-files", "*.md").stdout.splitlines() if z]


_LINK = re.compile(r"\]\(\s*<?([^)\s>#?]+)")


def ziele(ordner, rel):
    """(zeile, aufgeloester repo-relativer Pfad) je Inline-Link der Datei; Aussen-Links entfallen."""
    out = []
    text = (ordner / rel).read_text(encoding="utf-8")
    for nr, zeile in enumerate(text.splitlines(), 1):
        for m in _LINK.finditer(zeile):
            roh = unquote(m.group(1))
            if re.match(r"^[a-z][a-z0-9+.-]*:", roh) or roh.startswith("/"):
                continue
            out.append((nr, posixpath.normpath(posixpath.join(posixpath.dirname(rel), roh))))
    return out


def tote_verweise(ordner):
    """Eigene Pruefung (unabhaengig vom Code unter Test): (datei, zeile, ziel) je Link ohne Datei."""
    return [(rel, nr, ziel) for rel in verfolgt_md(ordner) for nr, ziel in ziele(ordner, rel)
            if not (ordner / ziel).exists()]


def umzug_commit(ordner):
    """Zeilen `<Status>\\t<Pfade>` des Commits `UMZUG_COMMIT` im Zweig, sonst None."""
    log = git(ordner, "log", "--format=@@%s", "--name-status", "-M", "-n", "30").stdout
    for block in log.split("@@"):
        kopf, _, rest = block.partition("\n")
        if kopf.strip() == UMZUG_COMMIT:
            return [z for z in rest.splitlines() if z.strip()]
    return None


def nichts_gelandet(wlt):
    s = gh_state(wlt)
    assert s["merges"] == []
    assert not [c for c in s["calls"] if c[:2] == ["pr", "create"]]


# --- Beispiel 1 -----------------------------------------------------------------------------

def test_beispiel_1_landen_zieht_eigenes_papier_um_umbenennung_ohne_toten_verweis(bau):
    """Beispiel 1: abschliessende Landung (Refs #N) + aktives Papier `**Ticket:** #N` + `## Dauerwissen` = keins
    -> Papier unter `<Archiv>/`, Commit `Ticket #N: Papiere-Umzug (landen)` als Umbenennung (R),
    kein Verweis tot."""
    w_ = bau
    ordner = aufbau(w_, standard_dateien())
    assert tote_verweise(ordner) == []                           # Ausgangslage sauber

    p = tool(w_, "landen", "42")

    assert p.returncode == 0, ausgabe(p)
    assert (ordner / ARCHIV).is_file() and not (ordner / PAPIER).exists()
    zeilen = umzug_commit(ordner)
    assert zeilen is not None, "Commit '%s' fehlt im Zweig" % UMZUG_COMMIT
    umbenennung = [z for z in zeilen if z.startswith("R") and PAPIER in z and ARCHIV in z]
    assert umbenennung, zeilen                                   # Status R: Quelle und Ziel im selben Eintrag
    assert tote_verweise(ordner) == []                           # kein Verweis tot
    assert ziele(ordner, REGEL) == [(3, ARCHIV)]                 # der Verweis aus der Regel folgt dem Papier
    s = gh_state(w_)
    assert s["merges"] == [1] and s["prs"][0]["body"].startswith("Refs #42\n")
    assert "## Dauerwissen" in s["prs"][0]["body"]               # A3: der Abschnitt kommt im PR-Text an
    git(w_["klon"], "fetch", "origin")                           # der Umzug liegt im gelandeten Stand
    assert git(w_["klon"], "cat-file", "-e", "origin/main:" + ARCHIV, check=False).returncode == 0
    assert git(w_["klon"], "cat-file", "-e", "origin/main:" + PAPIER, check=False).returncode != 0


# --- Beispiel 2 -----------------------------------------------------------------------------

def test_beispiel_2_ohne_dauerwissen_bricht_landen_vor_dem_umzug_ab(bau):
    """Beispiel 2: derselbe Fall ohne Abschnitt `## Dauerwissen` -> Abbruch "Dauerwissen fehlt",
    nennt das Papier; nichts ist verschoben."""
    w_ = bau
    ordner = aufbau(w_, standard_dateien(), dauerwissen=None)
    kopf = git(ordner, "rev-parse", "HEAD").stdout

    p = tool(w_, "landen", "42")

    assert p.returncode == 2, ausgabe(p)
    assert "Dauerwissen fehlt" in ausgabe(p)
    assert "BAUPLAN_X.md" in ausgabe(p)                          # nennt das Papier
    assert (ordner / PAPIER).is_file() and not (ordner / ARCHIV).exists()
    assert umzug_commit(ordner) is None
    assert git(ordner, "rev-parse", "HEAD").stdout == kopf
    nichts_gelandet(w_)


def test_beispiel_2_leerer_dauerwissen_abschnitt_zaehlt_als_fehlend(bau):
    """Beispiel 2 (Gegenprobe zur Form): Ueberschrift ohne Inhalt ist nicht "nicht leer" (A3)."""
    w_ = bau
    ordner = aufbau(w_, standard_dateien(), dauerwissen="")

    p = tool(w_, "landen", "42")

    assert p.returncode == 2, ausgabe(p)
    assert "Dauerwissen fehlt" in ausgabe(p)
    assert (ordner / PAPIER).is_file() and not (ordner / ARCHIV).exists()
    nichts_gelandet(w_)


# --- Beispiel 3 -----------------------------------------------------------------------------

def test_beispiel_3_genanntes_referenz_papier_fehlt_bricht_ab(bau):
    """Beispiel 3: `## Dauerwissen` = Pfad einer nicht vorhandenen Datei -> Abbruch
    "genanntes Referenz-Papier fehlt"."""
    w_ = bau
    ordner = aufbau(w_, standard_dateien(), dauerwissen=REFERENZ_Y)
    assert not (ordner / REFERENZ_Y).exists()

    p = tool(w_, "landen", "42")

    assert p.returncode == 2, ausgabe(p)
    assert "genanntes Referenz-Papier fehlt" in ausgabe(p)
    assert "REFERENZ_Y.md" in ausgabe(p)
    assert (ordner / PAPIER).is_file() and not (ordner / ARCHIV).exists()
    assert umzug_commit(ordner) is None
    nichts_gelandet(w_)


def test_beispiel_3_gegenprobe_vorhandenes_referenz_papier_genuegt(bau):
    """Beispiel 3 (Gegenprobe, A3): existiert das genannte REFERENZ-Papier im Zweig, ist die Sperre erfuellt."""
    w_ = bau
    ordner = aufbau(w_, standard_dateien(**{REFERENZ_Y: "# Referenz Y\n\nDauerwissen.\n"}),
                    dauerwissen=REFERENZ_Y)

    p = tool(w_, "landen", "42")

    assert p.returncode == 0, ausgabe(p)
    assert "genanntes Referenz-Papier fehlt" not in ausgabe(p)
    assert (ordner / ARCHIV).is_file() and not (ordner / PAPIER).exists()


# --- Beispiel 4 -----------------------------------------------------------------------------

def test_beispiel_4_refs_pr_zieht_nichts_um_und_dauerwissen_ist_keine_pflicht(bau):
    """Beispiel 4: PR mit `Refs #N` (Ticket bleibt offen) -> nichts zieht um, die Zeile "Dauerwissen"
    ist keine Pflicht. Gegenprobe: darf heute gruen sein."""
    w_ = bau
    ordner = aufbau(w_, standard_dateien(), dauerwissen=None)
    issue_setzen(w_, labels=[{"name": MARKE}])                   # Marke -> nicht abschliessend, kein Umzug

    p = tool(w_, "landen", "42")

    assert p.returncode == 0, ausgabe(p)
    assert gh_state(w_)["prs"][0]["body"].startswith("Refs #42\n")
    assert "Dauerwissen fehlt" not in ausgabe(p)
    assert (ordner / PAPIER).is_file() and not (ordner / ARCHIV).exists()
    assert umzug_commit(ordner) is None


# --- Beispiel 5 -----------------------------------------------------------------------------

def test_beispiel_5_papier_mit_offenem_zweit_ticket_zieht_nicht_um(bau):
    """Beispiel 5: Papier `**Ticket:** #N, #M`, #M ist offen -> kein Umzug (Gegenprobe zur Definition).
    Auch keine Dauerwissen-Pflicht, denn es gibt kein eigenes Papier. Darf heute gruen sein."""
    w_ = bau
    ordner = aufbau(w_, {PAPIER: papier("#42, #7")}, dauerwissen=None, offen=[7])

    p = tool(w_, "landen", "42")

    assert p.returncode == 0, ausgabe(p)
    assert gh_state(w_)["prs"][0]["body"].startswith("Refs #42\n")
    assert "Dauerwissen fehlt" not in ausgabe(p)
    assert (ordner / PAPIER).is_file() and not (ordner / ARCHIV).exists()
    assert umzug_commit(ordner) is None


# --- Beispiel 6 -----------------------------------------------------------------------------

def test_beispiel_6_schon_archiviertes_papier_loest_nichts_aus(bau):
    """Beispiel 6: Papier von #N liegt schon unter `<Archiv>/vorhaben/` -> keine Aktion, keine
    Pflicht-Zeile (Gegenprobe W11-Fehlalarm). Darf heute gruen sein."""
    w_ = bau
    ordner = aufbau(w_, {ARCHIV: papier()}, dauerwissen=None)

    p = tool(w_, "landen", "42")

    assert p.returncode == 0, ausgabe(p)
    assert "Dauerwissen fehlt" not in ausgabe(p)
    assert (ordner / ARCHIV).is_file()
    assert umzug_commit(ordner) is None
    assert gh_state(w_)["merges"] == [1]


# --- Beispiel 7 -----------------------------------------------------------------------------

def test_beispiel_7_verweis_aus_anderem_aktiven_papier_folgt_dem_umzug(bau):
    """Beispiel 7: ein anderes aktives Papier verweist mit `](BAUPLAN_X.md)` auf das
    umziehende -> der Verweis zeigt danach auf `<Archiv>/` und dasselbe Papier."""
    w_ = bau
    fremdes = "# BAUPLAN V\n\n**Ticket:** #50\n\n## Ziel\n\nSiehe [X](BAUPLAN_X.md).\n"
    ordner = aufbau(w_, standard_dateien(**{PAPIER_V: fremdes}), offen=[50])
    assert ziele(ordner, PAPIER_V) == [(7, PAPIER)]

    p = tool(w_, "landen", "42")

    assert p.returncode == 0, ausgabe(p)
    assert (ordner / ARCHIV).is_file() and not (ordner / PAPIER).exists()
    assert (ordner / PAPIER_V).is_file()                         # das andere Papier (Ticket #50 offen) bleibt aktiv
    assert ziele(ordner, PAPIER_V) == [(7, ARCHIV)]              # zeigt auf <Archiv>/ und dasselbe Papier
    assert f"](../../../../{_ARCHIV}/vorhaben/BAUPLAN_X.md)" in (ordner / PAPIER_V).read_text(encoding="utf-8")
    assert tote_verweise(ordner) == []


# --- Beispiel 8 -----------------------------------------------------------------------------

def test_beispiel_8_probelauf_nennt_umzugsliste_und_aendert_nichts(bau):
    """Beispiel 8: `landen --nur-pruefen N` -> die Umzugs-Liste steht in der Ausgabe, `git status` ist
    danach unveraendert (auch Kopf, Papier-Ort, keine Landung)."""
    w_ = bau
    ordner = aufbau(w_, standard_dateien())
    status_vorher = git(ordner, "status", "--porcelain", "--ignored").stdout
    kopf = git(ordner, "rev-parse", "HEAD").stdout
    refs = git(w_["origin"], "for-each-ref", "--format=%(refname) %(objectname)").stdout

    p = tool(w_, "landen", "42", "--nur-pruefen")

    assert p.returncode == 0, ausgabe(p)
    assert PAPIER in ausgabe(p)                                  # die Umzugs-Liste nennt das Papier
    assert "Dauerwissen" in ausgabe(p)                           # und den Stand der Zeile
    assert git(ordner, "status", "--porcelain", "--ignored").stdout == status_vorher
    assert git(ordner, "rev-parse", "HEAD").stdout == kopf
    assert (ordner / PAPIER).is_file() and not (ordner / ARCHIV).exists()
    assert umzug_commit(ordner) is None
    assert git(w_["origin"], "for-each-ref", "--format=%(refname) %(objectname)").stdout == refs
    nichts_gelandet(w_)


def test_beispiel_8_probelauf_ohne_dauerwissen_nennt_den_stand_und_aendert_nichts(bau):
    """Beispiel 8 (A4): auch ohne Zeile "Dauerwissen" nennt der Probelauf die Papiere und den Stand
    der Zeile; verschoben und geschrieben wird nichts."""
    w_ = bau
    ordner = aufbau(w_, standard_dateien(), dauerwissen=None)
    status_vorher = git(ordner, "status", "--porcelain", "--ignored").stdout

    p = tool(w_, "landen", "42", "--nur-pruefen")

    assert PAPIER in ausgabe(p)
    assert "Dauerwissen" in ausgabe(p)
    assert git(ordner, "status", "--porcelain", "--ignored").stdout == status_vorher
    assert (ordner / PAPIER).is_file() and not (ordner / ARCHIV).exists()
    nichts_gelandet(w_)


# --- Beispiel 9 -----------------------------------------------------------------------------

def test_beispiel_9_fremd_repo_weg_ohne_umzug_und_ohne_dauerwissen_pflicht(w):
    """Beispiel 9: Fremd-Repo-Weg -> Paket A entfaellt wie die uebrigen Papier-Pruefungen; es zieht
    nichts um und "Dauerwissen" ist keine Pflicht. Gegenprobe: darf heute gruen sein."""
    _fremd.fremd_ticket(w)
    (w["stueck"] / PAPIER).parent.mkdir(parents=True, exist_ok=True)
    (w["stueck"] / PAPIER).write_bytes(papier().encode("utf-8"))
    git(w["stueck"], "add", PAPIER)
    git(w["stueck"], "commit", "-m", "Papier im Werkstueck")

    p = _fremd.lauf(w, "landen", "42")

    assert p.returncode == 0, ausgabe(p)
    assert "Dauerwissen fehlt" not in ausgabe(p)
    entfaellt = [z for z in p.stdout.splitlines() if z.startswith("ENTFAELLT (Fremd-Repo)")]
    assert entfaellt and "Papier" in entfaellt[0]
    # Das Papier bleibt im Projekt-Repo dort, wo es war; kein Umzug-Commit.
    assert git(w["origin_fremd"], "cat-file", "-e", "main:" + PAPIER, check=False).returncode == 0
    assert git(w["origin_fremd"], "cat-file", "-e", "main:" + ARCHIV, check=False).returncode != 0
    assert "Papiere-Umzug" not in git(w["origin_fremd"], "log", "main", "--format=%s").stdout


# --- Beispiel 10 ----------------------------------------------------------------------------

def test_beispiel_10_altbestand_mit_geschlossenem_fremd_ticket_bleibt_liegen(bau):
    """Beispiel 10: abschliessende Landung (Refs #N), aktives Papier `BAUPLAN_Z.md` mit nur `**Ticket:** #K`, #K geschlossen
    -> Z bleibt liegen (Altbestand, A6); ohne eigene Papiere keine Dauerwissen-Pflicht. Darf heute gruen sein."""
    w_ = bau
    ordner = aufbau(w_, {PAPIER_Z: papier("#9")}, dauerwissen=None, zu=[9])

    p = tool(w_, "landen", "42")

    assert p.returncode == 0, ausgabe(p)
    assert gh_state(w_)["prs"][0]["body"].startswith("Refs #42\n")
    assert "Dauerwissen fehlt" not in ausgabe(p)
    assert (ordner / PAPIER_Z).is_file()
    assert not (ordner / f"{_ARCHIV}/vorhaben/BAUPLAN_Z.md").exists()
    assert umzug_commit(ordner) is None


def test_beispiel_10_umzugsliste_und_umzug_nennen_den_altbestand_nicht(bau):
    """Beispiel 10: neben dem eigenen Papier X liegt Altbestand Z (#K geschlossen). Die Umzugs-Liste
    (Probelauf) nennt X, nicht Z; nach der Landung ist nur X umgezogen und Z liegt unberuehrt."""
    w_ = bau
    ordner = aufbau(w_, standard_dateien(**{PAPIER_Z: papier("#9")}), zu=[9])

    probe = tool(w_, "landen", "42", "--nur-pruefen")
    assert PAPIER in ausgabe(probe)
    assert "BAUPLAN_Z" not in ausgabe(probe)

    p = tool(w_, "landen", "42")

    assert p.returncode == 0, ausgabe(p)
    assert (ordner / ARCHIV).is_file() and not (ordner / PAPIER).exists()
    assert (ordner / PAPIER_Z).is_file()
    zeilen = umzug_commit(ordner)
    assert zeilen is not None
    assert not [z for z in zeilen if "BAUPLAN_Z" in z]


# --- Beispiel 11 ----------------------------------------------------------------------------

def _beispiel_11_dateien(archiv_verweis=f"[X](../../{_REL_VORHABEN}/bau-system/1500-t/BAUPLAN_X.md)"):
    return standard_dateien(**{
        ARCHIV_ALT: "# BAUPLAN ALT\n\n**Ticket:** #3\n\n## Ziel\n\nSiehe %s.\n" % archiv_verweis,
        SCRIPTS_MD: "# Scripts\n\nPapier: [Plan](../vorhaben/bau-system/1500-t/BAUPLAN_X.md).\n",
    })


def test_beispiel_11_verweise_aus_archiv_papier_und_docs_tech_folgen_dem_umzug(bau):
    """Beispiel 11: ein Archiv-Papier und `docs/tech/SCRIPTS.md` verweisen auf das umziehende Papier
    -> beide Verweise zeigen danach auf den neuen Ort und loesen auf; kein toter Verweis."""
    w_ = bau
    ordner = aufbau(w_, _beispiel_11_dateien())
    assert ziele(ordner, ARCHIV_ALT) == [(7, PAPIER)]
    assert ziele(ordner, SCRIPTS_MD) == [(3, PAPIER)]

    p = tool(w_, "landen", "42")

    assert p.returncode == 0, ausgabe(p)
    assert ziele(ordner, ARCHIV_ALT) == [(7, ARCHIV)]            # Verweis im Archiv wurde mit umgebogen
    assert ziele(ordner, SCRIPTS_MD) == [(3, ARCHIV)]
    assert (ordner / ARCHIV).is_file()                           # und beide loesen auf
    assert tote_verweise(ordner) == []                           # "kein toter Verweis auf das umgezogene Papier"


def test_beispiel_11_gegenprobe_unveraendert_gebliebener_verweis_bricht_benannt_ab(bau):
    """Beispiel 11 (Gegenprobe): bleibt einer der beiden Verweise unveraendert, bricht `landen`
    benannt ab und nennt Datei und Zeile; nichts wird gelandet.
    Annahme: ein Link mit Leerzeichen um das Ziel, `[X]( ../../<Vorhaben>/bau-system/1500-t/BAUPLAN_X.md )`, ist ein
    gueltiger Markdown-Link, den der Umbieger von `papier_umzug.py` heute auslaesst
    (`text_umbiegen` -> 0 Aenderungen), den die Zaehlung toter Links (`tote_links`) aber findet.
    Die Meldung nennt `<Datei>:<Zeile>` (Form `neu toter Link: <Datei>:<Zeile> -> <Ziel>`)."""
    w_ = bau
    # Annahme: Der Unveraendert-Fall ist ueber das Leerzeichen-Ziel herstellbar (siehe Docstring);
    # Ort und Wortlaut der Abbruch-Meldung legt der Plan nicht fest, getestet wird nur "nicht 0" und "Datei:Zeile".
    ordner = aufbau(w_, _beispiel_11_dateien(archiv_verweis=f"[X]( ../../{_REL_VORHABEN}/bau-system/1500-t/BAUPLAN_X.md )"))
    kopf_zeile = 7

    p = tool(w_, "landen", "42")

    assert p.returncode != 0, ausgabe(p)
    assert "BAUPLAN_ALT.md:%d" % kopf_zeile in ausgabe(p)        # Datei und Zeile benannt
    nichts_gelandet(w_)
    assert (ordner / ARCHIV_ALT).is_file()


# --- E7.11l (#2678, Beispiel 33): lebender Plan bleibt beim Landen liegen --------------------------

def _uebersicht(*marker):
    zeilen = "".join("| Etappe %d (E%d) | tut was | %s |\n" % (i, i, m) for i, m in enumerate(marker, 1))
    return ("\n## Hans-\u00dcbersicht\n\n| Welle | Was sie tut | Status |\n|---|---|---|\n%s" % zeilen)


@pytest.mark.parametrize("marker", ["\U0001F4CB", "\U0001F51C", "\U0001F536"])
def test_e711l_probelauf_plan_mit_offener_etappe_bleibt_ohne_dauerwissen_pflicht(bau, marker):
    text = papier(zusatz=_uebersicht("\u2705", marker, "\u23F8", "\u2B55", marker))
    ordner = aufbau(bau, {PAPIER: text}, dauerwissen=None)
    p = tool(bau, "landen", "42", "--nur-pruefen")
    out = ausgabe(p)
    assert ("Plan bleibt aktiv (offene Etappen: Etappe 2 (E2), Etappe 5 (E5)): %s" % PAPIER) in out
    assert "%s -> " % PAPIER not in out and "Dauerwissen: keine Pflicht" in out
    assert (ordner / PAPIER).is_file()


def test_e711l_landen_laesst_offenen_plan_liegen_und_zieht_fertigen_um(bau):
    dateien = {PAPIER: papier(zusatz=_uebersicht("\u2705", "\U0001F4CB")),
               PAPIER_Z: papier(zusatz=_uebersicht("\u2705", "\u23F8", "\u2B55"))}
    ordner = aufbau(bau, dateien)
    p = tool(bau, "landen", "42")
    out = ausgabe(p)
    assert p.returncode == 0, out
    assert ("Plan bleibt aktiv (offene Etappen: Etappe 2 (E2)): %s" % PAPIER) in out
    assert (ordner / PAPIER).is_file() and not (ordner / ARCHIV).exists()
    assert (ordner / f"{_ARCHIV}/vorhaben/BAUPLAN_Z.md").is_file() and not (ordner / PAPIER_Z).exists()


def test_e711l_offene_etappen_alle_status_tabellen_nur_in_der_hans_uebersicht():
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import papier_check
    text = (_uebersicht("\u2705") + "\n| Teil | Zustand |\n|---|---|\n| **Zweite** | \U0001F536 |\n"
            "\n## Weiter\n\n| Welle | Status |\n|---|---|\n| Fremd | \U0001F4CB |\n")
    assert papier_check.offene_etappen(text) == ["Zweite"]
    assert papier_check.offene_etappen("# X\n\n| Welle | Status |\n|---|---|\n| A | \U0001F4CB |\n") == []
    assert papier_check.offene_etappen("## Hans-\u00dcbersicht\n\n| Welle | Was |\n|---|---|\n| A | \U0001F4CB |\n") == []


def test_3043_leerer_zweig_mit_papiere_umzug_landet(bau):
    """Ticket #3043: ohne eigene Arbeit-Commits erzeugt erst der Umzug in `landen` den Commit -
    der Waechter "nichts zu landen" darf das nicht abbrechen."""
    w_ = bau
    in_main(w_, standard_dateien())
    issue_setzen(w_, "42", state="OPEN")
    p = tool(w_, "start", "42", "--kurz", "probe")
    assert p.returncode == 0, ausgabe(p)
    ordner = w_["wt"] / "42"
    dauerwissen_setzen(ordner, "keins")

    p = tool(w_, "landen", "42")

    assert p.returncode == 0, ausgabe(p)
    assert umzug_commit(ordner) is not None
    assert gh_state(w_)["merges"] == [1]
