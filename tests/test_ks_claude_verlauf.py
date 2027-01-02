"""Claude-Verlauf-Umzug (W-KSBAU-8, Etappe 8.8, Ticket #3608).

Nur tmp_path: ein erfundener Projekte-Ordner mit erfundenen Verlaeufen. Kein echter Claude-Ordner, kein Home.
Die echte Aufloesung (KS_CLAUDE_PROJECTS_DIR) wird nur ueber die Umgebung des Kindprozesses auf tmp_path gelenkt.
"""
import json
import os
import subprocess
import sys

import pytest

from scripts.start_hilfe import verborgen_kwargs
from scripts import ks_claude_verlauf as cv

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="die CLI (Vorgabe aus der Umgebung, Exit-Codes, --ja-echt) laeuft als echter Kindprozess",
    zustaendig="ticket-3608",
)

REPO = os.path.dirname(os.path.dirname(os.path.abspath(cv.__file__)))
SKRIPT = os.path.join(REPO, "scripts", "ks_claude_verlauf.py")
ALT = r"D:\sys\alt\Bau_System"          # erfundener alter Ort (kein Werkstatt-Pfad)
NEU = r"E:\sys\neu\Bau_System"


def lauf(*args, env=None):
    umgebung = {k: v for k, v in os.environ.items() if k not in ("KS_CLAUDE_PROJECTS_DIR", "CLAUDE_CONFIG_DIR")}
    umgebung.update(env or {})
    return subprocess.run([sys.executable, SKRIPT, *map(str, args)], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=umgebung, **verborgen_kwargs())


def _baum(ordner):
    erg = {}
    for w, _d, fs in os.walk(ordner):
        for f in fs:
            p = os.path.join(w, f)
            with open(p, "rb") as h:
                erg[os.path.relpath(p, ordner)] = h.read()
    return erg


@pytest.fixture
def projekte(tmp_path):
    p = tmp_path / "projekte"
    for name, dateien in {
        cv.kodiere(ALT): {"a.jsonl": b'{"cwd": "alt"}\n'},
        cv.kodiere(ALT + r".worktrees\3608"): {"s1.jsonl": b"eins\n", "unter/s2.jsonl": b"zwei\n"},
        cv.kodiere(ALT + r".worktrees\3608\_runtime\x"): {"s3.jsonl": b"drei\n"},
        "C--fremdes-Projekt": {"f.jsonl": b"fremd\n"},
        cv.kodiere(ALT) + "2": {"g.jsonl": b"nur aehnlicher Name\n"},        # kein Wort-Rand: nie erfasst
    }.items():
        for rel, inhalt in dateien.items():
            f = p / name / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(inhalt)
    (p / "lose_datei.txt").write_text("keine Ordner", encoding="utf-8")
    return p


# --- Ordnername-Kodierung alt -> neu ---------------------------------------------------

def test_kodierung_jedes_nicht_alphanumerische_zeichen_wird_bindestrich():
    assert cv.kodiere(r"D:\proj\x\77\_rt\w9-1\e\alt") == "D--proj-x-77--rt-w9-1-e-alt"
    assert cv.kodiere("D:/a b/Sys.dach") == "D--a-b-Sys-dach"


def test_neuer_name_ersetzt_nur_den_praefix_mit_wortrand():
    a, n = cv.kodiere(ALT), cv.kodiere(NEU)
    assert cv.neuer_name(a, a, n) == n
    assert cv.neuer_name(a + "-worktrees-3608", a, n) == n + "-worktrees-3608"
    assert cv.neuer_name(a.upper() + "-x", a, n) == n + "-x"          # Windows: gross/klein gleich, Rest bleibt
    assert cv.neuer_name(a + "2", a, n) is None                         # kein Wortrand
    assert cv.neuer_name("C--fremdes-Projekt", a, n) is None


def test_pruefen_listet_alt_nach_neu_mit_zahl_und_schreibt_nichts(projekte, tmp_path):
    vorher = _baum(projekte)
    ordner_vorher = sorted(os.listdir(projekte))
    p = lauf("pruefen", "--alt-ort", ALT, "--neu-ort", NEU, "--projekte", projekte, "--json")
    assert p.returncode == 0, p.stderr
    erg = json.loads(p.stdout)
    assert erg["zahl"] == 3 and erg["ziel_schon_vorhanden"] == 0
    paare = {e["alt"]: e["neu"] for e in erg["eintraege"]}
    assert paare[cv.kodiere(ALT)] == cv.kodiere(NEU)
    assert paare[cv.kodiere(ALT + r".worktrees\3608")] == cv.kodiere(NEU + r".worktrees\3608")
    assert "C--fremdes-Projekt" not in paare and cv.kodiere(ALT) + "2" not in paare
    assert sorted(os.listdir(projekte)) == ordner_vorher and _baum(projekte) == vorher


# --- Kopie statt Verschieben; Quelle unveraendert --------------------------------------------------

def test_kopieren_legt_neue_ordner_an_und_laesst_die_quelle_byte_gleich(projekte):
    vorher = _baum(projekte)
    p = lauf("kopieren", "--alt-ort", ALT, "--neu-ort", NEU, "--projekte", projekte, "--json")
    assert p.returncode == 0, p.stderr
    erg = json.loads(p.stdout)
    assert erg["kopiert"] == 3
    nachher = _baum(projekte)
    for rel, inhalt in vorher.items():
        assert nachher[rel] == inhalt                                   # nichts verschoben, nichts veraendert
    neu = projekte / cv.kodiere(NEU + r".worktrees\3608")
    assert (neu / "s1.jsonl").read_bytes() == b"eins\n" and (neu / "unter" / "s2.jsonl").read_bytes() == b"zwei\n"
    assert not any(n.endswith(cv.ZWISCHEN_ENDUNG) for n in os.listdir(projekte))     # kein Zwischen-Rest


