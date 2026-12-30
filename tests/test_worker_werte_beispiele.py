"""Beispiele zur Abnahme 1 bis 5 aus Plan U1 (eigene Werte beim Lesen, Ticket #6075).

Vor dem Bau geschrieben, nicht vom Bauer. Nur Kunstwerte, nur tmp_path; der echte Hauptordner
und die echte Rechner-Ablage werden nie gelesen. `worker_werte.py` laeuft als Kopie, weil die
Namensliste `config/worker_werte.json` "neben dem Skript" liegt und die ausgelieferte leer ist.
V1-Abweichung: der Befehl laeuft als echter Prozess, damit keine `main`-Signatur vorausgesetzt ist.
`rel` zaehlt relativ zu `docs/worker/`.
"""
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import ablage_zustand
import programm_liste as pl
import worker_automationen as wau
import worker_neuerungen as wn
from _ks_freigabe_hilfe import quell_doppel, umgebung
from scripts import ks_ort_abgleich as oa
from scripts.start_hilfe import verborgen_kwargs

REPO = Path(__file__).resolve().parents[1]
SKRIPT = REPO / "scripts/worker_werte.py"
VORLAGEN = REPO / "tests/fixtures/worker_vorlagen/docs/worker"
RECHNER = "worker_werte_rechner.json"

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Der Befehl `worker_werte.py` laeuft als Prozess, der Gleichlauf braucht echte git-Repos "
                         "und die Einrichtung ist PowerShell gegen eine Test-Wurzel.",
    zustaendig="Ticket #6075")


@pytest.fixture
def welt(tmp_path, monkeypatch):
    """Werkstatt, Werkzeug-Kopie und Rechner-Ablage, alles unter tmp_path."""
    for name in ("KS_AUFTRAG_ORT", "KS_MAIN_ROOT", "MAIN_ROOT"):
        monkeypatch.delenv(name, raising=False)
    w = SimpleNamespace(werkstatt=tmp_path / "werkstatt", werkzeug=tmp_path / "werkzeug",
                        ablage=tmp_path / "ablage_zustand")     # erlaubter Ablage-Ordner der conftest
    (w.werkstatt / "docs/worker").mkdir(parents=True)
    w.ablage.mkdir()
    monkeypatch.setenv("KS_SYSTEM_ORT", str(tmp_path))
    monkeypatch.setenv("REPO_ROOT", str(w.werkstatt))
    monkeypatch.setenv("KS_ABLAGE_ORDNER", str(w.ablage))
    w.rechner = Path(ablage_zustand.pfad(RECHNER))
    assert w.rechner.parent == w.ablage, "Rechner-Datei nicht nach tmp_path umgelenkt"
    return w


def schreibe(pfad, inhalt):
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_bytes(inhalt if isinstance(inhalt, bytes) else inhalt.encode("utf-8"))


def vorlage(welt, name, text):
    schreibe(welt.werkstatt / "docs/worker" / name, text)


def namen(ort, **vorgaben):
    schreibe(ort / "config/worker_werte.json", json.dumps(
        {"version": 1, "werte": {n: {"zweck": "Probe", "vorgabe": v} for n, v in vorgaben.items()}}))


def werte(datei, **eintraege):
    schreibe(datei, json.dumps({"version": 1, "werte": eintraege}, ensure_ascii=False))


def werkzeug(welt, **vorgaben):
    assert SKRIPT.is_file(), "Verhalten fehlt: scripts/worker_werte.py setzt noch keine Werte ein"
    ziel = welt.werkzeug / "scripts/worker_werte.py"
    ziel.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(SKRIPT, ziel)
    namen(welt.werkzeug, **vorgaben)
    return ziel


def befehl(skript, *args):
    env = dict(os.environ, PYTHONPATH=os.pathsep.join((str(REPO / "scripts"), str(REPO))))
    # 60 s: grosszuegig, ein Haenger endet rot (H6).
    return subprocess.run([sys.executable, "-B", str(skript), *map(str, args)], env=env, capture_output=True,
                          stdin=subprocess.DEVNULL, timeout=60, **verborgen_kwargs())


def modul(skript):
    spec = importlib.util.spec_from_file_location("worker_werte_beispiel", skript)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def ausgabe(lauf):
    return (lauf.stdout + lauf.stderr).decode("utf-8", errors="replace")


