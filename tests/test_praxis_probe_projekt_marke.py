"""SYS-FIXDIENST-01 (#4765): Praxis-Lauf, Projekt-Marke im Probe-Klon nicht beachten (`landen --ohne-projekt`).

Vor dem Bau geschrieben (Bauplan docs/vorhaben/bau-system/4765-sys-fixdienst-01/, Abschnitt "Testliste fuer den Bau").
Gefangener Fehler: Der Praxis-Lauf wird bei jedem Projekt-Ticket rot ("Projekt-Datei ... fehlt"), weil der Probe-Klon
(eigenes Repo, nie ein Fremd-Projekt) in den Fremd-Weg von `landen` gerät (Befunde 169-t4194, 168-t4194, 171-t4409).

Aufbau: `welt` (bare origin, Fake-gh) wie in tests/test_ticket_sitzung_nurpruefen.py; der Probe-Klon ist ein eigenes
Temp-Repo (Klon des origin, damit `ks_bau` falsch ist) unter `<tmp>/_runtime/<PRAXIS_LAUF_ORDNER>/<stempel>/haupt.worktrees/<nr>`.

Testgrenze (ehrlich): Der Fremd-Weg wird in der Probe nicht geuebt; er bleibt durch test_ticket_sitzung_fremd*.py und
..._ksbau_probe.py gedeckt (T6 haelt nur den Eintritt ohne Schalter fest). Beispiel 8 (echter Praxis-Lauf mit Netz,
Marke `wartet-auf-hans`) ist Handprobe nach der Landung; nicht geprueft hier.
"""
import sys
from types import SimpleNamespace

import pytest

from test_schlank_w3_beispiele import SKRIPT, WURZEL, git
import test_schlank_w3_landen as _landen
from test_ticketweg_e2 import issue_setzen
from _im_prozess import im_prozess
from test_ticket_sitzung_fremd import VORSATZ   # gh-Attrappe mit `repo view` (Fremd-Weg liest das Projekt-Repo)

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="landen --nur-pruefen laeuft in einer echten Git-Welt (bare origin, Probe-Klon, Fake-gh) im Test-Prozess",
    zustaendig="#4765",
)

welt = _landen.welt                                    # Fixture: Bau-System-Fixture wie die Nachbar-Tests
integritaet_im_main = _landen.integritaet_im_main      # autouse: sauberer Integritaets-Checker in main
gh_state = _landen.gh_state

sys.path.insert(0, str(WURZEL / "scripts"))
import wurzeln  # noqa: E402
import praxis_lauf as pl  # noqa: E402
import ticket_sitzung as ts  # noqa: E402

# Nur fuer den Pfadaufbau: fehlt die Konstante noch (Stand vor dem Bau), bleibt der Test am fachlichen Grund rot
# und nicht an einem Importfehler der ganzen Datei. Genau ein Test (T8) verlangt die Konstante selbst.
PRAXIS_ORDNER = getattr(wurzeln, "PRAXIS_LAUF_ORDNER", "praxis_lauf")  # Literal nur Pfadaufbau, siehe oben

FAKE_GH = VORSATZ + _landen.FAKE

PROJEKT = "ks-fremd-probe"
MARKE = "projekt:" + PROJEKT
URL = "https://github.com/Hans-Henschel/kalter-stern/issues/42"
NICHT_BEACHTET = "Probe: Projekt-Marke projekt:ks-fremd-probe nicht beachtet"
DATEI_FEHLT = "Projekt-Datei"                          # "ABBRUCH: Projekt-Datei <pfad> fehlt - nicht gelandet."


@pytest.fixture(autouse=True)
def _fremd_attrappe(welt):
    """gh-Attrappe mit `repo view` (auch als Datei, fuer Aufrufe ausserhalb des Test-Prozesses) und eine
    vorhandene Fremd-Ablage (`KS_FREMD_ABLAGE` muss ein Verzeichnis sein)."""
    (welt["tmp"] / "fake_gh.py").write_text(FAKE_GH, encoding="utf-8")
    (welt["tmp"] / "ablage").mkdir(exist_ok=True)


def ticket_setzen(w, *marken, nr="42"):
    issue_setzen(w, nr=nr, number=int(nr), title="Probe Ticket", body="Das Ziel", state="OPEN", url=URL,
                 labels=[{"name": m} for m in marken])


