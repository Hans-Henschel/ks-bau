"""Abgleich-Skript (W-KSBAU-8, Etappen 8.3 bis 8.7, Ticket #3608; Abnahme A11).

Nur tmp_path: zwei Wegwerf-Orte, ein Wegwerf-Repo mit kopierten Vorlagen, eine eingespeiste
Codex-Datei. Kein echtes schtasks, kein Home, kein Werkstatt-Pfad (Export-Regel); die Orte tragen
ein erfundenes Laufwerks-Verhalten durch tmp_path. Der alte Ort ist ein dritter Wegwerf-Ort.
"""
import json
import os
import re
import shutil
import site
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.start_hilfe import verborgen_kwargs
from scripts import ks_aussen_bindungen as ab
from scripts import ks_ort_abgleich as oa
from scripts import ks_ort_git as og
from scripts import orte

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Git-Schicht, Codex-Trockenlauf und die CLI laufen als echte Kindprozesse; Text-Vergleiche allein belegten das Zusammenspiel nicht",
    zustaendig="ticket-3608",
)

REPO = os.path.dirname(os.path.dirname(os.path.abspath(oa.__file__)))
SKRIPT = os.path.join(REPO, "scripts", "ks_ort_abgleich.py")
# Testmaterial (Etappe 5.1b, #3547): Kopie der Werkstatt-Vorlagen docs/worker/*.task.xml + zeitplan.json
# (Kontoname ersetzt); die Vorlagen selbst sind Werkstatt-Papier und fehlen im Export.
VORLAGEN = os.path.join(REPO, "tests", "fixtures", "worker_vorlagen")
_GIT_ID = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]


USERBASE = site.getuserbase()   # vor jedem Umbiegen von APPDATA gemessen


@pytest.fixture(autouse=True)
def _konto_unter_tmp(tmp_path, monkeypatch):
    """Der Trockenlauf ohne `--codex-datei` liest die System-Datei: jeder Test (samt Kindprozessen) bekommt
    ProgramData, Home und APPDATA unter `tmp_path`."""
    for name, teil in (("ProgramData", "programdata"), ("USERPROFILE", "heim"), ("HOME", "heim"),
                       ("APPDATA", "appdata")):
        ordner = tmp_path / "_konto" / teil
        ordner.mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv(name, str(ordner))
    # Windows leitet LocalAppData aus USERPROFILE ab und verlangt den Ordner (SHGetKnownFolderPath).
    (tmp_path / "_konto" / "heim" / "AppData" / "Local").mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("PYTHONUSERBASE", USERBASE)   # Benutzer-Pakete des Kindprozesses bleiben auffindbar
    for rolle in ("AUTHOR", "COMMITTER"):            # ohne Home-.gitconfig braucht git eine Identitaet
        monkeypatch.setenv("GIT_%s_NAME" % rolle, "t")
        monkeypatch.setenv("GIT_%s_EMAIL" % rolle, "t@example.invalid")


# Naechster: test_ohne_vorlagen_bricht_laut_ab setzt bereits importierte Module voraus.
# Nur dieser Test faengt die neue transitive Fremdpaket-Pflicht beim Programmstart.
# V1: Kindprozess noetig, damit bereits geladene Module packaging nicht verdecken.
# Naechster: test_ohne_repo_kommen_vorlagen_vom_auftragsort kennt keinen Text-Schalter.
# Plan U6, Testliste | „je übriger Leser ein Fall in seiner vorhandenen Testdatei“.
def test_text_ort_vorlagen_werkzeug_zeitplan_werkstatt(tmp_path, vorlagen_repo, codex_datei, monkeypatch):
    from test_worker_werte import text_orte
    w = text_orte(tmp_path, monkeypatch)
    shutil.copytree(vorlagen_repo / 'docs', w.werkstatt / 'docs', dirs_exist_ok=True)
    for p in (w.werkstatt / 'docs/worker').glob('*.task.xml'):
        text = p.read_text(encoding='utf-8')
        p.write_text(text + '<!-- ALT -->', encoding='utf-8')
        (w.werkzeug / 'docs/worker' / p.name).write_text(text + '<!-- NEU -->', encoding='utf-8')
    monkeypatch.setattr(oa, '_repo_vorgabe', lambda: str(vorlagen_repo))
    (tmp_path / 'ort/Bau_System').mkdir(parents=True)
    for rel in (oa.PROM_REGELN_REL, 'scripts/codex_haken_einrichten.py', 'utils.py'):
        p = w.werkstatt / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(vorlagen_repo / rel, p)
    ziel = tmp_path / 'erzeugt'
    args = ['erzeugen', '--ort', str(tmp_path / 'ort'), '--ziel', str(ziel),
            '--codex-datei', codex_datei, '--alt-ort', str(tmp_path / 'alt'), '--json']
    assert oa.main(args) == 0
    xml = list((ziel / 'aufgaben').glob('*.task.xml'))
    # Ganze Herkunfts-Kommentare pruefen: ALT allein trifft auch PLATZHALTER im Bestand.
    assert xml and all('<!-- NEU -->' in p.read_text(encoding='utf-8') and '<!-- ALT -->' not in p.read_text(encoding='utf-8') for p in xml)
    assert (ziel / 'aufgaben/zeitplan.json').is_file()
    assert not (w.werkzeug / 'docs/worker/zeitplan.json').exists()
    # --repo bleibt fuer beide Quellen ausdruecklich; der Schalter ueberstimmt es nicht.
    assert oa.main(args + ['--repo', str(w.werkstatt)]) == 0
    assert all('<!-- ALT -->' in p.read_text(encoding='utf-8') for p in xml)


def test_import_ohne_fremdpakete():
    code = '''
import importlib.abc
import sys
class OhnePackaging(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname == "packaging" or fullname.startswith("packaging."):
            raise ModuleNotFoundError("packaging im Test nicht ladbar")
sys.meta_path.insert(0, OhnePackaging())
import scripts.ks_ort_abgleich
import scripts.ks_umzugs_probe
from scripts.worker_tafel import werkstatt_wurzel, werkstatt_pruefen
'''
    # 120 s wie der vorhandene Git-Helfer: ein haengender Import wird rot.
    p = subprocess.run([sys.executable, '-S', '-c', code], cwd=REPO,
                       capture_output=True, text=True, timeout=120,
                       stdin=subprocess.DEVNULL, **verborgen_kwargs())
    assert p.returncode == 0, p.stdout + p.stderr


def git(cwd, *args):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_DIR")}
    # 120 s: bestehende Git-Testgrenze (ks_ort_git), haengender Prozess wird rot.
    p = subprocess.run(["git", *_GIT_ID, *args], cwd=str(cwd), capture_output=True, text=True, env=env,
                       timeout=120, stdin=subprocess.DEVNULL, **verborgen_kwargs())
    assert p.returncode == 0, (args, p.stderr)
    return p


@pytest.fixture
def vorlagen_repo(tmp_path, install_quelle):
    """Wegwerf-Repo mit den Vorlagen (Testmaterial) und dem Einrichter (Kopie, Repo-Stand)."""
    r = tmp_path / "repo"
    (r / "docs" / "worker").mkdir(parents=True)
    for f in os.listdir(os.path.join(VORLAGEN, "docs", "worker")):
        if f.endswith(".task.xml") or f == "zeitplan.json":
            shutil.copy(os.path.join(VORLAGEN, "docs", "worker", f), r / "docs" / "worker" / f)
    (r / "tools" / "monitoring" / "prometheus").mkdir(parents=True)
    shutil.copy(os.path.join(REPO, oa.PROM_REGELN_REL), r / "tools" / "monitoring" / "prometheus" / "ks_gruppen.rules.yml")
    (r / "scripts").mkdir()
    shutil.copy(os.path.join(REPO, "scripts", "codex_haken_einrichten.py"), r / "scripts" / "codex_haken_einrichten.py")
    shutil.copy(os.path.join(REPO, "utils.py"), r / "utils.py")
    return r


@pytest.fixture
def codex_datei(tmp_path):
    f = tmp_path / "codex_hooks.json"
    f.write_text('{"hooks": {}}', encoding="utf-8")
    return str(f)


def _orte(tmp_path):
    a, b = tmp_path / "ort_a", tmp_path / "ort_b"
    for o in (a, b):
        (o / "Bau_System").mkdir(parents=True)
    return a, b