# Rueckverfolgung: Plan U1, Beispiel 1 | "ist das Ergebnis Zeichen fuer Zeichen der urspruengliche Text"
def test_beispiel_1_byte_gleich(welt, tmp_path):
    skript = werkzeug(welt, EIGENTUEMER_NAME=None, TICKET_REPO=None, BERICHT_TICKET=None)
    eigene = {"EIGENTUEMER_NAME": "Erika Beispiel-Müller $x", "TICKET_REPO": "team/tickets",
              "BERICHT_TICKET": "4711"}
    werte(welt.rechner, **eigene)
    faelle = {
        "lf.md": "Grüße an {E}\nRepo {T} · Ticket #{B}\n$HOME ${{x}} @@ -1 +1 @@\n",
        "crlf.md": "Grüße an {E}\r\nRepo {T}\r\nTicket #{B}\r\n",
        "gemischt.md": "a {E}\r\nb {T}\nc {B}",        # ohne Schluss-Umbruch
    }
    mod = modul(skript)
    for name, form in faelle.items():
        ursprung = form.format(E=eigene["EIGENTUEMER_NAME"], T=eigene["TICKET_REPO"], B=eigene["BERICHT_TICKET"])
        vorlage(welt, name, form.format(E="@@{EIGENTUEMER_NAME}", T="@@{TICKET_REPO}", B="@@{BERICHT_TICKET}"))
        lauf = befehl(skript, "ausgeben", name)
        assert lauf.returncode == 0, ausgabe(lauf)
        assert lauf.stdout == ursprung.encode("utf-8"), name
        ziel = tmp_path / ("fertig-" + name)
        lauf = befehl(skript, "ausgeben", name, "--ziel", ziel)
        assert lauf.returncode == 0, ausgabe(lauf)
        assert ziel.read_bytes() == ursprung.encode("utf-8"), name
        assert mod.lesen(name) == ursprung, name


# Rueckverfolgung: Plan U1, Beispiel 2 | "nennt beide Namen und die Datei zum Eintragen"
def test_beispiel_2_fehlende_werte(welt, tmp_path):
    skript = werkzeug(welt, NAME_DA=None, NAME_FEHLT=None, NAME_LEER=None)
    werte(welt.rechner, NAME_DA="Erika Beispiel", NAME_LEER="")
    vorlage(welt, "drei.md", "a @@{NAME_DA}\nb @@{NAME_FEHLT}\nc @@{NAME_LEER}\n")
    ziel = tmp_path / "fertig.md"
    for args in (("ausgeben", "drei.md"), ("ausgeben", "drei.md", "--ziel", ziel)):
        lauf = befehl(skript, *args)
        meldung = ausgabe(lauf).replace("\\\\", "/").replace("\\", "/")
        assert lauf.returncode != 0, meldung
        assert "NAME_FEHLT" in meldung and "NAME_LEER" in meldung, meldung
        assert str(welt.rechner).replace("\\", "/") in meldung, meldung
        assert lauf.stdout == b"", lauf.stdout
        assert not ziel.exists()
    mod = modul(skript)
    with pytest.raises(Exception) as fehler:
        mod.lesen("drei.md")
    assert type(fehler.value).__name__ == "WorkerFehler", fehler.value
    meldung = str(fehler.value).replace("\\\\", "/").replace("\\", "/")
    assert "NAME_FEHLT" in meldung and "NAME_LEER" in meldung, meldung
    assert str(welt.rechner).replace("\\", "/") in meldung, meldung


def _neuerungen(welt, neben, monkeypatch):
    for ort, marke in ((neben, "NEBEN"), (welt.werkstatt, "WERKSTATT")):
        schreibe(ort / "docs/worker/programm_quellen.json", json.dumps({"probe": {"grund": marke}}))
    gesehen = []
    with monkeypatch.context() as m:
        # Prozess- und Netz-Grenzen; die Orts-Wahl in main/sammeln bleibt echt.
        m.setattr(wn, "__file__", str(neben / "scripts/worker_neuerungen.py"))
        m.setattr(pl, "Befehle", lambda root: SimpleNamespace(root=root))
        m.setattr(pl, "Register", lambda: None)
        m.setattr(pl, "inventar", lambda *a, **kw: {"programme": [], "warnungen": []})
        m.setattr(pl, "quellen_aufloesen", lambda inv, register, zuordnung=None: gesehen.append(zuordnung))
        m.setattr(pl, "installiert_lesen", lambda *a, **kw: None)
        m.setattr(pl, "werkzeugnamen_zuordnen", lambda *a, **kw: None)
        m.setattr(wn, "Quellen", lambda *a, **kw: None)
        m.setattr(wn, "verarbeite", lambda *a, **kw: {})
        assert wn.main(["--nur-pruefen"]) == 0
    return gesehen[0]["probe"]["grund"]