def test_zweiter_lauf_ueberschreibt_nichts_und_meldet_laut(projekte):
    args = ["kopieren", "--alt-ort", ALT, "--neu-ort", NEU, "--projekte", projekte]
    assert lauf(*args).returncode == 0
    ziel = projekte / cv.kodiere(NEU + r".worktrees\3608") / "s1.jsonl"
    ziel.write_bytes(b"inzwischen weitergeschrieben\n")                 # Hans arbeitet im neuen Ort weiter
    p = lauf(*args)
    assert p.returncode == 1                                            # laut: nicht alles kopiert
    assert "NICHT ueberschrieben" in p.stdout
    assert ziel.read_bytes() == b"inzwischen weitergeschrieben\n"      # das vorhandene Ziel blieb


def test_vorhandenes_ziel_wird_nur_beim_betroffenen_ordner_uebersprungen(projekte):
    (projekte / cv.kodiere(NEU)).mkdir()
    (projekte / cv.kodiere(NEU) / "x.jsonl").write_bytes(b"schon da\n")
    p = lauf("kopieren", "--alt-ort", ALT, "--neu-ort", NEU, "--projekte", projekte, "--json")
    erg = json.loads(p.stdout)
    assert p.returncode == 1 and erg["kopiert"] == 2 and erg["ziel_schon_vorhanden"] == 1
    assert not (projekte / cv.kodiere(NEU) / "a.jsonl").exists()


def test_rest_einer_fruehen_kopie_wird_nie_angefasst(projekte):
    rest = projekte / (cv.kodiere(NEU) + cv.ZWISCHEN_ENDUNG)
    rest.mkdir()
    (rest / "halb.jsonl").write_bytes(b"halb\n")
    p = lauf("kopieren", "--alt-ort", ALT, "--neu-ort", NEU, "--projekte", projekte)
    assert p.returncode == 1 and "von Hand pruefen" in p.stdout
    assert (rest / "halb.jsonl").read_bytes() == b"halb\n"


# --- nie ausserhalb des Projekte-Ordners schreiben ---------------------------------------------------

@pytest.mark.parametrize("name", ["../aussen", "..", "a/b", "", "."])
def test_ziel_ausserhalb_des_projekte_ordners_wird_verweigert(projekte, name):
    with pytest.raises(cv.VerlaufFehler):
        cv._direkt_unter(str(projekte), name)


def test_kopieren_veraendert_ausser_dem_projekte_ordner_nichts(projekte, tmp_path):
    vorher = sorted(os.listdir(tmp_path))
    assert lauf("kopieren", "--alt-ort", ALT, "--neu-ort", NEU, "--projekte", projekte).returncode == 0
    assert sorted(os.listdir(tmp_path)) == vorher                      # kein Nachbar-Ordner neben `projekte`


def test_neuer_ort_im_alten_ort_wird_abgelehnt(projekte):
    p = lauf("kopieren", "--alt-ort", ALT, "--neu-ort", ALT + r"\neu", "--projekte", projekte)
    assert p.returncode == 2 and "nicht eindeutig" in p.stderr


def test_gleicher_ort_und_fehlender_projekte_ordner_brechen_laut_ab(projekte, tmp_path):
    assert lauf("pruefen", "--alt-ort", ALT, "--neu-ort", ALT, "--projekte", projekte).returncode == 2
    p = lauf("pruefen", "--alt-ort", ALT, "--neu-ort", NEU, "--projekte", tmp_path / "gibt_es_nicht")
    assert p.returncode == 2 and "nicht vorhanden" in p.stderr


# --- echter Projekte-Ordner nur mit --ja-echt ---------------------------------------------------------

def test_kopieren_am_echten_projekte_ordner_ohne_ja_echt_verweigert(projekte):
    env = {"KS_CLAUDE_PROJECTS_DIR": str(projekte)}
    vorher = sorted(os.listdir(projekte))
    for zusatz in ([], ["--projekte", str(projekte)]):                  # Vorgabe und ausdruecklich genannt: beides echt
        p = lauf("kopieren", "--alt-ort", ALT, "--neu-ort", NEU, *zusatz, env=env)
        assert p.returncode == 2 and "--ja-echt" in p.stderr
    assert sorted(os.listdir(projekte)) == vorher                       # nichts geschrieben
    assert lauf("kopieren", "--alt-ort", ALT, "--neu-ort", NEU, "--ja-echt", env=env).returncode == 0
    assert (projekte / cv.kodiere(NEU)).is_dir()


def test_vorgabe_folgt_claude_config_dir_und_pruefen_braucht_kein_ja_echt(tmp_path):
    cfg = tmp_path / "cfg"
    (cfg / "projects" / cv.kodiere(ALT)).mkdir(parents=True)
    p = lauf("pruefen", "--alt-ort", ALT, "--neu-ort", NEU, "--json", env={"CLAUDE_CONFIG_DIR": str(cfg)})
    assert p.returncode == 0 and json.loads(p.stdout)["zahl"] == 1
    assert os.path.normcase(json.loads(p.stdout)["projekte"]) == os.path.normcase(os.path.normpath(str(cfg / "projects")))