def lauf(*args, **kw):
    return subprocess.run([sys.executable, SKRIPT, *map(str, args)], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", **kw, **verborgen_kwargs())


def _args(modus, ort, ziel, repo, codex, alt):
    return [modus, "--ort", ort, "--ziel", ziel, "--repo", repo, "--codex-datei", codex, "--alt-ort", alt,
            "--ks-bau-url", os.path.join(os.path.dirname(str(repo)), "ks-bau.git"), "--json"]


def _baum(ordner):
    erg = {}
    for w, _d, fs in os.walk(ordner):
        for f in fs:
            p = os.path.join(w, f)
            erg[os.path.relpath(p, ordner).replace("\\", "/")] = open(p, "rb").read()
    return erg


def _normiert(inhalt: bytes, ort) -> str:
    t = inhalt.decode("utf-8")
    for form in sorted({str(ort), oa.ort_win(str(ort)), oa.ort_slash(str(ort)), json.dumps(str(ort))[1:-1]}, key=len, reverse=True):
        t = t.replace(form, "{O}")
    return t


# Naechster: test_zwei_orte_unterscheiden_sich_nur_im_ort_0_bytes gibt --repo vor.
# Plan U1 Beispiel 3: „benutzt jedes der vier die Fassung aus der Werkstatt“.
def test_ohne_repo_kommen_vorlagen_vom_auftragsort(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from test_worker_werte_beispiele import _ortsabgleich
    werkstatt = tmp_path / 'werkstatt'
    monkeypatch.delenv('KS_AUFTRAG_ORT', raising=False)
    monkeypatch.setenv('REPO_ROOT', str(werkstatt))
    neben = tmp_path / 'neben'
    gesehen = {}
    original_regeln, original_codex = oa.ueberwachung_dateien, oa.codex_trockenlauf
    def regeln(ort, repo, laufwerke):
        gesehen['regeln'] = os.path.realpath(repo)
        return original_regeln(ort, repo, laufwerke)
    def codex(repo, *args):
        gesehen['codex'] = os.path.realpath(repo)
        return original_codex(repo, *args)
    monkeypatch.setattr(oa, 'ueberwachung_dateien', regeln)
    monkeypatch.setattr(oa, 'codex_trockenlauf', codex)
    ergebnis = _ortsabgleich(SimpleNamespace(werkstatt=werkstatt), neben, tmp_path, monkeypatch)
    assert ergebnis and set(ergebnis.values()) == {'WERKSTATT'}
    # Beide echten Leser laufen erfolgreich, obwohl die Werkstatt weder Regel
    # noch Codex-Skript hat; Beispiel 3 prueft allein die Aufgaben-Dateien.
    assert gesehen == {'regeln': os.path.realpath(neben), 'codex': os.path.realpath(neben)}
    assert not (werkstatt / oa.PROM_REGELN_REL).exists()
    assert not (werkstatt / 'scripts/codex_haken_einrichten.py').exists()
    assert (tmp_path / 'abgleich/codex/trockenlauf.json').is_file()


# Naechster: test_ohne_repo_kommen_vorlagen_vom_auftragsort hat am Soll-Ort
# keine Vorlagen. Nur dieser Test faengt die alte Umgebung trotz Kopie am --ort.
# R7 Punkt 1: „Hat der Hauptordner dieses Orts ein docs/worker, kommen die Vorlagen von dort“.
@pytest.mark.parametrize('als_json', [False, True])
def test_ort_mit_eigenen_vorlagen_geht_vor_alter_einstellung(
        tmp_path, vorlagen_repo, codex_datei, monkeypatch, capsys, als_json):
    ort = tmp_path / 'neu'
    haupt = ort / 'Bau_System'
    shutil.copytree(vorlagen_repo / 'docs', haupt / 'docs')
    (tmp_path / 'alt').mkdir()
    for p in (haupt / 'docs/worker').glob('*.task.xml'):
        p.write_text(p.read_text(encoding='utf-8') + '<!-- KOPIE -->', encoding='utf-8')
    monkeypatch.setenv('KS_SYSTEM_ORT', str(tmp_path / 'alt'))
    monkeypatch.setenv('KS_AUFTRAG_ORT', str(vorlagen_repo))
    monkeypatch.setenv('REPO_ROOT', str(vorlagen_repo))
    monkeypatch.setattr(oa, '_repo_vorgabe', lambda: str(vorlagen_repo))
    ziel = tmp_path / 'ziel'
    args = ['erzeugen', '--ort', str(ort), '--ziel', str(ziel),
            '--codex-datei', codex_datei, '--alt-ort', str(tmp_path / 'alt')]
    assert oa.main(args + (['--json'] if als_json else [])) == 0
    ausgabe = capsys.readouterr().out
    xml = list((ziel / 'aufgaben').glob('*.xml'))
    assert xml and all('KOPIE' in p.read_text(encoding='utf-8') for p in xml)
    if als_json:
        assert os.path.samefile(json.loads(ausgabe)['vorlagen_repo'], haupt)
    else:
        assert str(haupt) in ausgabe


# Naechster: Ortsvergleich oben; dort fehlen nie Vorlagen. Plan U1 Fallen:
# „kein docs/worker, keine *.task.xml oder kein zeitplan.json“.
@pytest.mark.parametrize('fehlt', ['worker', 'xml', 'zeitplan'])
def test_ohne_vorlagen_bricht_laut_ab(tmp_path, fehlt):
    worker = tmp_path / 'docs/worker'
    if fehlt != 'worker':
        worker.mkdir(parents=True)
        if fehlt != 'xml':
            (worker / 'probe.task.xml').write_text('{KS_SYSTEM_ORT}', encoding='utf-8')
        if fehlt != 'zeitplan':
            (worker / 'zeitplan.json').write_text('<Hauptordner>', encoding='utf-8')
    with pytest.raises(oa.AbgleichFehler, match='Vorlage|zeitplan|docs/worker'):
        oa.aufgaben_dateien(str(tmp_path), str(tmp_path / 'ort'))


# Naechster: test_ohne_vorlagen_bricht_laut_ab, aber Vorlage vorhanden und Wert fehlt.
# Plan U1 Fallen: „WorkerFehler wird zu AbgleichFehler“.
def test_vorlage_mit_fehlendem_wert_ist_exit_2(tmp_path, vorlagen_repo, codex_datei, capsys):
    p = vorlagen_repo / 'docs/worker/probe.task.xml'
    p.write_text('{KS_SYSTEM_ORT} @@{UNBEKANNT}', encoding='utf-8')
    a, b = _orte(tmp_path)
    assert oa.main(list(map(str, _args('erzeugen', a, tmp_path / 'ziel', vorlagen_repo,
                                     codex_datei, b)))) == 2
    assert 'UNBEKANNT' in capsys.readouterr().err
    assert not (tmp_path / 'ziel').exists()


# --- A11: zwei Orte, ein Unterschied ----------------------------------------------------

def test_zwei_orte_unterscheiden_sich_nur_im_ort_0_bytes(tmp_path, vorlagen_repo, codex_datei):
    a, b = _orte(tmp_path)
    for ort, ziel in ((a, tmp_path / "za"), (b, tmp_path / "zb")):
        p = lauf(*_args("erzeugen", ort, ziel, vorlagen_repo, codex_datei, tmp_path / "alt"))
        assert p.returncode == 0, p.stderr
    ba, bb = _baum(tmp_path / "za"), _baum(tmp_path / "zb")
    assert sorted(ba) == sorted(bb) and len(ba) >= 19
    ba.pop("protokoll.jsonl"), bb.pop("protokoll.jsonl")
    diff = [k for k in ba if _normiert(ba[k], a) != _normiert(bb[k], b)]
    assert diff == []          # nach Platzhalter-Ersatz 0 Bytes Unterschied
    assert any(_normiert(ba[k], a) != ba[k].decode("utf-8") for k in ba)   # der Ort steht wirklich drin


def test_erzeugte_aufgaben_xml_ohne_literal_des_alten_orts(tmp_path, vorlagen_repo, codex_datei):
    a, _b = _orte(tmp_path)
    alt = "G" + ":\\00_AI_Projekte\\01_Bau_System"
    assert lauf(*_args("erzeugen", a, tmp_path / "z", vorlagen_repo, codex_datei, alt)).returncode == 0
    xmls = [f for f in os.listdir(tmp_path / "z" / "aufgaben") if f.endswith(".task.xml")]
    assert len(xmls) == 10
    for f in xmls:
        t = (tmp_path / "z" / "aufgaben" / f).read_text(encoding="utf-8")
        assert oa.PLATZHALTER_ORT not in t and "G" + ":" not in t and "01_Bau_System" not in t
        assert oa.ort_win(str(a)) + "\\Bau_System</WorkingDirectory>" in t
    zp = json.loads((tmp_path / "z" / "aufgaben" / "zeitplan.json").read_text(encoding="utf-8"))
    assert oa.PLATZHALTER_HAUPT not in json.dumps(zp)


def test_prometheus_text_nennt_nur_den_neuen_ort(tmp_path, vorlagen_repo, codex_datei):
    a, _b = _orte(tmp_path)
    assert lauf(*_args("erzeugen", a, tmp_path / "z", vorlagen_repo, codex_datei, tmp_path / "alt")).returncode == 0
    t = (tmp_path / "z" / "ueberwachung" / "prometheus_rule_files.yml").read_text(encoding="utf-8")
    pfade = re.findall(r"'([^']+)'", t)
    assert pfade == [oa.ort_slash(str(a)) + "/" + oa.REGELN_ERZEUGT_REL]


def test_regeldatei_traegt_die_laufwerke_aus_dem_ort(vorlagen_repo):
    """Faengt: Laufwerks-Filter `[CG]:` blieb fest in der Regeldatei; ein Umzug auf D: erfasste D: nicht."""
    t = oa.regeln_text(str(vorlagen_repo), ["C:", "D:"])
    f = oa.VOLUME_FILTER_RE.findall(t)
    assert len(f) == 4 and set(f) == {"CD"}
    assert "[CG]" not in t


# --- pruefen / anwenden: Exit-Codes und Idempotenz -----------------------------------------

def _git_system(tmp_path):
    """Wegwerf-System: Hauptordner mit .git und Hook-Ordner, zwei Arbeitsordner, absolute Verweise."""
    ort = tmp_path / "ort_g"
    haupt = ort / "Bau_System"
    haupt.mkdir(parents=True)
    git(haupt, "init", "-q", "-b", "main")
    (haupt / "scripts" / "githooks").mkdir(parents=True)
    (haupt / "scripts" / "githooks" / "commit-msg").write_text("#!/bin/sh\nexit 0\n", newline="\n")
    (haupt / "d.txt").write_text("x")
    git(haupt, "add", "-A")
    git(haupt, "commit", "-q", "-m", "s")
    dach = ort / "Bau_System.worktrees"
    dach.mkdir()
    for nr in ("1", "2"):
        git(haupt, "worktree", "add", "-q", str(dach / nr), "-b", "t" + nr)
    git(haupt, "config", "core.hooksPath", (haupt / "scripts" / "githooks").as_posix())
    return ort, haupt


def test_pruefen_exit_1_bei_abweichung_und_0_nach_anwenden_und_zweimal_0_aenderungen(tmp_path, vorlagen_repo, codex_datei):
    ort, haupt = _git_system(tmp_path)
    ziel = tmp_path / "z"
    basis = _args("pruefen", ort, ziel, vorlagen_repo, codex_datei, tmp_path / "alt")
    p = lauf(*basis)
    assert p.returncode == 1
    abw = json.loads(p.stdout)["abweichungen"]
    assert any("Datei fehlt im Ziel" in x for x in abw) and any(og.KONFIG_RELATIV in x for x in abw)
    erst = lauf(*_args("anwenden", ort, ziel, vorlagen_repo, codex_datei, tmp_path / "alt"))
    assert erst.returncode == 0, erst.stderr
    j1 = json.loads(erst.stdout)
    assert j1["geaendert"] and j1["git_schritte"]
    assert lauf(*basis).returncode == 0
    zweit = json.loads(lauf(*_args("anwenden", ort, ziel, vorlagen_repo, codex_datei, tmp_path / "alt")).stdout)
    assert zweit["geaendert"] == [] and zweit["git_schritte"] == []        # idempotent
    assert og.soll_ist(str(haupt)) == []
    zeilen = (ziel / "protokoll.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(zeilen) == 2 and json.loads(zeilen[1])["geaendert"] == []   # Protokoll je Lauf


def _vorgabe_welt(tmp_path, vorlagen_repo, codex_datei, monkeypatch):
    """Ort mit installierter Kopie und die Argumente ohne `--ziel`."""
    for name in list(os.environ):
        if name.upper().startswith("KS_ORT_"):
            monkeypatch.delenv(name)
    a, _b = _orte(tmp_path)
    quelle = tmp_path / "ks-bau.git"
    # Neues Soll 6.1: fuer den alten Zielordner-Test eine passende Kopie vorhalten.
    git(a, "clone", "--branch", "main", str(quelle), str(a / oa.wurzeln.INSTALLIERT_NAME))
    basis = ["--ort", a, "--repo", vorlagen_repo, "--codex-datei", codex_datei, "--alt-ort", tmp_path / "alt",
             "--ks-bau-url", quelle, "--json"]
    return a, basis


def test_vorgabe_ziel_liegt_im_ort_ausserhalb_des_hauptordners_und_gilt_fuer_alle_modi(tmp_path, vorlagen_repo, codex_datei, monkeypatch):
    """Fehler, den nur dieser Test faengt: die Vorgabe von `--ziel` lag im Arbeitsbaum (`_runtime/...`); `pruefen` ohne
    `--ziel` suchte dort die in `erzeugen` abgelegten Dateien (Abweichung) und vom Hauptordner aus scheiterte der Aufruf
    am Schreibschutz (Exit 2) statt als No-op zu enden."""
    a, basis = _vorgabe_welt(tmp_path, vorlagen_repo, codex_datei, monkeypatch)
    e = lauf("erzeugen", *basis)
    assert e.returncode == 0, e.stderr
    ziel = a / "_sicherung" / "ks_ort_abgleich"
    assert json.loads(e.stdout)["ziel"] == str(ziel) and (ziel / "handgriffe.md").exists()
    assert not ((a / "Bau_System") / "ks_ort_abgleich").exists()
    monkeypatch.setenv("KS_SYSTEM_ORT", str(a))
    urteile = {n: orte.beurteile(str(a / n)) for n in os.listdir(a)}
    assert {n for n, u in urteile.items() if not u["gelistet"]} == set()   # oben nichts Ungelistetes
    assert lauf("pruefen", *basis).returncode == 0                       # derselbe Ordner ohne --ziel
    zweit = json.loads(lauf("erzeugen", *basis).stdout)
    assert zweit["geaendert"] == []                                       # No-op-Wiederholung


def test_vorgabe_bleibt_beim_alten_ordner_bis_er_verschoben_ist(tmp_path, vorlagen_repo, codex_datei, monkeypatch):
    # V1: echter Prozess, weil die Trennung stdout (JSON) / stderr (Uebergangs-Zeile) am Aufruf selbst gilt.
    a, basis = _vorgabe_welt(tmp_path, vorlagen_repo, codex_datei, monkeypatch)
    alt, neu = a / "ks_ort_abgleich", a / "_sicherung" / "ks_ort_abgleich"
    assert lauf("erzeugen", *basis, "--ziel", alt).returncode == 0       # Bestand aus der Zeit vor der Umstellung
    p = lauf("pruefen", *basis)
    assert p.returncode == 0, p.stdout + p.stderr
    assert json.loads(p.stdout)["ziel"] == str(alt)                      # stdout bleibt reines JSON
    assert len([z for z in p.stderr.splitlines() if "Uebergang" in z]) == 1
    assert not neu.exists()
    neu.parent.mkdir()
    alt.rename(neu)
    p = lauf("pruefen", *basis)
    assert p.returncode == 0, p.stdout + p.stderr
    assert json.loads(p.stdout)["ziel"] == str(neu) and "Uebergang" not in p.stderr


def test_ks_ort_erzeugt_gilt_auch_wenn_der_alte_ordner_noch_da_ist(tmp_path, monkeypatch):
    # H1: der Uebergang gilt nur fuer die Vorgabe aus der Liste.
    a, eigen = tmp_path / "ort", tmp_path / "eigen"
    (a / "ks_ort_abgleich").mkdir(parents=True)
    monkeypatch.setenv("KS_ORT_ERZEUGT", str(eigen))
    assert oa.vorgabe_ziel(str(a)) == str(eigen / "ks_ort_abgleich")


def test_ungueltige_orts_liste_ist_fehler_exit_2(tmp_path, monkeypatch, capsys):
    a, _b = _orte(tmp_path)
    liste = tmp_path / "orte.json"
    liste.write_text("{kaputt", encoding="utf-8")
    monkeypatch.setattr(orte, "LISTE_PFAD", str(liste))
    monkeypatch.delenv("KS_ORT_ERZEUGT", raising=False)
    assert oa.main(["pruefen", "--ort", str(a)]) == 2
    assert "FEHLER:" in capsys.readouterr().err


def test_pruefen_aendert_nichts_und_meldet_dateiabweichung(tmp_path, vorlagen_repo, codex_datei):
    a, _b = _orte(tmp_path)
    # Neues Soll 6.1: dieser Bestandstest isoliert weiterhin die erzeugten Dateien.
    git(a, "clone", "--branch", "main", str(tmp_path / "ks-bau.git"), str(a / oa.wurzeln.INSTALLIERT_NAME))
    ziel = tmp_path / "z"
    assert lauf(*_args("erzeugen", a, ziel, vorlagen_repo, codex_datei, tmp_path / "alt")).returncode == 0
    vorher = _baum(ziel)
    assert lauf(*_args("pruefen", a, ziel, vorlagen_repo, codex_datei, tmp_path / "alt")).returncode == 0
    assert _baum(ziel) == vorher                                            # pruefen schreibt nie
    (ziel / "ueberwachung" / "prometheus_rule_files.yml").write_text("rule_files: []\n")
    p = lauf(*_args("pruefen", a, ziel, vorlagen_repo, codex_datei, tmp_path / "alt"))
    assert p.returncode == 1 and "weicht vom Soll ab" in p.stdout


def test_anwenden_gegen_echten_hauptordner_ohne_ja_echt_verweigert(tmp_path, vorlagen_repo, codex_datei, monkeypatch):
    ort, haupt = _git_system(tmp_path)
    monkeypatch.setattr(og, "_echte_hauptordner", lambda: {og._norm(str(haupt))})
    plan = oa.plane(str(ort), str(vorlagen_repo), alt=[str(tmp_path / "alt")], codex_datei=codex_datei)
    with pytest.raises(og.OrtGitFehler, match="--ja-echt"):
        oa.git_anwenden(plan, ja_echt=False)
    assert og.soll_ist(str(haupt))          # nichts geschrieben


def test_nie_schreiben_ausserhalb_des_ziels(tmp_path, vorlagen_repo, codex_datei):
    ort, haupt = _git_system(tmp_path)
    git_vorher = {k: v for k, v in _baum(haupt / ".git").items() if not k.startswith(("index", "logs"))}
    ausser = {k: v for k, v in _baum(tmp_path).items() if not k.startswith(("z/", "ort_g/Bau_System/.git/", "ort_g/Bau_System.worktrees/"))}
    assert lauf(*_args("erzeugen", ort, tmp_path / "z", vorlagen_repo, codex_datei, tmp_path / "alt")).returncode == 0
    nachher = {k: v for k, v in _baum(tmp_path).items() if not k.startswith(("z/", "ort_g/Bau_System/.git/", "ort_g/Bau_System.worktrees/"))}
    assert nachher == ausser                                                # erzeugen schreibt nur nach --ziel
    assert {k: v for k, v in _baum(haupt / ".git").items() if not k.startswith(("index", "logs"))} == git_vorher
    # und der Pfad-Schutz selbst: ein Name, der aus dem Ziel hinaus fuehrt, wird verweigert
    plan = oa.plane(str(ort), str(vorlagen_repo), alt=[], codex_datei=codex_datei)
    plan.dateien["../draussen.txt"] = "x"
    with pytest.raises(oa.AbgleichFehler, match="ausserhalb --ziel"):
        oa.erzeuge(plan, str(tmp_path / "z"))
    assert not (tmp_path / "draussen.txt").exists()


def test_ziel_im_echten_hauptordner_wird_verweigert(tmp_path, vorlagen_repo, codex_datei, monkeypatch):
    ort, haupt = _git_system(tmp_path)
    monkeypatch.setattr(og, "_echte_hauptordner", lambda: {og._norm(str(haupt))})
    with pytest.raises(oa.AbgleichFehler, match="echten Hauptordner"):
        oa.pruefe_ziel(str(haupt / "unter"))


def test_trockenlauf_ablage_ohne_fremde_befehle(tmp_path, vorlagen_repo):
    datei = tmp_path / "benutzer_hooks.json"
    # Einzeilig: ein Diff naehme die ganze Zeile samt fremdem Befehl mit.
    datei.write_text(json.dumps({"hooks": {"Stop": [{"hooks": [
        {"type": "command", "command": "python GEHEIM_fremd.py"}]}]}}), encoding="utf-8")
    klon = str(tmp_path / "fremd" / "ks-bau" / "_haupt")
    text = oa.codex_trockenlauf(str(vorlagen_repo), klon, str(datei))
    daten = json.loads(text)
    assert daten["exit"] == 0, daten
    assert "GEHEIM" not in text
    assert "KS-Gruppen an Position" in daten["ausgabe"]
    assert oa.ort_slash(klon) + "/scripts/hooks/codex_user_einstieg.py" in daten["ausgabe"]


# --- Handgriff-Liste -----------------------------------------------------------------------

def test_handgriff_liste_je_zeile_befehl_vorbereitet_grund(tmp_path, vorlagen_repo, codex_datei):
    a, _b = _orte(tmp_path)
    p = lauf(*_args("erzeugen", a, tmp_path / "z", vorlagen_repo, codex_datei, tmp_path / "alt"))
    zeilen = json.loads(p.stdout)["handgriffe"]
    assert len(zeilen) >= 18        # 10 Aufgaben + Ueberwachung, Hooks, PATH, Codex, Orca, Runner, Umgebungen, Git
    for h in zeilen:
        # Vertrag seit Audit Bau 4 Runde 1: jede Zeile traegt einen Rueckweg; Aufgaben-Zeilen zusaetzlich die Sicherung.
        assert {"befehl", "vorbereitet", "grund", "rueckweg"} <= set(h) <= {"befehl", "vorbereitet", "grund", "rueckweg", "sicherung"}
        assert all(h[k].strip() for k in h), h
        assert ("schtasks /create" in h["befehl"]) == ("sicherung" in h), h
        if "schtasks /create" in h["befehl"]:
            assert h["grund"] == "Geplante Aufgabe: die Sitzung legt sie nach Hans' Ja im Chat selbst an"
    befehle = " ".join(h["befehl"] for h in zeilen)
    for muss in ("schtasks /create", "rule_files", "benutzer_hooks.ps1", "benutzer_path.ps1",
                 "codex_haken_einrichten.py --schreiben", "orca_befehle.ps1", "runner_sperrpfad.ps1", "rezepte.ps1", "--ja-echt"):
        assert muss in befehle
    md = (tmp_path / "z" / "handgriffe.md").read_text(encoding="utf-8")
    assert md.count("\n| ") == len(zeilen) + 1       # Kopfzeile + je Handgriff eine Zeile
    assert "KS-Herzschlag-Anmeldung" in befehle and "KS-Worker-deadcode" in befehle


# --- Vorbereitete Texte, Rezepte, Orca, Codex, Fremd ------------------------------------------

def test_vorbereitete_texte_tragen_den_festen_satz_und_nur_den_neuen_ort(tmp_path, vorlagen_repo, codex_datei):
    a, _b = _orte(tmp_path)
    assert lauf(*_args("erzeugen", a, tmp_path / "z", vorlagen_repo, codex_datei, tmp_path / "alt")).returncode == 0
    for art, rel in (("benutzer_hooks", "benutzer/benutzer_hooks.ps1"), ("benutzer_path", "benutzer/benutzer_path.ps1"),
                     ("runner_sperrpfad", "runner/runner_sperrpfad.ps1")):
        erste = (tmp_path / "z" / rel).read_text(encoding="utf-8").splitlines()[0]
        assert erste == "# " + ab.VORBEREITET_SATZ % (art, oa.ort_win(str(a)))
    assert "RTS-BR" in (tmp_path / "z" / "benutzer" / "benutzer_path.ps1").read_text(encoding="utf-8")
    rs = (tmp_path / "z" / "runner" / "runner_sperrpfad.ps1").read_text(encoding="utf-8")
    assert "KS_RUNNER_SPERRPFAD" in rs and "icacls" in rs


def test_rezept_ohne_requirements_des_fremd_projekts_ist_laut_und_ohne_platzhalter(tmp_path, vorlagen_repo, codex_datei):
    """Fehler, den nur dieser Test faengt: `<requirements-Datei ...>` stand als Platzhalter im ausfuehrbaren Rezept (PowerShell-Syntaxfehler)."""
    a, _b = _orte(tmp_path)
    assert lauf(*_args("erzeugen", a, tmp_path / "z", vorlagen_repo, codex_datei, tmp_path / "alt")).returncode == 0
    t = (tmp_path / "z" / "umgebungen" / "rezepte.ps1").read_text(encoding="utf-8")
    assert "# FEHLT: keine requirements*.txt" in t
    assert not [z for z in t.splitlines() if "<" in z and not z.lstrip().startswith("#")]
    assert "# RTS-BR/_jev_venv" in t


def test_rezepte_uv_primaer_und_pip_als_rueckfall_ohne_loeschen(tmp_path, vorlagen_repo, codex_datei):
    a, _b = _orte(tmp_path)
    (a / "Bau_System.fremd" / "RTS-BR" / "_haupt").mkdir(parents=True)
    (a / "Bau_System.fremd" / "RTS-BR" / "_haupt" / "requirements-x.txt").write_text("", encoding="utf-8")
    assert lauf(*_args("erzeugen", a, tmp_path / "z", vorlagen_repo, codex_datei, tmp_path / "alt")).returncode == 0
    t = (tmp_path / "z" / "umgebungen" / "rezepte.ps1").read_text(encoding="utf-8")
    for name in ("ks-runner-py", "ks-worker-venv", "RTS-BR/_jev_venv"):
        assert "# " + name in t
    zeilen = [z.strip() for z in t.splitlines()]
    assert sum(z.startswith("uv venv") for z in zeilen) == 3 and sum(z.startswith("python -m venv") for z in zeilen) == 3
    assert sum("-m pip install" in z for z in zeilen) == 3
    # genau EIN Weg: jeder Block ist `if (Get-Command uv) { uv.. } else { venv+pip }` (Audit: nie beide hintereinander)
    assert t.count("if (Get-Command uv") == 3 and t.count("} else {") == 3
    for blk in t.split("if (Get-Command uv")[1:]:
        kopf, _, rest = blk.partition("} else {")
        assert "uv venv" in kopf and "uv pip install" in kopf and "python -m venv" not in kopf
        assert "python -m venv" in rest and "uv venv" not in rest.split("}")[0]
    assert "requirements-ci-hosted.txt" in t and "pip-audit==" in t
    assert "Remove-Item" not in t and "rmdir" not in t.lower() and "rm -" not in t     # alte Umgebungen nie loeschen


def test_orca_liste_aus_git_worktree_und_fremd_ordner(tmp_path, vorlagen_repo, codex_datei):
    ort, haupt = _git_system(tmp_path)
    proj = ort / "Bau_System.fremd" / "PROJ"
    (proj / "_haupt").mkdir(parents=True)
    git(proj / "_haupt", "init", "-q", "-b", "main")
    (proj / "_haupt" / "f.txt").write_text("x")
    git(proj / "_haupt", "add", "-A")
    git(proj / "_haupt", "commit", "-q", "-m", "s")
    git(proj / "_haupt", "worktree", "add", "-q", str(proj / "77"), "-b", "w77")
    assert lauf(*_args("erzeugen", ort, tmp_path / "z", vorlagen_repo, codex_datei, tmp_path / "alt")).returncode == 0
    t = (tmp_path / "z" / "orca" / "orca_befehle.ps1").read_text(encoding="utf-8")
    assert t.count("orca repo add --path") == 2                          # Hauptordner + Fremd-Grundkopie
    assert t.count("orca project setup-existing-folder --project $") == 3   # 2 Arbeitsordner + 1 Werkstueck
    assert "<PROJEKT-ID>" not in t and "param([Parameter(Mandatory)][string]$ProjektId" in t   # kein Platzhalter im ausfuehrbaren Text
    assert oa.ort_win(str(proj / "77")) in t and "profile-state" not in t.replace("profile-state.db wird nie beschrieben", "")


def test_fremd_git_schicht_ohne_hooks_und_ks_projekt_json_pruefung(tmp_path, vorlagen_repo, codex_datei):
    ort, _haupt = _git_system(tmp_path)
    proj = ort / "Bau_System.fremd" / "PROJ"
    h = proj / "_haupt"
    h.mkdir(parents=True)
    git(h, "init", "-q", "-b", "main")
    (h / "ks-projekt.json").write_text(json.dumps({"test": "python %s/x.py" % (tmp_path / "alt_ort" / "Bau_System").as_posix()}))
    git(h, "add", "-A")
    git(h, "commit", "-q", "-m", "s")
    git(h, "worktree", "add", "-q", str(proj / "5"), "-b", "w5")
    alt = str(tmp_path / "alt_ort")
    p = lauf(*_args("pruefen", ort, tmp_path / "z", vorlagen_repo, codex_datei, alt))
    abw = json.loads(p.stdout)["abweichungen"]
    assert any(str(h) in x or oa.ort_slash(str(h)) in oa.ort_slash(x) for x in abw if og.KONFIG_RELATIV in x)    # Fremd in der Git-Schicht
    assert not any("core.hooksPath" in x and "PROJ" in oa.ort_slash(x) for x in abw)          # Fremd-Hooks nie Soll
    assert any("ks-projekt.json von PROJ" in x for x in abw)                                    # Orts-Bindung gelesen
    plan = oa.plane(str(ort), str(vorlagen_repo), alt=[alt], codex_datei=codex_datei)
    assert (str(h), False) in [(os.path.normpath(o), hk) for o, hk in plan.git_ziele] or (oa.ort_slash(str(h)), False) in [(oa.ort_slash(o), hk) for o, hk in plan.git_ziele]
    og.anwenden(str(h), hooks=False)
    assert og.soll_ist(str(h), hooks=False) == [] and og._konfig(str(h), "core.hooksPath") is None


# T6109 E1: Die Codex-Haken laufen aus dem Werkzeug-Klon, nicht mehr aus dem Hauptordner.
def test_trockenlauf_ort_abgleich_nennt_werkzeug_klon(tmp_path, vorlagen_repo, codex_datei):
    a, _b = _orte(tmp_path)
    vorher = open(codex_datei, "rb").read()
    assert lauf(*_args("erzeugen", a, tmp_path / "z", vorlagen_repo, codex_datei, tmp_path / "alt")).returncode == 0
    j = json.loads((tmp_path / "z" / "codex" / "trockenlauf.json").read_text(encoding="utf-8"))
    assert j["exit"] == 0 and "--schreiben" not in j["befehl"]
    assert oa.ort_slash(str(a)) + "/Bau_System.fremd/ks-bau/_haupt/scripts/hooks/codex_user_einstieg.py" in oa.ort_slash(j["ausgabe"])
    assert open(codex_datei, "rb").read() == vorher


def test_ort_kommt_nur_aus_der_einen_einstellung(tmp_path, vorlagen_repo, codex_datei):
    """Fangt: ein zweiter Orts-Schalter. Ohne --ort gilt KS_SYSTEM_ORT; die Ableitung nennt nur diesen Ort."""
    a, _b = _orte(tmp_path)
    env = dict(os.environ, KS_SYSTEM_ORT=str(a))
    for n in ("KS_MAIN_ROOT", "MAIN_ROOT", "KS_FREMD_ABLAGE", "KS_WORKTREES_ROOT", "KS_TICKET_WORKTREES"):
        env.pop(n, None)
    p = subprocess.run([sys.executable, SKRIPT, "erzeugen", "--ziel", str(tmp_path / "z"), "--repo", str(vorlagen_repo),
                        "--codex-datei", codex_datei, "--alt-ort", str(tmp_path / "alt"), "--json"],
                       capture_output=True, text=True, env=env, **verborgen_kwargs())
    assert p.returncode == 0, p.stderr
    ab_ = json.loads(p.stdout)["ableitung"]
    assert oa.ort_slash(ab_["system_ort"]) == oa.ort_slash(str(a)) and ab_["hauptordner"].endswith("/Bau_System")
    assert ab_["laufwerke"][0] == "C:"


def test_ohne_git_wird_laut_uebersprungen_nicht_still(tmp_path, vorlagen_repo, codex_datei):
    a, _b = _orte(tmp_path)
    p = lauf(*_args("erzeugen", a, tmp_path / "z", vorlagen_repo, codex_datei, tmp_path / "alt"))
    assert any("Git-Schicht Hauptordner uebersprungen" in h for h in json.loads(p.stdout)["hinweise"])


def test_vorlage_ohne_platzhalter_bricht_laut_ab_exit_2(tmp_path, vorlagen_repo, codex_datei):
    a, _b = _orte(tmp_path)
    xml = vorlagen_repo / "docs" / "worker" / "deadcode.task.xml"
    xml.write_text(xml.read_text(encoding="utf-8").replace(oa.PLATZHALTER_ORT, "Q:\\fest"), encoding="utf-8")
    p = lauf(*_args("erzeugen", a, tmp_path / "z", vorlagen_repo, codex_datei, tmp_path / "alt"))
    assert p.returncode == 2 and "ohne Platzhalter" in p.stderr


def test_probe_zaehler_auf_das_ziel_zeigt_null_treffer_beim_heutigen_alt_ort(tmp_path, vorlagen_repo, codex_datei):
    """A11-Ende: der Aussen-Zaehler (probe) liest das erzeugte Ziel und die vorbereiteten Texte mit festem Satz."""
    a, _b = _orte(tmp_path)
    ziel = tmp_path / "z"
    assert lauf(*_args("erzeugen", a, ziel, vorlagen_repo, codex_datei, tmp_path / "alt")).returncode == 0
    alt_ort = os.path.dirname(REPO)         # der Ort, an dem dieses System heute liegt (nur als Muster)
    vorb = []
    for art, rel in (("benutzer_hooks", "benutzer/benutzer_hooks.ps1"), ("benutzer_path", "benutzer/benutzer_path.ps1"),
                     ("runner_sperrpfad", "runner/runner_sperrpfad.ps1")):
        vorb += ["--vorbereitet", "%s=%s" % (art, ziel / rel)]
    erz = []
    for d in ("aufgaben", "ueberwachung", "codex", "umgebungen", "orca"):
        erz += ["--erzeugt", "%s=%s" % (d, ziel / d)]
    p = subprocess.run([sys.executable, os.path.join(REPO, "scripts", "ks_aussen_bindungen.py"), "--modus", "probe",
                        "--ort", str(a), "--alt-ort", alt_ort, "--json", *erz, *vorb],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", **verborgen_kwargs())
    assert p.returncode == 0, p.stdout + p.stderr
    erg = json.loads(p.stdout)
    assert erg["treffer_gesamt"] == 0
    namen = {x["art"]: x for x in erg["arten"]}
    assert namen["vorbereitet:benutzer_hooks"]["geprueft"] == 1 and namen["erzeugt:aufgaben"]["geprueft"] >= 11


# --- Nachbesserung Bau 2 (Audit): A1, B-b, B-d, B-e ---------------------------------------------------------

def _repo_text(*teile):
    with open(os.path.join(REPO, *teile), encoding="utf-8") as f:
        return f.read()


def test_ort_mit_und_zeichen_gibt_parsebares_xml():
    """Faengt: Ort `X:/R&D` ohne XML-Escaping -> ParseError (Audit Bau 3 Runde 2)."""
    import xml.etree.ElementTree as ET
    gerendert = oa.aufgaben_dateien(VORLAGEN, "X:/R&D")
    xmls = [v for k, v in gerendert.items() if k.endswith(".task.xml")]
    assert xmls
    for text in xmls:
        ET.fromstring(text.split("?>", 1)[1] if text.lstrip().startswith("<?xml") else text)
        assert "R&amp;D" in text


def test_b_e_handgriff_befehl_ist_ausfuehrbar_mit_dem_pfad_der_gerenderten_datei():
    zeilen = oa.handgriffe("X:\\ort", "Z:\\ziel", [("pr-tag.task.xml", "KS-Worker-pr-tag")], "X:\\ort\\Bau_System", alt="W:\\alt")
    assert zeilen[0]["befehl"] == 'schtasks /create /tn "KS-Worker-pr-tag" /xml "Z:\\ziel\\aufgaben\\pr-tag.task.xml" /f'
    assert "<" not in zeilen[0]["befehl"]
    befehle = [h["befehl"] for h in zeilen]
    assert 'python scripts/ks_claude_verlauf.py pruefen --alt-ort "W:\\alt" --neu-ort "X:\\ort"' in befehle    # 8.8 in der Handgriff-Liste
    assert any(b.startswith("python scripts/ks_claude_verlauf.py kopieren") and b.endswith("--ja-echt") for b in befehle)


def test_b_e_handgriff_datei_nennt_den_alten_ort_nie(tmp_path, vorlagen_repo, codex_datei):
    a, _b = _orte(tmp_path)
    assert lauf(*_args("erzeugen", a, tmp_path / "z", vorlagen_repo, codex_datei, tmp_path / "alt_ort_xyz")).returncode == 0
    text = (tmp_path / "z" / "handgriffe.md").read_text(encoding="utf-8")
    assert "<ALTER-ORT>" in text and "alt_ort_xyz" not in text


def test_b_b_kopf_der_git_schicht_nennt_den_echten_mechanismus():
    kopf = " ".join(og.__doc__.split())
    assert "git worktree list" not in kopf                     # der Code liest `.git/worktrees/*`, `git worktree list` ruft er nie
    assert ".git/worktrees/*" in kopf and "nicht eigen/gesund" in kopf
    assert "worktree list" not in _repo_text("scripts", "ks_ort_git.py").split('"""', 2)[2]


def test_protokoll_prueft_den_aufgeloesten_pfad_unter_ziel(tmp_path, monkeypatch):
    """Audit Bau 3: liegt das Protokoll hinter einem Verweis (Junction/Symlink) ausserhalb von --ziel -> Abbruch,
    nichts angehaengt. Der Verweis ist ein Ordner-Verweis (Junction braucht unter Windows keine Sonderrechte)."""
    ziel = tmp_path / "z"
    ziel.mkdir()
    aussen = tmp_path / "aussen"
    aussen.mkdir()
    if os.name == "nt":
        # Windows-Konsolenausgabe ist nicht zwingend cp1252 (0x81 im gemessenen Lauf).
        r = subprocess.run(["cmd", "/c", "mklink", "/J", str(ziel / "sub"), str(aussen)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=120, stdin=subprocess.DEVNULL, **verborgen_kwargs())
        assert r.returncode == 0, r.stdout + r.stderr
    else:
        os.symlink(str(aussen), str(ziel / "sub"))
    monkeypatch.setattr(oa, "_PROTOKOLL", "sub/protokoll.jsonl")
    with pytest.raises(oa.AbgleichFehler):
        oa.protokoll(str(ziel), {"x": 1})
    assert list(aussen.iterdir()) == []


def test_schreibpfad_ist_die_eine_pruefung_fuer_jeden_schreibzugriff(tmp_path):
    ziel = tmp_path / "z"
    ziel.mkdir()
    assert oa.schreibpfad(str(ziel), "a/b.txt").startswith(os.path.realpath(str(ziel)))
    with pytest.raises(oa.AbgleichFehler):
        oa.schreibpfad(str(ziel), "../aussen.txt")


def test_rezept_hat_existenz_sperre_vor_jedem_venv_befehl_und_prueft_exitcodes():
    """Fehler, den nur dieser Test faengt: `uv venv`/`venv` auf einen vorhandenen Ordner (ersetzt die alte Umgebung) und
    stilles Weiterlaufen nach fehlgeschlagenem Native-Befehl (PowerShell-Exit 0 trotz Fehler)."""
    zeilen = oa.rezept_umgebung(r"C:\ks-runner-py", ("-r", "x/req.txt"))
    erste_venv = min(i for i, z in enumerate(zeilen) if "venv" in z and not z.startswith("#") and not z.startswith("if (Test-Path"))
    sperre = [i for i, z in enumerate(zeilen) if z.startswith("if (Test-Path") and "throw" in z]
    assert sperre and sperre[0] < erste_venv
    assert sum("LASTEXITCODE" in z for z in zeilen) >= 4 and '$ErrorActionPreference = "Stop"' in zeilen


def test_hauptordner_schalter_nur_als_pruefgegenstand(tmp_path, vorlagen_repo, codex_datei):
    """Fehler, den nur dieser Test faengt: `--hauptordner` setzte einen zweiten, abweichenden Orts-Schalter (A11)."""
    ort = tmp_path / "neu"
    ort.mkdir()
    basis = ["pruefen", "--ort", str(ort), "--repo", str(vorlagen_repo), "--ziel", str(tmp_path / "z"),
             "--alt-ort", str(tmp_path / "alt"), "--codex-datei", str(codex_datei)]
    p = lauf(*basis, "--hauptordner", str(tmp_path / "anderswo" / "Bau_System"))
    assert p.returncode == 2 and "stimmt nicht" in p.stderr
    p = lauf(*basis, "--hauptordner", str(ort / "Bau_System"))
    assert "stimmt nicht" not in p.stderr


# --- Aufgaben: Sicherung vor /f, registrierte Aufgaben ohne Vorlage (Audit Bau 4 Runde 1, Nachbesserung 4 und 5) ----------

def test_aufgaben_handgriff_sichert_vor_dem_ersetzen_und_hat_rueckweg_auf_die_sicherung():
    """Fehler, den nur dieser Test faengt: `schtasks /create ... /f` ersetzte die bestehende Aufgabe, der Rueckweg `/delete`
    stellte die alte Definition nicht wieder her."""
    zeilen = oa.handgriffe("X:\\ort", "Z:\\ziel", [("pr-tag.task.xml", "KS-Worker-pr-tag")], "X:\\ort\\Bau_System")
    h = zeilen[0]
    assert h["sicherung"].endswith('schtasks /query /tn "KS-Worker-pr-tag" /xml > "Z:\\ziel\\sicherung\\KS-Worker-pr-tag.xml"')
    assert h["rueckweg"].startswith('schtasks /create /tn "KS-Worker-pr-tag" /xml "Z:\\ziel\\sicherung\\KS-Worker-pr-tag.xml" /f')
    tabelle = oa.handgriff_tabelle(zeilen)
    assert tabelle.index("ZUERST: ") < tabelle.index("schtasks /create /tn") and "| Rückweg |" in tabelle


def test_csv_liste_nimmt_nur_ks_aufgaben_der_obersten_ebene():
    """Fehler, den nur dieser Test faengt: Aufgaben fremder Programme oder Unterordner landeten in der Umstellungs-Liste."""
    csv_text = ('"\\KS_kurzlebig","N/A","Bereit"\n"\\KS-Worker-pr-tag","N/A","Bereit"\n"\\Microsoft\\KS_x","N/A","Bereit"\n'
                '"\\OneDrive Update","N/A","Bereit"\n"TaskName","Next Run Time","Status"\n\n"\\KS_kurzlebig","N/A","Bereit"\n')
    assert oa.aufgaben_namen_aus_csv(csv_text) == ["KS_kurzlebig", "KS-Worker-pr-tag"]


def _aufgabe_xml(ort_text: str, kodierung: str = "UTF-16") -> str:
    return ('<?xml version="1.0" encoding="%s"?>\r\n<Task><Actions><Exec><Command>%s\\scripts\\kurz.cmd</Command>'
            '<WorkingDirectory>%s/Bau_System</WorkingDirectory></Exec></Actions></Task>' % (kodierung, ort_text, ort_text))


def test_registrierte_aufgabe_ohne_vorlage_bekommt_datei_sicherung_und_rueckweg(tmp_path, vorlagen_repo, codex_datei):
    """Fehler, den nur dieser Test faengt: KS_kurzlebig (keine Vorlage in docs/worker) blieb an den alten Ort gebunden und
    tauchte in keiner Handgriff-Zeile auf."""
    a, _b = _orte(tmp_path)
    alt = tmp_path / "alt_ort_q"
    eingabe = tmp_path / "xml_in"
    eingabe.mkdir()
    # UTF-16 wie von `schtasks /query /xml > datei` (PowerShell 5), Gross-/Kleinschreibung des alten Orts anders als beim Aufruf
    (eingabe / "KS_kurzlebig.xml").write_bytes(_aufgabe_xml(oa.ort_win(str(alt)).upper()).encode("utf-16"))
    (eingabe / "KS_wartezeit.xml").write_text(_aufgabe_xml("Z:\\ganz\\woanders"), encoding="utf-8")        # nennt den alten Ort nie
    (eingabe / "KS-Worker-pr-tag.xml").write_text(_aufgabe_xml(str(alt)), encoding="utf-8")                # hat eine Vorlage
    p = lauf(*_args("erzeugen", a, tmp_path / "z", vorlagen_repo, codex_datei, alt), "--aufgaben-xml-ordner", eingabe)
    assert p.returncode == 0, p.stderr
    erg = json.loads(p.stdout)
    datei = tmp_path / "z" / "aufgaben_registriert" / "KS_kurzlebig.xml"
    text = datei.read_text(encoding="utf-8")
    assert text.startswith('<?xml version="1.0" encoding="UTF-8"?>') and "\r" not in text
    assert str(alt).upper() not in text.upper() and oa.ort_win(str(a)) + "\\scripts\\kurz.cmd" in text and oa.ort_win(str(a)) + "/Bau_System" in text
    assert (tmp_path / "z" / "aufgaben_registriert" / "KS_wartezeit.xml").exists()      # Runde 2: stabile Menge auch ohne Ortsbindung
    assert not (tmp_path / "z" / "aufgaben_registriert" / "KS-Worker-pr-tag.xml").exists()
    assert erg["registriert_status"] == {"KS_kurzlebig": "umzustellen", "KS_wartezeit": "im Soll"}
    zeile = [h for h in erg["handgriffe"] if 'tn "KS_kurzlebig"' in h["befehl"]]
    assert len(zeile) == 1
    assert zeile[0]["grund"] == "Aufgabe ohne Vorlage im Repo: ersetzt eine bestehende, Hans entscheidet"
    vorlage = [h for h in erg["handgriffe"] if 'tn "KS-Worker-pr-tag"' in h["befehl"]]
    assert len(vorlage) == 1
    assert vorlage[0]["grund"] == "Geplante Aufgabe: die Sitzung legt sie nach Hans' Ja im Chat selbst an"
    z = oa.ort_win(str(tmp_path / "z"))
    assert zeile[0]["befehl"] == 'schtasks /create /tn "KS_kurzlebig" /xml "%s\\aufgaben_registriert\\KS_kurzlebig.xml" /f' % z
    assert 'schtasks /query /tn "KS_kurzlebig" /xml > "%s\\sicherung\\KS_kurzlebig.xml"' % z in zeile[0]["sicherung"]
    assert zeile[0]["rueckweg"].startswith('schtasks /create /tn "KS_kurzlebig" /xml "%s\\sicherung\\KS_kurzlebig.xml" /f' % z)
    assert sum('tn "KS-Worker-pr-tag"' in h["befehl"] for h in erg["handgriffe"]) == 1     # nur die Vorlage, keine Doppelung
    # zweiter Lauf: Pruefen findet keine Abweichung an den registrierten Dateien
    p2 = lauf("pruefen", "--ort", a, "--ziel", tmp_path / "z", "--repo", vorlagen_repo, "--codex-datei", codex_datei,
              "--alt-ort", alt, "--aufgaben-xml-ordner", eingabe, "--json")
    assert not [x for x in json.loads(p2.stdout)["abweichungen"] if "aufgaben_registriert" in x]


def test_ort_ersetzen_laesst_ein_blosses_laufwerk_unberuehrt():
    """Fehler, den nur dieser Test faengt: der zweite Eintrag der Alt-Vorgabe (`G:/`) wuerde jeden Pfad auf dem Laufwerk umbiegen."""
    text, n = oa.ort_ersetzen("<C>Q:\\alt\\x</C><D>R:\\andere\\y</D>", ["Q:\\alt", "R:/"], "S:\\neu")
    assert n == 1 and text == "<C>S:\\neu\\x</C><D>R:\\andere\\y</D>"


def test_ort_ersetzen_nur_an_der_pfadgrenze():
    """Fehler, den nur dieser Test faengt: `Z:/alt_ort_backup/x` wurde zu `Z:/neu_backup/x` (Praefix-Treffer ohne Pfadgrenze)."""
    alt = ["Z:\\alt_ort"]
    for text in ("<A>Z:/alt_ort_backup/x</A>", "<A>Z:\\alt_ort2\\x</A>"):
        assert oa.ort_ersetzen(text, alt, "S:\\neu") == (text, 0)
    for text, soll in (("<A>Z:/alt_ort/x</A>", "<A>S:/neu/x</A>"), ("<A>z:\\ALT_ORT\\x</A>", "<A>S:\\neu\\x</A>"),
                       ("<A>Z:\\alt_ort</A>", "<A>S:\\neu</A>"), ('<A b="Z:/alt_ort">', '<A b="S:/neu">'),
                       ("<A>&quot;Z:/alt_ort&quot;</A>", "<A>&quot;S:/neu&quot;</A>"), ("<A>Z:/alt_ort\n</A>", "<A>S:/neu\n</A>")):
        assert oa.ort_ersetzen(text, alt, "S:\\neu") == (soll, 1)


@pytest.mark.skipif(not (shutil.which("powershell") or shutil.which("pwsh")),
                    reason="Der echte PowerShell-Parser fehlt auf dem Rechner (Umgebungsgrenze, keine Abschwaechung)")
def test_alle_erzeugten_ps1_dateien_parsen_ohne_fehler(tmp_path, vorlagen_repo, codex_datei):
    """Fehler, den nur dieser Test faengt: ein Platzhalter wie `<PROJEKT-ID>` im ausfuehrbaren Text (Umleitungs-Syntaxfehler in PowerShell)."""
    ort, _haupt = _git_system(tmp_path)
    proj = ort / "Bau_System.fremd" / "PROJ"
    (proj / "_haupt").mkdir(parents=True)
    git(proj / "_haupt", "init", "-q", "-b", "main")
    (proj / "_haupt" / "f.txt").write_text("x")
    git(proj / "_haupt", "add", "-A")
    git(proj / "_haupt", "commit", "-q", "-m", "s")
    git(proj / "_haupt", "worktree", "add", "-q", str(proj / "77"), "-b", "w77")
    assert lauf(*_args("erzeugen", ort, tmp_path / "z", vorlagen_repo, codex_datei, tmp_path / "alt")).returncode == 0
    ps1 = [os.path.join(w, f) for w, _d, fs in os.walk(str(tmp_path / "z")) for f in fs if f.endswith(".ps1")]
    assert len(ps1) >= 5
    ps = shutil.which("pwsh") or shutil.which("powershell")
    skript = tmp_path / "parse.ps1"
    skript.write_text("$n = 0\nforeach ($f in $args) { $e = $null; $t = $null\n"
                      "  [void][System.Management.Automation.Language.Parser]::ParseFile($f, [ref]$t, [ref]$e)\n"
                      "  foreach ($x in $e) { Write-Output ($f + ': ' + $x.Message); $n++ } }\nexit $n\n", encoding="utf-8")
    p = subprocess.run([ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(skript), *ps1],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120, **verborgen_kwargs())
    assert p.returncode == 0, p.stdout + p.stderr


def test_ohne_aufgaben_option_keine_registrierten_dateien_und_ein_hinweis(tmp_path, vorlagen_repo, codex_datei):
    """Fehler, den nur dieser Test faengt: Der Standardlauf fragte den echten Taskplaner (Test-/CI-Rechner-Abhaengigkeit)."""
    a, _b = _orte(tmp_path)
    p = lauf(*_args("erzeugen", a, tmp_path / "z", vorlagen_repo, codex_datei, tmp_path / "alt"))
    assert p.returncode == 0, p.stderr
    assert not (tmp_path / "z" / "aufgaben_registriert").exists()
    assert any("--aufgaben-abfragen" in h for h in json.loads(p.stdout)["hinweise"])


# --- Audit Bau 4 Runde 2: Schritt 0 je Grundkopie, Umgebungs-Klassen, stabile Aufgaben-Menge --------------------

def test_schritt0_nennt_hauptordner_und_jede_fremd_grundkopie(tmp_path, vorlagen_repo, codex_datei):
    """Fehler, den nur dieser Test faengt: Schritt 0 stellte nur den Bau-System-Hauptordner relativ; die Fremd-`_haupt`-Kopien
    behielten absolute Verweise auf den alten Ort und `anwenden` brach am neuen Ort ab."""
    a, _b = _orte(tmp_path)
    for proj in ("RTS-BR", "ZWEI"):
        (a / "Bau_System.fremd" / proj / "_haupt" / ".git").mkdir(parents=True)
    git(a / "Bau_System", "init", "-q")
    p = lauf(*_args("erzeugen", a, tmp_path / "z", vorlagen_repo, codex_datei, tmp_path / "alt"))
    assert p.returncode == 0, p.stderr
    erg = json.loads(p.stdout)
    pfade = {os.path.normpath(x["pfad"]): x["fremd"] for x in erg["schritt0"]}
    assert pfade == {str(a / "Bau_System"): False, str(a / "Bau_System.fremd" / "RTS-BR" / "_haupt"): True,
                     str(a / "Bau_System.fremd" / "ZWEI" / "_haupt"): True}
    zeilen = [h for h in erg["handgriffe"] if h["befehl"].startswith("python scripts/ks_ort_git.py anwenden --ja-echt")]
    assert len(zeilen) == 3 and sum(" --fremd" in h["befehl"] for h in zeilen) == 2
    assert all("--no-relative-paths" in h["rueckweg"] for h in zeilen)
    assert erg["handgriffe"][0]["befehl"].startswith("python scripts/ks_ort_git.py anwenden")     # Schritt 0 steht zuerst


def test_rezept_klasse_ausserhalb_prueft_home_und_baut_nur_bei_bedarf_neu():
    """Fehler, den nur dieser Test faengt: der Umzug auf demselben Rechner baute `C:\\ks-runner-py` neu (Rezept brach an der
    Existenz-Sperre ab) statt nur `home` der pyvenv.cfg zu pruefen."""
    t = "\n".join(oa.rezept_klasse(r"C:\ks-runner-py", ("-r", "x/req.txt"), oa.KLASSE_AUSSEN))
    assert "pyvenv.cfg" in t and "home" in t and "$bleibt" in t
    assert t.index("if (-not $bleibt)") < t.index("uv venv")          # Neuaufbau nur im Zweig `home fehlt`
    assert "Rename-Item" in t and ".alt" in t and "Remove-Item" not in t


def test_rezept_klasse_unter_ort_benennt_mitkopierte_umgebung_rueckholbar_um():
    """Fehler, den nur dieser Test faengt: eine mitkopierte `_jev_venv` blockierte das Rezept (Existenz-Sperre), Loeschen war
    der einzige Ausweg."""
    t = "\n".join(oa.rezept_klasse(r"X:\ort\Bau_System.fremd\RTS-BR\_jev_venv", ("-r", "x/req.txt"), oa.KLASSE_UNTER))
    assert t.index("Rename-Item") < t.index("uv venv")
    assert "existiert schon" in t and "Remove-Item" not in t
    klassen = [u[3] for u in oa.umgebungen("X:/o/Bau_System", "X:/o/Bau_System.fremd")]
    assert klassen == [oa.KLASSE_AUSSEN, oa.KLASSE_AUSSEN, oa.KLASSE_UNTER]


@pytest.mark.skipif(not (shutil.which("powershell") or shutil.which("pwsh")),
                    reason="Rezept ist PowerShell; ohne PowerShell auf dem Rechner nicht ausfuehrbar (Umgebungsgrenze, keine Abschwaechung)")
def test_rezept_unter_ort_zweiter_lauf_aendert_nichts(tmp_path):
    """Fehler, den nur dieser Test faengt: der zweite Lauf des Rezepts benannte die schon neu gebaute Umgebung erneut zu `.alt`
    um (oder brach an `.alt existiert schon` ab), statt sie zu uebersparen."""
    ps = shutil.which("pwsh") or shutil.which("powershell")
    pfad = str(tmp_path / "Bau_System.fremd" / "RTS-BR" / "_jev_venv")
    req = tmp_path / "req.txt"
    req.write_text("", encoding="utf-8")
    skript = tmp_path / "rezept.ps1"
    skript.write_text("\n".join(oa.rezept_klasse(pfad, ("-r", str(req).replace("\\", "/")), oa.KLASSE_UNTER)) + "\n", encoding="utf-8")

    def laufen():
        return subprocess.run([ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(skript)],
                              capture_output=True, text=True, timeout=300, **verborgen_kwargs())

    p1 = laufen()
    assert p1.returncode == 0, p1.stdout + p1.stderr
    cfg = os.path.join(pfad, "pyvenv.cfg")
    vorher = os.stat(cfg).st_mtime_ns
    p2 = laufen()
    assert p2.returncode == 0, p2.stdout + p2.stderr
    assert "uebersprungen" in p2.stdout
    assert not os.path.exists(pfad + ".alt") and os.stat(cfg).st_mtime_ns == vorher


def _lauf_aufgaben(tmp_path, vorlagen_repo, codex_datei, xml_ordner, ziel):
    a = tmp_path / "ort_a"
    p = lauf(*_args("pruefen", a, ziel, vorlagen_repo, codex_datei, tmp_path / "alt_ort_q"), "--aufgaben-xml-ordner", xml_ordner)
    return json.loads(p.stdout)


def test_aufgabenmenge_ist_vor_und_nach_der_registrierung_gleich_nur_der_status_wechselt(tmp_path, vorlagen_repo, codex_datei):
    """Fehler, den nur dieser Test faengt: nach erfolgreicher Registrierung (XML nennt den alten Ort nicht mehr) fiel die Aufgabe
    aus Soll und Handgriff-Liste, `pruefen` meldete danach eine Abweichung."""
    a, _b = _orte(tmp_path)
    alt = tmp_path / "alt_ort_q"
    vorher, nachher = tmp_path / "vor", tmp_path / "nach"
    for o in (vorher, nachher):
        o.mkdir()
    (vorher / "KS_kurzlebig.xml").write_text(_aufgabe_xml(str(alt)), encoding="utf-8")
    (nachher / "KS_kurzlebig.xml").write_text(_aufgabe_xml(str(a)), encoding="utf-8")        # schon umgestellt
    ev = _lauf_aufgaben(tmp_path, vorlagen_repo, codex_datei, vorher, tmp_path / "z")
    en = _lauf_aufgaben(tmp_path, vorlagen_repo, codex_datei, nachher, tmp_path / "z")
    assert oa.handgriff_tabelle(ev["handgriffe"]) == oa.handgriff_tabelle(en["handgriffe"])
    assert any('tn "KS_kurzlebig"' in h["befehl"] for h in en["handgriffe"])
    assert ev["registriert_status"] == {"KS_kurzlebig": "umzustellen"} and en["registriert_status"] == {"KS_kurzlebig": "im Soll"}


def test_registrierte_aufgabe_ohne_alten_ort_bleibt_im_soll_als_ist_xml(tmp_path, vorlagen_repo, codex_datei):
    """Fehler, den nur dieser Test faengt: Aufgaben ohne Ortsbindung wurden aus der stabilen KS_-Menge ausgeschlossen."""
    a, _b = _orte(tmp_path)
    eingabe = tmp_path / "xml_in"
    eingabe.mkdir()
    (eingabe / "KS_wartezeit.xml").write_text(_aufgabe_xml("Z:\\ganz\\woanders"), encoding="utf-8")
    p = lauf(*_args("erzeugen", a, tmp_path / "z", vorlagen_repo, codex_datei, tmp_path / "alt_ort_q"), "--aufgaben-xml-ordner", eingabe)
    assert p.returncode == 0, p.stderr
    datei = tmp_path / "z" / "aufgaben_registriert" / "KS_wartezeit.xml"
    assert "Z:\\ganz\\woanders\\scripts\\kurz.cmd" in datei.read_text(encoding="utf-8")
    assert json.loads(p.stdout)["registriert_status"] == {"KS_wartezeit": "im Soll"}


# Etappe 6.1: Gefangener Fehler vor Bau: kein Schritt legt die installierte
# Kopie an oder prueft sie. Betroffene Stellen und Abhaengigkeiten:
# oa.plane/abweichungen/git_anwenden/main -> wurzeln.systemorte.installierte_kopie,
# og.git_lauf und og._echte_hauptordner; CLI/Protokoll -> Doku 11v und diese Tests.
# Weitere Konfiguration, Hooks, Kern und Umgebungs-Schalter: leer.
@pytest.fixture
def install_quelle(tmp_path):
    quelle = tmp_path / "ks-bau.git"
    seed = tmp_path / "seed"
    seed.mkdir()
    git(seed, "init", "-q", "-b", "main")
    (seed / "inhalt.txt").write_text("ks-bau\n", encoding="utf-8")
    git(seed, "add", ".")
    git(seed, "commit", "-q", "-m", "testquelle")
    git(tmp_path, "clone", "--bare", str(seed), str(quelle))
    return quelle


@pytest.fixture
def install_welt(tmp_path, vorlagen_repo, codex_datei, install_quelle, monkeypatch):
    ort, _ = _orte(tmp_path)
    monkeypatch.setattr(oa, "KS_BAU_URL", str(install_quelle), raising=False)
    ziel = tmp_path / "z"
    basis = ["--ort", str(ort), "--ziel", str(ziel), "--repo", str(vorlagen_repo),
             "--codex-datei", codex_datei, "--alt-ort", str(tmp_path / "alt"), "--json"]
    return ort, ziel, ort / oa.wurzeln.INSTALLIERT_NAME, basis


# Nachbesserung 3: Nach fehlgeschlagenem Klon bleibt heute ein leerer Ordner,
# der jeden weiteren Lauf blockiert. Betroffene Stellen und Abhaengigkeiten:
# oa.git_anwenden -> og.git_lauf, oa.installierte_pruefen, os.rename;
# oa.main -> Ueberlappungspruefung, CLI-Fehlerausgabe, Protokoll; Doku 11v.
# Konfiguration, Hooks, Kern und neue Umgebungs-Schalter: leer.
# T61-9: naechster T61-1 prueft nur Erfolg; nur T61-9 faengt den Rest nach Fehler.
# T61-10: naechster test_ziel_im_echten_hauptordner_wird_verweigert schuetzt
# den Hauptordner, nicht die Ueberlappung von --ziel mit der installierten Kopie.
def test_t61_9_klon_fehlschlag_ohne_rest_weiter_fehlend(install_welt, tmp_path, capsys):
    """Faengt Klon-Fehlschlag ohne Rest, nicht Abbruch mitten im Netz-Transfer."""
    ort, _ziel, kopie, basis = install_welt
    # Unerreichbare lokale Herkunft: echter Git-Fehler ohne Netz oder Anmeldung.
    args = [*basis, "--ks-bau-url", str(tmp_path / "nicht-vorhanden.git")]
    assert oa.main(["anwenden", *args]) == 2
    assert "Klon fehlgeschlagen" in capsys.readouterr().err
    assert not os.path.lexists(kopie)
    assert list(ort.glob(kopie.name + ".anlage-*")) == []
    assert oa.main(["pruefen", *args]) == 1
    erg = json.loads(capsys.readouterr().out)
    kopie_befunde = [s for s in erg["abweichungen"] if s.startswith("Installierte Kopie ")]
    assert len(kopie_befunde) == 1 and kopie_befunde[0].endswith(": fehlt")
    assert "kein Git" not in kopie_befunde[0]
    assert not os.path.lexists(kopie)


def test_t61_10_ziel_unter_kopie_bricht_vor_klon_ab(install_welt, capsys):
    """Faengt die Pfad-Ueberlappung; T61-5 prueft stattdessen den echten Ort."""
    ort, ziel, kopie, basis = install_welt
    vorher = _baum(ort), sorted(p.relative_to(ort).as_posix() for p in ort.rglob("*"))
    assert oa.main(["anwenden", *basis, "--ziel", str(kopie / "unterziel")]) == 2
    assert "--ziel und installierte Kopie duerfen sich nicht ueberlappen" in capsys.readouterr().err
    assert not os.path.lexists(kopie) and not ziel.exists()
    assert (_baum(ort), sorted(p.relative_to(ort).as_posix() for p in ort.rglob("*"))) == vorher


def test_t61_1_anwenden_klont_fehlende_kopie(install_welt, install_quelle, capsys):
    ort, ziel, kopie, basis = install_welt
    assert oa.main(["anwenden", *basis]) == 0
    erg = json.loads(capsys.readouterr().out)
    assert (kopie / "inhalt.txt").read_text(encoding="utf-8") == "ks-bau\n"
    assert git(kopie, "remote", "get-url", "origin").stdout.strip() == str(install_quelle)
    assert git(kopie, "branch", "--show-current").stdout.strip() == "main"
    assert any("clone" in s and kopie.as_posix() in oa.ort_slash(s) for s in erg["git_schritte"])
    log = json.loads((ziel / "protokoll.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert log["git_schritte"] == erg["git_schritte"]
    assert oa.ort_slash(erg["ableitung"]["installierte_kopie"]) == kopie.as_posix()


def test_t61_2_pruefen_meldet_fehlende_kopie_ohne_schreiben(install_welt, capsys):
    ort, ziel, kopie, basis = install_welt
    assert oa.main(["erzeugen", *basis]) == 0
    capsys.readouterr()
    vorher = _baum(ort), _baum(ziel)
    assert oa.main(["pruefen", *basis]) == 1
    erg = json.loads(capsys.readouterr().out)
    assert any("Installierte Kopie" in s and "fehlt" in s for s in erg["abweichungen"])
    assert (_baum(ort), _baum(ziel)) == vorher
    assert not kopie.exists()


def test_t61_8_mehrdeutiger_origin_bleibt_unberuehrt(install_welt, install_quelle, capsys):
    """Audit Runde 2: T61-4 ohne_origin faengt keine zwei origin-URLs (--get-all)."""
    ort, ziel, kopie, basis = install_welt
    git(ort, "clone", "--branch", "main", str(install_quelle), str(kopie))
    # Beide URLs entsprechen dem Soll: --get allein wuerde die Mehrdeutigkeit verbergen.
    git(kopie, "config", "--add", "remote.origin.url", str(install_quelle))
    assert git(kopie, "config", "--local", "--get-all", "remote.origin.url").stdout.splitlines() == [
        str(install_quelle), str(install_quelle),
    ]
    (kopie / "eigen.txt").write_text("bleibt", encoding="utf-8")
    assert oa.main(["erzeugen", *basis]) == 0
    capsys.readouterr()
    vorher = _baum(ort), _baum(ziel)
    assert oa.main(["pruefen", *basis]) == 1
    erg = json.loads(capsys.readouterr().out)
    assert any("Installierte Kopie" in s and "mehrdeutig" in s for s in erg["abweichungen"])
    assert (_baum(ort), _baum(ziel)) == vorher
    assert oa.main(["anwenden", *basis]) == 1
    erg = json.loads(capsys.readouterr().out)
    assert any("Installierte Kopie" in s and "mehrdeutig" in s for s in erg["abweichungen"])
    assert (_baum(ort), _baum(ziel)) == vorher


def test_t61_3_passende_kopie_idempotent(install_welt, install_quelle, capsys):
    _ort, _ziel, kopie, basis = install_welt
    git(kopie.parent, "clone", "--branch", "main", str(install_quelle), str(kopie))
    vorher = _baum(kopie)
    for _ in range(2):
        assert oa.main(["anwenden", *basis]) == 0
        assert json.loads(capsys.readouterr().out)["git_schritte"] == []
        assert _baum(kopie) == vorher
    assert oa.main(["pruefen", *basis]) == 0


@pytest.mark.parametrize("zustand,grund", [
    ("ohne_git", "kein Git"), ("falscher_origin", "origin"),
    ("anderer_branch", "main"), ("detached", "main"), ("ohne_origin", "origin"),
    ("kaputtes_git", "Git"), ("datei", "kein Git"),
])
def test_t61_4_abweichender_ordner_bleibt_unberuehrt(install_welt, install_quelle, capsys, zustand, grund):
    _ort, _ziel, kopie, basis = install_welt
    if zustand == "datei":
        kopie.write_text("bleibt", encoding="utf-8")
    elif zustand in ("ohne_git", "kaputtes_git"):
        kopie.mkdir()
        if zustand == "kaputtes_git":
            (kopie / ".git").mkdir()
    else:
        git(kopie.parent, "clone", "--branch", "main", str(install_quelle), str(kopie))
        if zustand == "falscher_origin":
            git(kopie, "remote", "set-url", "origin", "falsch")
        elif zustand == "anderer_branch":
            git(kopie, "checkout", "-b", "anders")
        elif zustand == "ohne_origin":
            git(kopie, "remote", "remove", "origin")
        else:
            git(kopie, "checkout", "--detach")
    if zustand != "datei":
        (kopie / "eigen.txt").write_text("bleibt", encoding="utf-8")
    def inhalt():
        return kopie.read_bytes() if zustand == "datei" else _baum(kopie)
    vorher = inhalt()
    assert oa.main(["erzeugen", *basis]) == 0
    capsys.readouterr()
    assert oa.main(["pruefen", *basis]) == 1
    erg = json.loads(capsys.readouterr().out)
    assert any("Installierte Kopie" in s and grund in s for s in erg["abweichungen"])
    assert oa.main(["anwenden", *basis]) == 1
    assert grund in capsys.readouterr().out
    assert inhalt() == vorher


def test_t61_5_echter_ort_ohne_ja_echt_klont_nicht(install_welt, monkeypatch, capsys):
    ort, _ziel, kopie, basis = install_welt
    # Systemgrenze durch tmp ersetzen; absichtlich KEIN .git im Hauptordner:
    # der Kopie-Schutz muss unabhaengig von vorhandenen Git-Zielen greifen.
    monkeypatch.setattr(og, "_echte_hauptordner", lambda: {og._norm(str(ort / "Bau_System"))})
    assert oa.main(["anwenden", *basis]) == 2
    assert "--ja-echt" in capsys.readouterr().err
    assert not kopie.exists()


def test_t61_6_git_pruefung_nicht_ausfuehrbar_bleibt_unberuehrt(install_welt, install_quelle, monkeypatch, capsys):
    """Audit 4: T61-4 prueft Git-Fehlercodes, nicht eine Ausnahme von git_lauf."""
    ort, ziel, kopie, basis = install_welt
    git(ort, "clone", "--branch", "main", str(install_quelle), str(kopie))
    assert oa.main(["erzeugen", *basis]) == 0
    capsys.readouterr()
    vorher = _baum(ort), _baum(ziel)

    def nicht_ausfuehrbar(*args, **kwargs):
        raise OSError("Git-Testausfall")

    monkeypatch.setattr(og, "git_lauf", nicht_ausfuehrbar)
    assert oa.main(["pruefen", *basis]) == 1
    assert "Git-Pruefung nicht ausfuehrbar: Git-Testausfall" in capsys.readouterr().out
    assert oa.main(["anwenden", *basis]) == 1
    assert "Git-Pruefung nicht ausfuehrbar: Git-Testausfall" in capsys.readouterr().out
    assert (_baum(ort), _baum(ziel)) == vorher


def test_pruefen_haengt_nicht_an_orca_dateien(tmp_path, vorlagen_repo, monkeypatch):
    """Ohne `--codex-datei` wird nur die System-Datei geprueft; Orca-Inhalte aendern nichts."""
    heim, appdata = tmp_path / "heim", tmp_path / "appdata"
    (heim / ".codex").mkdir(parents=True)
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(heim))
    monkeypatch.setenv("APPDATA", str(appdata))
    klon = str(tmp_path / "fremd" / "ks-bau" / "_haupt")
    vorher = oa.codex_trockenlauf(str(vorlagen_repo), klon, None)
    orca = appdata / "orca" / "codex-runtime-home" / "home"
    orca.mkdir(parents=True)
    (orca / "hooks.json").write_text("{kaputt", encoding="utf-8")
    nachher = oa.codex_trockenlauf(str(vorlagen_repo), klon, None)
    assert json.loads(nachher)["exit"] == 0, nachher
    assert nachher == vorher


# --- T6109 E5: Vorgabe des Trockenlaufs und Checkliste nennen die System-Datei -----------------------------

def test_schutz_vorrichtung_greift_ort_abgleich(tmp_path):
    """Ohne Umbiegen zeigten beide Orte ins echte System bzw. Konto; der Test liest und schreibt nichts."""
    from scripts import codex_haken_einrichten as einrichter
    assert tmp_path in einrichter.system_datei().parents
    for pfad, _gattung in einrichter.codex_dateien():
        assert tmp_path in pfad.parents


def test_trockenlauf_vorgabe_ist_system_datei(tmp_path, vorlagen_repo, monkeypatch):
    benutzer = tmp_path / "_konto" / "heim" / ".codex" / "hooks.json"
    benutzer.parent.mkdir()
    benutzer.write_text("{kaputt", encoding="utf-8")   # wuerde sie geprueft, endete der Lauf mit Exit 2
    system = tmp_path / "_konto" / "programdata" / "OpenAI" / "Codex" / "hooks.json"
    klon = str(tmp_path / "fremd" / "ks-bau" / "_haupt")
    j = json.loads(oa.codex_trockenlauf(str(vorlagen_repo), klon, None))
    assert j["exit"] == 0, j
    assert Path(j["befehl"][-1]) == system and j["befehl"][1:3] == ["--ohne-diff", "--datei"]
    assert not system.exists()
    monkeypatch.setenv("ProgramData", "")
    j = json.loads(oa.codex_trockenlauf(str(vorlagen_repo), klon, None))
    assert j["exit"] is None and "ProgramData" in j["ausgabe"]


def test_checkliste_codex_nennt_system_datei_und_neue_shell():
    zeilen = oa.handgriffe("X:\\ort", "Z:\\ziel", [], "X:\\ort\\Bau_System")
    (h,) = [z for z in zeilen if "codex_haken_einrichten.py" in z["befehl"]]
    assert "System-Datei" in h["grund"] and "Benutzer-Dateien" in h["grund"]
    assert "nur die System-Datei" in h["vorbereitet"]
    assert "KS_SYSTEM_ORT" in h["vorbereitet"] and "neue Shell" in h["vorbereitet"]
    assert "System-Datei beiseitelegen" in h["rueckweg"] and "Benutzer-Dateien" in h["rueckweg"]
    assert "bestand sie schon: ihre Sicherungskopie" in h["rueckweg"]
    assert "~/.codex" not in " ".join(h.values())  # benutzerpfad-ok: prueft nur, dass der Text den Pfad nicht nennt