def _einrichtung(welt, tmp_path):
    neben = quell_doppel(tmp_path)                       # Ordner neben dem Programm, hier liegt auch die Kopie
    for datei in [*(REPO / "scripts/freigabe").iterdir()]:
        if datei.is_file():
            shutil.copyfile(datei, neben / "scripts/freigabe" / datei.name)
    for rel in ("scripts/absender_vormerkung.py", "scripts/worker_werte.py", "config/worker_werte.json"):
        if (REPO / rel).is_file():
            schreibe(neben / rel, (REPO / rel).read_bytes())
    rolle = "docs/worker/bots/ks-review.SOUL.md"
    schreibe(neben / rolle, "Rolle NEBEN\r\n")
    schreibe(welt.werkstatt / rolle, "Rolle WERKSTATT für Erika Beispiel\r\n")
    element = tmp_path / "pruefung.ps1"
    element.write_text("function Test-IstAdministrator { return $true }\n"
                       "function Get-Computerschutz { return 'unbekannt' }", encoding="ascii")
    env = umgebung()
    env["PYTHONPATH"] = os.pathsep.join((str(REPO / "scripts"), str(REPO)))
    exe = Path(os.environ["SYSTEMROOT"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    ziel = tmp_path / "test-wurzel"                      # Test-Wurzel: keine Konten, Aufgaben, ACL
    lauf = subprocess.run(
        [str(exe), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File",
         str(neben / "scripts/freigabe/einrichten_freigabe.ps1"), "-Wurzel", str(ziel),
         "-PruefElement", str(element), "-Python", sys.executable],
        env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=120, **verborgen_kwargs())
    assert lauf.returncode == 0, ausgabe(lauf)
    fertig = (ziel / "bot/ks-review.SOUL.md").read_bytes()
    if fertig == (welt.werkstatt / rolle).read_bytes():
        return "WERKSTATT"
    return fertig.decode("utf-8", errors="replace").strip()


def _cockpit(welt, neben, monkeypatch):
    for ort, marke in ((neben, "NEBEN"), (welt.werkstatt, "WERKSTATT")):
        schreibe(ort / "docs/worker/zeitplan.json", json.dumps({"routinen": [{"routine": marke}]}))
        schreibe(ort / "docs/worker/routinen_ausserhalb.json", json.dumps([{"id": marke}]))
    spec = importlib.util.spec_from_file_location("cockpit_pruefen_beispiel", REPO / "tools/cockpit/pruefen_e15.py")
    pruefer = importlib.util.module_from_spec(spec)
    with monkeypatch.context() as m:
        m.setattr(sys, "path", list(sys.path))           # das Modul traegt beim Laden selbst ein (H4)
        spec.loader.exec_module(pruefer)
        m.setattr(pruefer, "ROOT", neben)
        m.setattr(wau, "wecker_lesen", lambda *a, **kw: [])     # Orca-Grenze
        routinen = sorted(pruefer.routine_namen())
        bestand = pruefer.Probe.__new__(pruefer.Probe).routinen_bestand()
    # Beide Lesewege einzeln: ein leerer Weg darf nicht im anderen verschwinden.
    return "+".join(routinen), "+".join(bestand["ausserhalb"])


def _ortsabgleich(welt, neben, tmp_path, monkeypatch):
    for ort, marke in ((neben, "NEBEN"), (welt.werkstatt, "WERKSTATT")):
        for datei in [*VORLAGEN.glob("*.task.xml"), VORLAGEN / "zeitplan.json"]:
            text = datei.read_text(encoding="utf-8")
            if datei.name == "zeitplan.json":
                text = text.replace("{", '{"marke": "MARKE-%s",' % marke, 1)
            else:
                text += "<!-- MARKE-%s -->\n" % marke
            schreibe(ort / "docs/worker" / datei.name, text)
    for rel in (oa.PROM_REGELN_REL, "scripts/codex_haken_einrichten.py", "utils.py"):
        schreibe(neben / rel, (REPO / rel).read_bytes())
    ort, ziel, codex = tmp_path / "ort", tmp_path / "abgleich", tmp_path / "codex.json"
    (ort / "Bau_System").mkdir(parents=True)
    schreibe(codex, '{"hooks": {}}')
    with monkeypatch.context() as m:
        m.setattr(oa, "__file__", str(neben / "scripts/ks_ort_abgleich.py"))
        assert oa.main(["erzeugen", "--ort", str(ort), "--ziel", str(ziel), "--codex-datei", str(codex),
                        "--alt-ort", str(tmp_path / "alt"), "--json"]) == 0
    # Je Datei die Marken: eine fehlende oder markenlose Datei faellt einzeln auf.
    return {d.name: "+".join(sorted(set(re.findall(r"MARKE-(NEBEN|WERKSTATT)", d.read_text(encoding="utf-8")))))
            for d in (ziel / "aufgaben").iterdir()}


# Rueckverfolgung: Plan U1, Beispiel 3 | "benutzt jedes der vier die Fassung aus der Werkstatt"
def test_beispiel_3_werkstatt_fassung(welt, tmp_path, monkeypatch):
    # Code-Ort ist ein Ticket-Ordner ohne KS_AUFTRAG_ORT.
    neben = tmp_path / "Bau_System.worktrees" / "7"
    neuerungen = _neuerungen(welt, neben, monkeypatch)
    einrichtung = _einrichtung(welt, tmp_path)
    routinen, bestand = _cockpit(welt, neben, monkeypatch)
    aufgaben = _ortsabgleich(welt, neben, tmp_path, monkeypatch)
    gelesen = {"neuerungen": neuerungen, "einrichtung": einrichtung, "cockpit_routinen": routinen,
               "cockpit_bestand": bestand}
    vorlagen = [d.name for d in VORLAGEN.glob("*.task.xml")]
    assert vorlagen, "keine Vorlagen im Testmaterial"
    gelesen["orts_abgleich"] = aufgaben
    soll = dict.fromkeys(gelesen, "WERKSTATT")
    soll["orts_abgleich"] = dict.fromkeys([*vorlagen, "zeitplan.json"], "WERKSTATT")
    assert gelesen == soll


def git(repo, *args):
    # 60 s: grosszuegig, ein Haenger endet rot (H6).
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                    "-c", "core.autocrlf=false", *args], check=True, stdin=subprocess.DEVNULL,
                   capture_output=True, timeout=60, **verborgen_kwargs())


