"""Beispiele zur Abnahme 1 bis 4 aus Plan U6 (Texte aus dem Werkzeug-Ort, Ticket #6075).

Vor dem Bau geschrieben, nicht vom Bauer. Nur Kunstwerte, nur tmp_path; echter Hauptordner,
echte Rechner-Ablage, Netz und Modell werden nie beruehrt. Code-Ordner (`scripts`, `config`,
`tools/cockpit`) laufen als Kopie in einem Wegwerf-Klon `ks-bau/_haupt` und als eigener Prozess,
weil "das Repo des laufenden Skripts" der Werkzeug-Ort ist. Nach aussen festgelegt ist nur
`text_ort` in `worker_werte_rechner.json`; `text_wurzel` wird nicht gerufen.
`kalter-stern` ist hier `werkstatt`, `ks-bau` ist `werkzeug`.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import ablage_zustand
from scripts.start_hilfe import verborgen_kwargs
from test_worker_start import SKRIPT_AUS

REPO = Path(__file__).resolve().parents[1]
VORLAGEN = REPO / "tests/fixtures/worker_vorlagen/docs/worker"
RECHNER = "worker_werte_rechner.json"

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Der Werkzeug-Ort ist das Repo des laufenden Skripts: Code-Kopie, Prozess und echte "
                         "git-Repos mit origin.",
    zustaendig="Ticket #6075")

# Laeuft im Wegwerf-Klon. Ersetzt sind nur Skript-Lauf, GitHub, Wecker, Windows-Aufgaben und Netz;
# Orts-Wahl, git und Ablage (nach KS_ABLAGE_ORDNER) bleiben echt.
TREIBER = '''
import importlib.util, json, sys
from pathlib import Path

kopie = Path(sys.argv[1])
sys.path[:0] = [str(kopie / "scripts"), str(kopie)]
modus, routinen, ergebnis = sys.argv[2], sys.argv[3:], json.loads(Path("ergebnis.json").read_text("utf-8"))
import worker_start as ws


def starten(routine):
    skripte, texte, ausgabe = [], [], []

    class Aussen(ws.Aussen):
        def festes_skript(self, pfad, nur_pruefen, **kw):
            skripte.append(Path(pfad).name)
            return dict(ergebnis, routine=routine)

        def bericht_ablegen(self, routine, art, body, *args, **kw):
            texte.append(body)
            return super().bericht_ablegen(routine, art, body, *args, **kw)

        def gh_schreiben(self, *args):
            raise AssertionError("kein GitHub")

        def ticket_kommentieren(self, nr, text):
            raise AssertionError("kein GitHub")

    werkstatt = ws._repo()
    rc = ws.starten(routine, main_root=str(werkstatt), aussen=Aussen(werkstatt), ausgabe=ausgabe.append)
    return dict(rc=rc, skripte=skripte, text="\\n".join(ausgabe + texte))


def listen():
    import routinen_karte as rk
    import worker_automationen as wau
    import worker_newsfeed as wn
    import worker_tafel as wt

    gelesen = {"zeitplan": [r["routine"] for r in wt.zeitplan_lesen()["routinen"]]}
    wau.wecker_lesen = lambda *a, **kw: []
    spec = importlib.util.spec_from_file_location("pruefen_e15_beispiel", kopie / "tools/cockpit/pruefen_e15.py")
    pruefer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pruefer)
    gelesen["cockpit_zeitplan"] = sorted(pruefer.routine_namen())
    gelesen["cockpit_ausserhalb"] = pruefer.Probe.__new__(pruefer.Probe).routinen_bestand()["ausserhalb"]
    rk.windows_liste_lesen = lambda: {}
    gelesen["karte_ausserhalb"] = [r["id"] for r in rk.routinen_lesen()["routinen"] or []]

    def lauf(repos, quellen, *args):
        gelesen.update(newsfeed_repos=repos["marke"], newsfeed_quellen=quellen["marke"])
        return {"repos": [], "kandidaten": [], "fehler": []}

    wn.lauf = lauf
    assert wn.main(["--json"]) == 0
    return gelesen


antwort = listen() if modus == "listen" else [starten(r) for r in routinen]
print("\\n" + json.dumps(antwort))
'''


def schreibe(pfad, inhalt):
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_bytes(inhalt if isinstance(inhalt, bytes) else inhalt.encode("utf-8"))


def git(repo, *args):
    # 60 s: grosszuegig, ein Haenger endet rot (H6).
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                    "-c", "core.autocrlf=false", *args], check=True, stdin=subprocess.DEVNULL,
                   capture_output=True, timeout=60, **verborgen_kwargs())


def anleitung(routine, marke, zusatz=""):
    return ("---\nroutine: %s\nskript: scripts/probe_%s.py\nmodell: nein\nworker_ticket: 1963\n---\n"
            "Lies die Ausgabe und schreibe den Bericht.\n%s" % (routine, marke, zusatz))


def lege_ab(ort, marke, anleitungen):
    """Anleitungen, Vorlagen, Zeitplan und die drei Listen einer Fassung; jede traegt ihre Marke."""
    docs = ort / "docs/worker"
    for routine, text in anleitungen.items():
        schreibe(docs / (routine + ".md"), text)
    for datei in VORLAGEN.glob("*.task.xml"):
        schreibe(docs / datei.name, datei.read_bytes())
    plan = json.loads((VORLAGEN / "zeitplan.json").read_text(encoding="utf-8"))
    plan["routinen"][0]["routine"] = "plan-" + marke
    plan["routinen"] = plan["routinen"][:1]
    plan["marke"] = "MARKE-" + marke
    schreibe(docs / "zeitplan.json", json.dumps(plan, ensure_ascii=False))
    schreibe(docs / "routinen_ausserhalb.json", json.dumps([dict(
        id="liste-" + marke, welt="claude-desktop", name="Probe", takt_text="nie", zweck="Probe",
        ticket="offen", warum_ausserhalb="Probe", lesen="ks-probe-worker")]))
    for name in ("newsfeed.repos.json", "newsfeed.quellen.json"):
        schreibe(docs / name, json.dumps({"marke": marke}))


def repo_mit_origin(bare, ziel):
    bare.mkdir(parents=True)
    git(bare, "init", "-q", "--bare", "-b", "main")
    ziel.mkdir(parents=True, exist_ok=True)
    git(ziel, "init", "-q", "-b", "main")
    git(ziel, "remote", "add", "origin", str(bare))


def landen(repo):
    git(repo, "add", "docs")
    git(repo, "commit", "-q", "-m", "stand")
    git(repo, "push", "-q", "origin", "main")


@pytest.fixture(scope="module")
def code_ort(tmp_path_factory):
    """Die Code-Kopie einmal je Datei (mehrere hundert Dateien); die git-Repos sind je Test neu."""
    ort = tmp_path_factory.mktemp("ort")
    werkzeug = ort / "ks-bau/_haupt"
    ohne_cache = shutil.ignore_patterns("__pycache__")
    for ordner in ("scripts", "config", "tools/cockpit"):
        shutil.copytree(REPO / ordner, werkzeug / ordner, ignore=ohne_cache)
    for rel in ("utils.py", "tools/monitoring/prometheus/ks_gruppen.rules.yml"):
        schreibe(werkzeug / rel, (REPO / rel).read_bytes())
    for marke in ("werkstatt", "alt", "neu"):
        schreibe(werkzeug / "scripts" / ("probe_%s.py" % marke), "# Kunstskript\n")
    (werkzeug / "agents").mkdir()                    # zweites Wurzel-Merkmal neben scripts/
    (ort / "Bau_System").mkdir()
    return ort


@pytest.fixture
def welt(code_ort, tmp_path, monkeypatch):
    """Werkstatt und Werkzeug-Klon mit eigenem origin, Rechner-Ablage unter tmp_path."""
    for name in ("KS_AUFTRAG_ORT", "KS_MAIN_ROOT", "MAIN_ROOT", "REPO_ROOT"):
        monkeypatch.delenv(name, raising=False)
    ort = code_ort
    w = SimpleNamespace(ort=ort, werkstatt=tmp_path / "werkstatt", werkzeug=ort / "ks-bau/_haupt",
                        ablage=tmp_path / "ablage_zustand",      # erlaubter Ablage-Ordner der conftest
                        tmp=tmp_path)
    for rel in (".git", "docs"):          # Rest des vorigen Tests beiseite, nichts wird geloescht
        if (w.werkzeug / rel).exists():
            (w.werkzeug / rel).rename(tmp_path / ("vorher" + rel.strip(".")))
    schreibe(w.werkzeug / "config/worker_werte.json", (REPO / "config/worker_werte.json").read_bytes())
    w.ablage.mkdir(exist_ok=True)
    monkeypatch.setenv("KS_SYSTEM_ORT", str(ort))
    monkeypatch.setenv("KS_AUFTRAG_ORT", str(w.werkstatt))
    monkeypatch.setenv("KS_ABLAGE_ORDNER", str(w.ablage))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "lokal"))
    w.rechner = Path(ablage_zustand.pfad(RECHNER))
    assert w.rechner.parent == w.ablage, "Rechner-Datei nicht nach tmp_path umgelenkt"
    return w


def bauen(welt, werkstatt, werkzeug_alt, werkzeug_neu=None):
    """Beide Repos anlegen. `werkzeug_neu` landet nur auf origin: der Klon bleibt aelter."""
    repo_mit_origin(welt.tmp / "kalter-stern.git", welt.werkstatt)
    lege_ab(welt.werkstatt, "werkstatt", werkstatt)
    landen(welt.werkstatt)
    bare = welt.tmp / "ks-bau.git"
    repo_mit_origin(bare, welt.werkzeug)
    lege_ab(welt.werkzeug, "alt", werkzeug_alt)
    landen(welt.werkzeug)
    if werkzeug_neu:
        zweit = welt.tmp / "zweit"
        git(welt.tmp, "clone", "-q", str(bare), str(zweit))
        for routine, text in werkzeug_neu.items():
            schreibe(zweit / "docs/worker" / (routine + ".md"), text)
        landen(zweit)


def schalter(welt, **felder):
    schreibe(welt.rechner, json.dumps(dict({"version": 1, "werte": {}}, **felder)))


def prozess(welt, *argv):
    env = dict(os.environ, PYTHONIOENCODING="utf-8",
               PYTHONPATH=os.pathsep.join((str(welt.werkzeug / "scripts"), str(welt.werkzeug))))
    # 60 s: grosszuegig, ein Haenger endet rot (H6).
    lauf = subprocess.run([sys.executable, "-B", *map(str, argv)], cwd=welt.tmp, env=env, capture_output=True,
                          stdin=subprocess.DEVNULL, timeout=60, **verborgen_kwargs())
    assert lauf.returncode == 0, (lauf.stdout + lauf.stderr).decode("utf-8", errors="replace")
    return lauf.stdout.decode("utf-8")


def treiber(welt, modus, *routinen):
    schreibe(welt.tmp / "treiber.py", TREIBER)
    schreibe(welt.tmp / "ergebnis.json", json.dumps(SKRIPT_AUS))
    aus = prozess(welt, welt.tmp / "treiber.py", welt.werkzeug, modus, *routinen)
    return json.loads(aus.strip().splitlines()[-1])


def abgleich_zeitplan(welt):
    """Kommandozeile des Orts-Abgleichs; Rueckgabe = Marke im erzeugten Zeitplan."""
    ziel, codex = welt.tmp / "abgleich", welt.tmp / "codex.json"
    schreibe(codex, '{"hooks": {}}')
    prozess(welt, welt.werkzeug / "scripts/ks_ort_abgleich.py", "erzeugen", "--ort", welt.ort, "--ziel", ziel,
            "--codex-datei", codex, "--alt-ort", welt.tmp / "alt", "--json")
    return json.loads((ziel / "aufgaben/zeitplan.json").read_text(encoding="utf-8"))["marke"]


# Rueckverfolgung: Plan U6, Beispiel 1 | "mit der neuesten auf GitHub gelandeten Anleitung aus `ks-bau`"
def test_beispiel_1_neueste_anleitung_aus_werkzeug(welt):
    bauen(welt, {"probe": anleitung("probe", "werkstatt")}, {"probe": anleitung("probe", "alt")},
          {"probe": anleitung("probe", "neu")})
    schalter(welt, text_ort="werkzeug")
    assert "probe_alt.py" in (welt.werkzeug / "docs/worker/probe.md").read_text(encoding="utf-8")
    [lauf] = treiber(welt, "starten", "probe")
    # Das Kopf-Feld `skript` verraet, welche Fassung der Starter benutzt hat.
    assert (lauf["rc"], lauf["skripte"]) == (0, ["probe_neu.py"]), lauf["text"]


# Rueckverfolgung: Plan U6, Beispiel 2 | "Zeitplan oder eine der drei Listen ... weiter aus `kalter-stern`"
def test_beispiel_2_zeitplan_und_listen_aus_werkstatt(welt):
    bauen(welt, {"probe": anleitung("probe", "werkstatt")}, {"probe": anleitung("probe", "neu")})
    schalter(welt, text_ort="werkzeug")
    gelesen = treiber(welt, "listen")
    gelesen["orts_abgleich_zeitplan"] = abgleich_zeitplan(welt)
    [lauf] = treiber(welt, "starten", "probe")
    # Gegenprobe im selben Rechner: der Schalter wirkt, die Anleitung kommt aus ks-bau.
    gelesen["anleitung"] = lauf["skripte"]
    assert gelesen == {
        "zeitplan": ["plan-werkstatt"], "cockpit_zeitplan": ["plan-werkstatt"],
        "cockpit_ausserhalb": ["liste-werkstatt"], "karte_ausserhalb": ["liste-werkstatt"],
        "newsfeed_repos": "werkstatt", "newsfeed_quellen": "werkstatt",
        "orts_abgleich_zeitplan": "MARKE-werkstatt", "anleitung": ["probe_neu.py"]}, lauf["text"]


# Rueckverfolgung: Plan U6, Beispiel 3 | "ohne Werte-Datei oder ohne Schalter darin ... wie heute"
def test_beispiel_3_ohne_schalter_wie_heute(welt):
    bauen(welt, {"probe": anleitung("probe", "werkstatt")}, {"probe": anleitung("probe", "alt")},
          {"probe": anleitung("probe", "neu")})
    assert not welt.rechner.exists()
    [ohne_datei] = treiber(welt, "starten", "probe")
    schalter(welt)
    [ohne_feld] = treiber(welt, "starten", "probe")
    for lauf in (ohne_datei, ohne_feld):
        assert (lauf["rc"], lauf["skripte"]) == (0, ["probe_werkstatt.py"]), lauf["text"]


# Rueckverfolgung: Plan U6, Beispiel 4 | "bricht nur diese eine ab und nennt Wert und Datei"
def test_beispiel_4_fehlender_wert_trifft_nur_eine_routine(welt):
    namen = ("probe-eins", "probe-zwei")
    bauen(welt, {n: anleitung(n, "werkstatt") for n in namen},
          {"probe-eins": anleitung("probe-eins", "neu", "Bericht an @@{PROBE_WERT}.\n"),
           "probe-zwei": anleitung("probe-zwei", "neu")})
    schreibe(welt.werkzeug / "config/worker_werte.json", json.dumps(
        {"version": 1, "werte": {"PROBE_WERT": {"zweck": "Probe", "vorgabe": None}}}))
    schalter(welt, text_ort="werkzeug")
    eins, zwei = treiber(welt, "starten", *namen)
    assert eins["rc"] != 0 and eins["skripte"] == [], eins["text"]
    for teil in ("PROBE_WERT", "probe-eins.md", RECHNER):
        assert teil in eins["text"], eins["text"]
    assert (zwei["rc"], zwei["skripte"]) == (0, ["probe_neu.py"]), zwei["text"]