def probe_klon(w, unter=None, nr="42"):
    """Eigenstaendiges Temp-Repo (Klon des origin, `ks_bau` falsch) auf Zweig ticket/<nr>-praxis, wie ihn
    `_klon_anlegen()` baut; Ort `<tmp>/_runtime/praxis_lauf/<stempel>/haupt.worktrees/<nr>` (oder `unter`)."""
    dach = unter if unter is not None else (w["tmp"] / "_runtime" / PRAXIS_ORDNER / "20261217T000000.000000Z"
                                            / "haupt.worktrees")
    klon = dach / nr
    dach.mkdir(parents=True, exist_ok=True)
    git(w["tmp"], "clone", str(w["origin"]), str(klon))
    git(klon, "checkout", "-b", "ticket/%s-praxis" % nr)
    return klon


def lauf(w, klon, *argumente, mit_dir=True, cwd=None):
    """`ticket_sitzung.py landen ...` im Test-Prozess mit Fake-gh; Arbeitsordner der Probe-Klon (wie der Schritt)."""
    argv = list(argumente)
    if mit_dir:
        argv += ["--worktrees-dir", str(klon.parent)]
    return _landen_im_prozess(w, argv, cwd or klon)


def _landen_im_prozess(w, argv, cwd):
    env = dict(w["env"], KS_FREMD_ABLAGE=str(w["tmp"] / "ablage"))
    return im_prozess(SKRIPT, argv, cwd=cwd, env=env, vorbereiten=_landen._gh_naht,
                      fakes={w["tmp"] / "fake_gh.py": FAKE_GH})


def zaehler_fremd_pruefart(monkeypatch):
    """Zaehlt Aufrufe von `_fremd_pruefart` (liest die Projekt-Datei) - im Test-Prozess ueber das frisch geladene
    Modul; `im_prozess` laedt `ticket_sitzung` neu, darum Naht ueber `vorbereiten`."""
    aufrufe = []

    def vorbereiten(modul, mp):
        _landen._gh_naht(modul, mp)
        echt = modul._fremd_pruefart
        mp.setattr(modul, "_fremd_pruefart", lambda ordner: aufrufe.append(str(ordner)) or echt(ordner))

    return aufrufe, vorbereiten


def lauf_gezaehlt(w, klon, *argumente, mit_dir=True, cwd=None, monkeypatch=None):
    aufrufe, vorbereiten = zaehler_fremd_pruefart(monkeypatch)
    argv = list(argumente)
    if mit_dir:
        argv += ["--worktrees-dir", str(klon.parent)]
    env = dict(w["env"], KS_FREMD_ABLAGE=str(w["tmp"] / "ablage"))
    p = im_prozess(SKRIPT, argv, cwd=cwd or klon, env=env, vorbereiten=vorbereiten,
                   fakes={w["tmp"] / "fake_gh.py": FAKE_GH})
    return p, aufrufe


def refs(w):
    return git(w["origin"], "for-each-ref", "--format=%(refname) %(objectname)").stdout


def maengel(p):
    return [z for z in (p.stdout + p.stderr).splitlines() if "fehlt" in z or "Mangel" in z]


# --- T1 / Beispiel 1 -------------------------------------------------------------------------

def test_t1_projekt_ticket_probe_klon_ohne_projekt_nur_uebergabe_mangel(welt, monkeypatch):
    # Beispiel 1
    w = welt
    ticket_setzen(w, MARKE)
    klon = probe_klon(w)
    p, aufrufe = lauf_gezaehlt(w, klon, "landen", "42", "--nur-pruefen", "--ohne-projekt", monkeypatch=monkeypatch)
    text = p.stdout + p.stderr
    assert NICHT_BEACHTET in text, text
    assert DATEI_FEHLT not in text, text                       # keine Meldung "Projekt-Datei ... fehlt"
    assert p.returncode == 2, text                             # wie `fuehre_schritt()` es erwartet: Exit 2 ...
    assert "Uebergabe fehlt" in text, text                     # ... mit dem Uebergabe-Mangel
    assert "Mangel gefunden: 1" in p.stderr, text              # ... und genau einem Mangel
    assert aufrufe == []                                       # Einwand: Projekt-Datei wird nie gelesen


# --- T2 / Beispiel 2 -------------------------------------------------------------------------