# Rueckverfolgung: Plan U1, Beispiel 4 | "nennt die Pruefung Datei und Zeile und ist rot"
def test_beispiel_4_gleichlauf(welt, tmp_path):
    skript = werkzeug(welt)
    rel = "docs/worker/auftrag_probe.md"
    muster, leer, datei = tmp_path / "muster", tmp_path / "leer", tmp_path / "werte.json"
    werte(datei, EIGENTUEMER_NAME="Erika Beispiel")
    for repo in (muster, leer, welt.werkstatt):
        repo.mkdir(exist_ok=True)
        git(repo, "init", "-q")
    schreibe(welt.werkstatt / rel, "Kopf\nzwei\ndrei\nBericht an Erika Beispiel.\nEnde\n")
    git(welt.werkstatt, "add", rel)
    git(welt.werkstatt, "commit", "-q", "-m", "stand")
    for repo in (muster, leer):
        namen(repo, EIGENTUEMER_NAME=None)
        git(repo, "add", "config/worker_werte.json")

    def gleichlauf(repo):
        return befehl(skript, "gleichlauf", "--werkstatt", welt.werkstatt, "--muster", repo,
                      "--werte", datei, "--stand", "HEAD")

    schreibe(muster / rel, "Kopf\nzwei\ndrei\nBericht an @@{EIGENTUEMER_NAME}.\nEnde\n")
    git(muster, "add", rel)
    gleich = gleichlauf(muster)
    assert gleich.returncode == 0, ausgabe(gleich)
    schreibe(muster / rel, "Kopf\nzwei\ndrei\nBericht an @@{EIGENTUEMER_NAME}!\nEnde\n")
    git(muster, "add", rel)
    ab = gleichlauf(muster)
    assert ab.returncode == 1, ausgabe(ab)
    assert re.search(r"auftrag_probe\.md\D{0,40}?(?<!\d)4(?!\d)", ausgabe(ab)), ausgabe(ab)
    ohne = gleichlauf(leer)
    assert ohne.returncode == 2, ausgabe(ohne)
    assert "nichts verglichen" in ausgabe(ohne), ausgabe(ohne)


# Rueckverfolgung: Plan U1, Beispiel 5 | "laeuft alles wie heute"
def test_beispiel_5_ohne_wertedatei(welt):
    skript = werkzeug(welt, ZEITZONE="Etc/Beispiel")
    ohne = "Grüße\r\n$HOME @@ -1 +1 @@ {KS_SYSTEM_ORT} <Hauptordner>\n"
    vorlage(welt, "ohne.md", ohne)
    vorlage(welt, "mit.md", "Zeitzone @@{ZEITZONE}\n")
    assert not welt.rechner.exists()
    mod = modul(skript)
    for name, soll in (("ohne.md", ohne), ("mit.md", "Zeitzone Etc/Beispiel\n")):
        lauf = befehl(skript, "ausgeben", name)
        assert lauf.returncode == 0, ausgabe(lauf)
        assert lauf.stdout == soll.encode("utf-8"), name
        assert mod.lesen(name) == soll, name
    assert not welt.rechner.exists()