def test_t2_papier_rolle_alt_wie_ohne_schalter(welt, monkeypatch):
    # Beispiel 2
    w = welt
    ticket_setzen(w, MARKE)
    klon = probe_klon(w)
    p, aufrufe = lauf_gezaehlt(w, klon, "landen", "42", "--nur-pruefen", "--ohne-projekt", "--papier",
                               monkeypatch=monkeypatch)
    text = p.stdout + p.stderr
    assert NICHT_BEACHTET in text, text
    assert DATEI_FEHLT not in text, text
    assert aufrufe == []
    # Rolle `alt` wie ohne den Schalter: der Papier-Lauf nahm den Werkstueck-Weg nie (Einheitentest am Ziel)
    ohne = lauf(w, klon, "landen", "42", "--nur-pruefen", "--papier")
    assert DATEI_FEHLT not in ohne.stdout + ohne.stderr, ohne.stdout + ohne.stderr
    args = SimpleNamespace(papier=True, worktrees_dir=None)
    ziel = ts._landeziel(args, "42", klon, {"projekt": PROJEKT}, ks_bau=False)
    assert ziel.rolle == "alt"


# --- T3 / Beispiel 3 -------------------------------------------------------------------------

def test_t3_ohne_marke_gleiche_ausgabe_keine_zeile(welt):
    # Beispiel 3
    w = welt
    ticket_setzen(w)                                           # keine Projekt-Marke
    klon = probe_klon(w)
    mit = lauf(w, klon, "landen", "42", "--nur-pruefen", "--ohne-projekt")
    ohne = lauf(w, klon, "landen", "42", "--nur-pruefen")
    assert "unrecognized arguments" not in mit.stderr, mit.stderr          # der Schalter muss bekannt sein
    assert "nicht beachtet" not in mit.stdout + mit.stderr
    assert ohne.returncode == 2, ohne.stdout + ohne.stderr     # Ausgangslage: nur der Uebergabe-Mangel
    assert mit.returncode == ohne.returncode, mit.stdout + mit.stderr
    assert mit.stdout == ohne.stdout, (mit.stdout, ohne.stdout)
    assert mit.stderr == ohne.stderr, (mit.stderr, ohne.stderr)


# --- T4 / Beispiel 4 -------------------------------------------------------------------------

def test_t4_ohne_nur_pruefen_abbruch_des_programms_und_nichts_geaendert(welt):
    # Beispiel 4
    w = welt
    ticket_setzen(w, MARKE)
    klon = probe_klon(w)
    refs_vorher, kopf_vorher = refs(w), git(klon, "rev-parse", "HEAD").stdout
    dateien_vorher = sorted(p.name for p in klon.iterdir())
    p = lauf(w, klon, "landen", "42", "--ohne-projekt")
    text = p.stdout + p.stderr
    assert p.returncode == 2, text
    assert "ABBRUCH" in text, text                             # Text des Programms, nicht argparse
    assert "--ohne-projekt" in text and "--nur-pruefen" in text, text
    assert "unrecognized arguments" not in text and "usage:" not in text, text
    s = gh_state(w)
    assert s["prs"] == [] and s["merges"] == []
    assert not [c for c in s["calls"] if c[:2] in (["pr", "create"], ["pr", "comment"], ["issue", "comment"])]
    assert refs(w) == refs_vorher
    assert git(klon, "rev-parse", "HEAD").stdout == kopf_vorher
    assert sorted(p.name for p in klon.iterdir()) == dateien_vorher    # keine Datei angelegt


# --- T5 / Beispiel 5 -------------------------------------------------------------------------

def test_t5a_werkstueck_an_abweichendem_ort_abbruch(welt, monkeypatch, tmp_path):
    # Beispiel 5a
    w = welt
    ticket_setzen(w, MARKE)
    abweichend = tmp_path / "anderswo" / "haupt.worktrees"     # nicht unter _runtime/praxis_lauf/
    klon = probe_klon(w, unter=abweichend)
    p, aufrufe = lauf_gezaehlt(w, klon, "landen", "42", "--nur-pruefen", "--ohne-projekt", monkeypatch=monkeypatch)
    text = p.stdout + p.stderr
    assert p.returncode == 2, text
    assert "ABBRUCH" in text and "Probe-Klon" in text, text
    assert aufrufe == []


def test_t5b_aufruf_ohne_worktrees_dir_aus_dem_steuer_ordner_abbruch(welt, monkeypatch):
    # Beispiel 5b
    w = welt
    ticket_setzen(w, MARKE)
    ordner = _landen.ticket(w)                                 # echter Ticket-Ordner `<wt>/42`, nicht unter praxis_lauf
    aufrufe, vorbereiten = zaehler_fremd_pruefart(monkeypatch)
    env = dict(w["env"], KS_FREMD_ABLAGE=str(w["tmp"] / "ablage"), KS_TICKET_WORKTREES=str(w["wt"]))
    p = im_prozess(SKRIPT, ["landen", "42", "--nur-pruefen", "--ohne-projekt"], cwd=ordner, env=env,
                   vorbereiten=vorbereiten, fakes={w["tmp"] / "fake_gh.py": FAKE_GH})
    text = p.stdout + p.stderr
    assert p.returncode == 2, text
    assert "ABBRUCH" in text and "Probe-Klon" in text, text
    assert aufrufe == []


# --- T6 / Beispiel 6 (Absicherung: gruen auf altem und neuem Stand) --------------------------

def test_t6_ohne_schalter_nimmt_projekt_ticket_den_fremd_weg(welt, tmp_path):
    # Beispiel 6, Teil (i): Einheitentest am Landeziel, vor jeder Formpruefung
    w = welt
    klon = probe_klon(w)
    args = SimpleNamespace(papier=False, worktrees_dir=str(klon.parent), ohne_projekt=False)
    ziel = ts._landeziel(args, "42", klon, {"projekt": PROJEKT}, ks_bau=False)
    assert ziel.rolle == "werkstueck" and ziel.projekt == PROJEKT


def test_t6_ohne_schalter_probelauf_meldet_projekt_datei_fehlt(welt):
    # Beispiel 6, Teil (ii): der Probelauf sammelt alle Maengel, darunter "Projekt-Datei ... fehlt"
    w = welt
    ticket_setzen(w, MARKE)
    klon = probe_klon(w)
    p = lauf(w, klon, "landen", "42", "--nur-pruefen")
    text = p.stdout + p.stderr
    assert p.returncode == 2, text
    assert DATEI_FEHLT in text and "fehlt" in text, text
    assert "nicht beachtet" not in text, text
    p2 = lauf(w, klon, "landen", "42")
    assert p2.returncode == 2, p2.stdout + p2.stderr           # echtes Landen bricht an Formmaengeln, nie gruen


# --- T7 / Beispiel 7 -------------------------------------------------------------------------

@pytest.mark.parametrize("art", ["code", "papier"])
def test_t7_schritt_landen_traegt_ohne_projekt_nach_nur_pruefen(art, tmp_path):
    # Beispiel 7
    klon = tmp_path / "haupt.worktrees" / "3393"
    schritte = pl.schritte_fuer(art, 3393, klon, tmp_path)
    landen = next(s for s in schritte if s.name == "landen")
    argv = list(landen.argv)
    assert "--nur-pruefen" in argv
    assert "--ohne-projekt" in argv, argv
    assert argv.index("--ohne-projekt") == argv.index("--nur-pruefen") + 1, argv   # unmittelbar danach
    if art == "papier":
        assert argv[-2:] == [str(klon.parent), "--papier"]


# --- T8 / Beispiel 9 -------------------------------------------------------------------------

def test_t8_positivfall_probe_klon_unter_praxis_lauf_wird_akzeptiert(welt, monkeypatch):
    # Beispiel 9
    w = welt
    ticket_setzen(w, MARKE)
    assert hasattr(wurzeln, "PRAXIS_LAUF_ORDNER"), "Konstante PRAXIS_LAUF_ORDNER fehlt in scripts/wurzeln.py"
    ordner = wurzeln.PRAXIS_LAUF_ORDNER
    klon = probe_klon(w, unter=w["tmp"] / "_runtime" / ordner / "20261217T000001.000000Z" / "haupt.worktrees")
    assert klon.parent.parent.parent.name == ordner and klon.parent.parent.parent.parent.name == "_runtime"
    p, aufrufe = lauf_gezaehlt(w, klon, "landen", "42", "--nur-pruefen", "--ohne-projekt", monkeypatch=monkeypatch)
    text = p.stdout + p.stderr
    assert NICHT_BEACHTET in text and DATEI_FEHLT not in text and "Uebergabe fehlt" in text, text
    assert p.returncode == 2 and aufrufe == [], text
    # schritte_fuer()/_klon_anlegen() und cmd_landen() lesen dieselbe Konstante: kein Literal mehr im Praxis-Lauf
    quelle = (WURZEL / "scripts" / "praxis_lauf.py").read_text(encoding="utf-8")
    assert '"praxis_lauf"' not in quelle, "praxis_lauf.py nutzt noch das Literal statt wurzeln.PRAXIS_LAUF_ORDNER"
