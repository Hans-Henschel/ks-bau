"""Verbraucher der Ticket-Ordner und Grundkopien am alten und am neuen Ort.

Testgrenze: faengt uebergangene neue Ordner und verwechselte Orte; faengt nicht die echte Orca-, Pi-
und Codex-App, andere Rechner und alte Programm-Fassungen. Alles in tmp_path mit gesetztem
KS_SYSTEM_ORT.
"""
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest

import brief_preflight as bp
import cockpit_quellen as cq
import code_bild as cb
import codex_haken_einrichten as che
import fenster_messen as fm
import gate_vorflug as gv
import graph_prototype_w_graph2 as g
import herzschlag as hz
import ks_aussen_bindungen as ab
import ks_claude_verlauf as cv
import ks_ort_git as og
import langfuse_bewertung as lb
import langfuse_verlust_bericht as lvb
import messdaten_raeumen as mr
import orca_ticket as ot
import orte
import pruef_runden
import session_label as sl
import sitzungs_verbrauch as sv
import ticket_sitzung as ts
import uebergabe_ziel as uz
import wurzeln as w
from start_hilfe import verborgen_kwargs
from tests import test_ks_einrichten as te
from tests.test_umzug_zwei_orte import auf_welt_am_ort, sperren, wirkungen
from tests.test_wurzeln_ticket_papier import baum, git, repo

venv_vorlage, einrichtung = te.venv_vorlage, te.welt      # Attrappen der Einrichtung unter eigenem Namen

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Wurzel-, Zweig- und Baum-Logik ist nur an echten Git-Baeumen belegt",
    zustaendig="W-KSBAU-6",
)

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture
def ort(tmp_path, monkeypatch):
    for namen in (w.ENV_PAPIER_ROOT, w.ENV_STATE_ROOT, w.ENV_WORKSPACE_ROOT, w.ENV_ARBEITSORDNER_DACH,
                  w.ENV_FREMD_ORDNER, w.ENV_SYSTEM_ORT):
        for name in namen:
            monkeypatch.delenv(name, raising=False)
    for name in ("KS_WORKTREES_ROOT", "KS_TICKET_WORKTREES"):
        monkeypatch.delenv(name, raising=False)
    wert = tmp_path.resolve()
    monkeypatch.setenv("KS_SYSTEM_ORT", str(wert))
    return wert


def ordner(*teile):
    pfad = Path(*teile)
    pfad.mkdir(parents=True, exist_ok=True)
    return pfad


def gleich(a, b):
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


def test_plan_wurzel_findet_papier_am_neuen_ort(ort):
    haupt = repo(ort / "Bau_System")
    klon = repo(ort / "Bau_System.fremd" / "ks-bau" / "_haupt")
    ticket = baum(klon, ort / "ks-bau" / "9102")
    papier = baum(haupt, ort / "kalter-stern" / "9102")
    g._PLAN_WURZEL_CACHE.clear()
    state = {"workspace_root": str(ticket)}
    assert gleich(g.plan_wurzel(state), papier)
    git(papier, "checkout", "-b", "anderer-zweig")          # gemerkter Erfolg darf nicht weiter gelten
    with pytest.raises(g._wurzeln.WurzelFehler):
        g.plan_wurzel(state)


def test_herzschlag_findet_ordner_an_beiden_orten(ort, monkeypatch):
    alt_dach, neu_dach = ort / "Bau_System.worktrees", ort / "ks-bau"
    ordner(neu_dach, "7")
    monkeypatch.setattr(hz, "_orca_weg", lambda: ["orca"])
    monkeypatch.setattr(hz, "_lauf", lambda *a, **k: SimpleNamespace(stdout="[]"))
    monkeypatch.setattr(hz, "_sitzung_waehlen", lambda agenten, alt_chats=(): "sid")
    assert hz._sitzung_fuer("7") == ("sid", None)
    ordner(alt_dach, "7")
    with pytest.raises(hz.HerzschlagFehler) as fehler:
        hz._sitzung_fuer("7")
    assert "beiden Orten" in str(fehler.value)

    for pfad in (neu_dach / "_haupt", neu_dach / "8", alt_dach / "9"):
        (ordner(pfad) / "Auftrag.md").write_text("## Rolle\nPlaner: Probe\n", encoding="utf-8")
    agenten = [{"hostId": "local", "worktreeId": "r::" + str(p)} for p in (neu_dach / "8", alt_dach / "9")]
    monkeypatch.setattr(hz, "_agenten_aus_json", lambda daten: agenten)
    monkeypatch.setattr(hz, "_sitzung_waehlen", lambda a, alt_chats=(): "sid" if a else None)
    lokal, fehlerliste = hz._planer_sitzungen()
    assert sorted(lokal) == ["8", "9"] and fehlerliste == {}
    (ordner(alt_dach, "8") / "Auftrag.md").write_text("## Rolle\nPlaner: Probe\n", encoding="utf-8")
    lokal, fehlerliste = hz._planer_sitzungen()
    assert sorted(lokal) == ["9"] and list(fehlerliste) == ["8"]

    # Ohne Einstellung: Lage aus Orca; Papier-Ordner zaehlen nicht als Klon, `_haupt` ist kein Projekt-Dach.
    monkeypatch.delenv("KS_SYSTEM_ORT")
    identitaet = {"canonicalKey": ot.KS_KENNUNG}
    repos = [{"path": str(ort / "kalter-stern" / "_haupt"), "gitRemoteIdentity": identitaet},
             {"path": str(ort / "kalter-stern" / "5"), "gitRemoteIdentity": identitaet}]
    monkeypatch.setattr(hz, "_lauf",
                        lambda *a, **k: SimpleNamespace(stdout=json.dumps({"repos": repos})))
    assert gleich(hz._dach_aus_lage(), alt_dach)


def test_berichte_zaehlen_beide_daecher(ort, monkeypatch, tmp_path):
    alt_dach, neu_dach = ort / "Bau_System.worktrees", ort / "ks-bau"
    alt, neu = ordner(alt_dach, "7"), ordner(neu_dach, "8")
    klon = ordner(neu_dach, "_haupt")
    fremd = ordner(neu_dach, "9")                            # nicht von git gefuehrt
    for start in (alt, neu):
        monkeypatch.setattr(lvb, "_REPO_ROOT", start)
        git_stand = ([klon, alt, neu], None)
        assert sorted(s for _p, s in lvb.worktrees(git_stand) if s) == ["ticket-7", "ticket-8"]
        assert [p for p, _g in lvb.ticket_ordner_meldungen(git_stand)] == [str(fremd)]
        zaehlung = lvb.ticket_ordner_zaehlung(lvb.worktrees(git_stand), {"mitschriften": [], "bau_berichte": []})
        assert len(zaehlung) == 2

    # Verbrauch: Ordner am neuen Ort; weggeraeumt entscheidet die vorhandene Mitschrift.
    projekte = ordner(tmp_path, "projekte")
    monkeypatch.setenv("KS_CLAUDE_PROJECTS_DIR", str(projekte))
    gelesen = []
    leer = {"unlesbar": 0, "dateien_unlesbar": 0, "zeilen_offen": 0, "offen": []}
    monkeypatch.setattr(sv, "lesen", lambda o, **k: gelesen.append(o) or dict(leer))
    assert sv.main(["8"]) == 0 and gleich(gelesen[-1], neu)
    neu.rmdir()
    name = "".join(c if c.isalnum() or c == "-" else "-" for c in str(neu).replace("\\", "/"))
    ordner(projekte, name)
    assert sv.main(["8"]) == 0 and gleich(gelesen[-1], neu)

    # Transkript: der Ordner ist weg, die Mitschrift liegt unter dem Namen des neuen Orts.
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path / "home"))
    monkeypatch.setenv("KS_TICKET_WORKTREES", str(alt_dach))
    verlauf = ordner(tmp_path, "home", ".claude", "projects", cv.kodiere(str(neu)))
    (verlauf / "s1.jsonl").write_text("{}\n", encoding="utf-8")
    for sitzung in (None, "s1"):
        datei = cb.transkript_datei(SimpleNamespace(datei=None, sitzung=sitzung, ticket=8))
        assert datei == verlauf / "s1.jsonl"
    monkeypatch.delenv("KS_TICKET_WORKTREES")

    # Cockpit: Quittungen aus beiden Daechern.
    ordner(neu)
    ordner(ort, "Bau_System", "_runtime")
    daten = cq.graph()
    assert daten["worktrees"] == 4                           # 7, 8, 9, _haupt

    # Stichprobe: Verweis auf einen Ticket-Ordner neuer Form faellt aus, der Repo-Name nicht.
    def pool(text):
        fall = {"expected": {"verdict": "GO"}, "metadata": {"stand": "sauber", "commit": "x"},
                "input": {"papier": [{"text": text}]}}
        monkeypatch.setattr(lb, "_landungs_pruefer", lambda git: lambda commit: None)
        return len(lb.stichprobe_pool([fall])[0])

    assert pool("siehe C:\\x\\ks-bau\\8\\a.py") == 0
    assert pool("siehe /srv/x/kalter-stern/8") == 0
    assert pool("konto/ks-bau und C:/x/ks-bau/_haupt, C:/x/ks-bau-installiert/a") == 1


def test_repo_marker_und_sitzungsname_neue_form(ort):
    ticket = ordner(ort, "ks-bau", "8")
    # Nur die Pfad-Marker: das Stichwort `pytest` steht in jedem Wegwerf-Pfad und verdeckte sie.
    marker = tuple(m for m in fm.repo_marker(ticket) if "/" in m and not m.endswith("/"))

    def klasse(pfad):
        return fm.ordne_zu([{"name": "python.exe", "cmdline": ["python", str(pfad)]}], marker)

    for pfad in (ticket / "a.py", ort / "ks-bau" / "9" / "a.py", ort / "kalter-stern" / "_haupt" / "a.py",
                 ort / "Bau_System" / "a.py"):
        assert klasse(pfad) == "repo", pfad
    assert klasse(ort / "spiel" / "a.exe") == "unzugeordnet"

    assert sl.set_from_cwd(str(ort / "ks-bau" / "_haupt")) == "main"
    assert sl.set_from_cwd(str(ort / "kalter-stern" / "_haupt" / "docs")) == "main"
    assert sl.set_from_cwd(str(ticket)) == "??"
    assert sl.set_from_cwd(str(ort / "Bau_System.fremd" / "ks-bau" / "_haupt")) == "??"

    for token in ("C:/x/ks-bau/_haupt", "C:\\x\\ks-bau\\12\\a.py", "C:/x/kalter-stern/_haupt/y",
                  "C:/x/kalter-stern/12"):
        assert ab._system_token(token), token
    for token in ("C:/x/ks-bau-installiert/a", "C:/x/ks-bau/abc", "C:/x/kalter-stern"):
        assert not ab._system_token(token), token


def test_verlauf_genau_dieser_ordner(tmp_path):
    projekte = tmp_path / "projekte"
    alt, neu = "C:/x/Bau_System", "C:/x/kalter-stern/_haupt"
    for pfad in (alt, alt + ".worktrees/7", alt + ".fremd/ks-bau/_haupt"):
        ordner(projekte, cv.kodiere(pfad))
    assert len(cv.plan(str(projekte), alt, neu)) == 3
    assert [e["alt"] for e in cv.plan(str(projekte), alt, neu, genau=True)] == [cv.kodiere(alt)]
    # Die Sperre "neuer Ort im alten Ort" schuetzt nur die Praefix-Suche.
    with pytest.raises(cv.VerlaufFehler):
        cv.plan(str(projekte), alt, alt + "/_haupt")
    assert len(cv.plan(str(projekte), alt, alt + "/_haupt", genau=True)) == 1
    basis = ["--alt-ort", alt, "--neu-ort", neu, "--projekte", str(projekte), "--genau"]
    assert cv.main(["pruefen", *basis]) == 0
    assert cv.main(["kopieren", *basis]) == 0
    assert sorted(p.name for p in projekte.iterdir()) == sorted(
        [cv.kodiere(x) for x in (alt, neu, alt + ".worktrees/7", alt + ".fremd/ks-bau/_haupt")])


def test_ort_als_parameter_ordner_ausserhalb_der_grundkopie(ort, capsys):
    haupt = repo(ort / "kalter-stern" / "_haupt")
    baum(haupt, ort / "Bau_System.worktrees" / "9102")
    assert og.probleme(str(haupt)) == []
    enger = str(ort / "kalter-stern")
    assert any("ausserhalb des Orts" in p for p in og.probleme(str(haupt), ort=enger))
    with pytest.raises(og.OrtGitFehler):
        og.anwenden(str(haupt), ja_echt=True, hooks=False, ort=enger)
    assert og.main(["pruefen", "--hauptordner", str(haupt), "--ort", enger, "--fremd", "--json"]) == 1
    assert "ausserhalb des Orts" in capsys.readouterr().out
    # Fremd-Projekt unter der Ablage: die Vorgabe bleibt der Projekt-Ordner.
    fremd = repo(ort / "Bau_System.fremd" / "spiel" / "_haupt")
    baum(fremd, ort / "woanders" / "9102")
    assert any("ausserhalb des Orts" in p for p in og.probleme(str(fremd)))


def test_codex_einstieg_nach_umbenennen(ort):
    haupt = repo(ort / "Bau_System")
    ordner(haupt, "agents")
    ordner(ort, "Bau_System.fremd")
    klon = repo(ort / "ks-bau" / "_haupt")
    ticket = baum(klon, ort / "ks-bau" / "9102")
    einstieg = ordner(haupt, "scripts", "hooks") / "codex_user_einstieg.py"
    shutil.copyfile(REPO / "scripts/hooks/codex_user_einstieg.py", einstieg)
    for name in ("wurzeln.py", "code_root.py"):
        shutil.copyfile(REPO / "scripts" / name, haupt / "scripts" / name)
    ziel = ordner(ticket, "scripts", "hooks") / "codex_gate_adapter.py"
    ziel.write_text("import sys\nsys.exit(7)\n", encoding="utf-8")
    p = subprocess.run([sys.executable, str(einstieg), "gate"],
                       input=json.dumps({"cwd": str(ticket)}).encode("utf-8"),
                       capture_output=True, timeout=60, **verborgen_kwargs())
    assert p.returncode == 7, p.stderr


def test_orts_liste_kennt_neue_ordner(ort, monkeypatch, tmp_path):
    monkeypatch.setenv("KS_ABLAGE_ORDNER", str(tmp_path / "ablage"))
    liste = orte.laden(REPO / "config" / "orte.json")
    for name in ("ks-bau", "kalter-stern", "_betrieb", "Bau_System", "Bau_System.worktrees", "Bau_System.fremd"):
        befund = orte.beurteile(str(ort / name), liste=liste)
        assert befund is not None and befund["gelistet"], name
    assert liste["zwecke"]["mess"] == "<Ort>/Bau_System.messung"


def test_messdaten_beleg_aus_papier_am_neuen_ort(ort, monkeypatch, tmp_path):
    dach, ablage = ort / "Bau_System.worktrees", ort / "Bau_System.fremd"
    fremd = ablage / "RTS-BR"
    ordner(fremd, "7")
    ordner(dach, "7", "_runtime")
    papiere_soll = [ordner(ablage, "kalter-stern", "7"), ordner(ort, "kalter-stern", "7")]
    steuer_neu = [ordner(ort, "ks-bau", "7"), ordner(ort, "ks-bau", "8")]     # 8 steht nur am neuen Ort
    paper_8 = ordner(ort, "kalter-stern", "8")
    klon = repo(ort / "ks-bau" / "_haupt")                   # umbenannt; Quelle nur mit Git und Adresse
    git(klon, "remote", "add", "origin", "https://github.com/o/ks-bau.git")
    repos = [(ort / "Bau_System", "o/kalter-stern"), (fremd / "_haupt", "o/RTS-BR")]

    tickets = mr._tickets_orte({"7", "8"}, fremd, dach)
    for nr, neu in zip(("7", "8"), steuer_neu):
        assert neu in tickets.quellen[nr]
    raeumziele = [Path(p) for ws in tickets.values() for p in ws]
    assert raeumziele and not [p for p in raeumziele for neu in (ort / "ks-bau", ort / "kalter-stern")
                               if p.is_relative_to(neu)]                      # neuer Ort nie Raeum-Ziel
    papiere, mit_klon = mr.zusatzquellen(tickets, repos)
    assert papiere["7"] == papiere_soll and papiere["8"] == [paper_8]
    assert (klon, "o/ks-bau") in mit_klon

    gelesen = []
    monkeypatch.setattr(mr, "belege_bauen",
                        lambda r, arbeit, cache, **kw: gelesen.extend(arbeit) or mr.Belege(stand=kw["jetzt"]))
    mr.lauf(tickets, repos, tmp_path / "rt", schnappschuss=list)
    for quelle in (*papiere_soll, *steuer_neu, paper_8):
        assert quelle in gelesen, quelle

    # Umbenannte Papier-Grundkopie in der Repo-Liste: der Ort selbst ist keine Projekt-Ablage.
    umbenannt = [(ort / "kalter-stern" / "_haupt", "o/kalter-stern"), repos[1]]
    papiere, mit_klon = mr.zusatzquellen(tickets, umbenannt)
    assert papiere["7"] == papiere_soll
    assert sorted(str(p) for p, _ in mit_klon) == sorted(str(p) for p, _ in [*umbenannt, (klon, "")])

    # Probe-Basis: weder Papier noch Steuer-Ordner noch Klon am neuen Ort.
    probe = ordner(tmp_path, "probe", "RTS-BR")
    ordner(probe, "7")
    tickets = mr._tickets_orte({"7"}, probe, ordner(tmp_path, "probe-dach"))     # nicht in der Projekt-Ablage
    assert "7" not in tickets.quellen
    papiere, mit_klon = mr.zusatzquellen(tickets, [(probe / "_haupt", "o/RTS-BR")])
    assert papiere == {} and len(mit_klon) == 1


def test_messdaten_quellen_am_neuen_ort_sperren_das_loeschen(ort, monkeypatch, tmp_path):
    monkeypatch.setattr(ot, "raeum_liste_lesen", lambda *a, **k: [])
    monkeypatch.setattr(ot, "kern_raeum_orte_eingebaut", lambda *a, **k: False)
    for name in ("Bau_System", "Bau_System.fremd", "Bau_System.worktrees"):
        ordner(ort, name)
    nur_dort = ordner(ort, "ks-bau", "8")                    # Steuer-Ordner ohne Marke, nur am neuen Ort
    gelesen = []
    monkeypatch.setattr(mr, "belege_bauen",
                        lambda r, arbeit, cache, **kw: gelesen.append(arbeit) or mr.Belege(stand=kw["jetzt"]))
    for neu in (None, ort / "ks-bau" / "98", ort / "kalter-stern" / "97"):
        tickets, repos, *_ = mr.umgebung()
        assert nur_dort in tickets.quellen["8"]

        @contextmanager
        def sperre(*a, neu=neu, **k):
            if neu is not None:
                ordner(neu)                                  # kommt waehrend des Wartens dazu
            yield

        monkeypatch.setattr(mr, "lauf_sperre", sperre)
        gelesen.clear()
        ergebnis = mr.lauf(tickets, repos, tmp_path / "rt", schnappschuss=list)
        assert bool(gelesen) == (neu is None), (neu, ergebnis)


def test_uebergabe_ziel_am_neuen_ort(ort, monkeypatch):
    neu = ordner(ort, "ks-bau", "7")
    gefragt = []
    monkeypatch.setattr(hz, "_bin_naht", lambda *a: ["gh"])
    monkeypatch.setattr(hz, "_orca_weg", lambda: ["orca"])
    monkeypatch.setattr(uz, "_offen", lambda *a: True)
    monkeypatch.setattr(uz, "_sitzung", lambda _hz, _cmd, pfad, _s: gefragt.append(pfad) or True)
    assert uz.pruefe("7", aufruf_s=30, gesamt_s=30) == ("offen_mit_sitzung", "")
    assert gleich(gefragt[-1], neu)
    ordner(ort, "Bau_System.worktrees", "7")
    zustand, grund = uz.pruefe("7", aufruf_s=30, gesamt_s=30)
    assert zustand == "unbekannt" and "beiden Orten" in grund


@pytest.mark.parametrize("projekt", ["ks-bau", "kalter-stern", "doppelt"])
def test_kaputter_schalter_bricht_vor_ticket_anlage_ab(ort, monkeypatch, capsys, projekt):
    from tests.test_orca_ticket import FakeB2Auf
    welt = FakeB2Auf(ort, monkeypatch)
    welt.basis_dir = ort / "Bau_System.worktrees"
    ablage = ort / "Bau_System.fremd"
    ordner(ablage, "ks-bau", "_haupt", ".git")
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(ablage))
    monkeypatch.setenv("KS_TICKET_WEG", "ks-bau")
    if projekt == "doppelt":                                # Abbruch nach der Anlage nennt das Ticket
        ordner(ablage, "kalter-stern", "2701")
        ordner(ort, "kalter-stern", "2701")
    else:
        (ordner(ort, "_betrieb", "umzug") / (projekt + ".json")).write_text("kaputt", encoding="utf-8")
    assert ot.main(["auf", "--titel", "Neu", "--eigenstaendig"], naht=welt) == 1
    err = capsys.readouterr().err
    if projekt == "doppelt":
        assert "Ticket #2701 angelegt, Ordner nicht" in err
    else:
        assert projekt + ".json" in err
        assert not [e for e in welt.log if e[0] == "ticket"] and "angelegt" not in err   # Lese-Aufrufe sind erlaubt


def test_transkripte_unter_beiden_namen(ort, monkeypatch, tmp_path):
    alt, neu = ort / "Bau_System.worktrees" / "8", ort / "ks-bau" / "8"
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path / "home"))
    projekte = ordner(tmp_path, "home", ".claude", "projects")
    monkeypatch.setenv("KS_CLAUDE_PROJECTS_DIR", str(projekte))
    args = [SimpleNamespace(datei=None, sitzung=s, ticket=8) for s in (None, "s1")]
    verlauf = {}
    for pfad in (neu, alt):                                  # erst nur der neue Name, dann beide
        verlauf[pfad] = ordner(projekte, cv.kodiere(str(pfad)))
        (verlauf[pfad] / "s1.jsonl").write_text("{}\n", encoding="utf-8")
        for a in args:
            assert cb.transkript_datei(a) == verlauf[neu] / "s1.jsonl"
        assert gleich(sv._steuer_ordner(8), neu)
    ordner(alt)
    ordner(neu)
    with pytest.raises(ValueError):
        sv._steuer_ordner(8)


def test_abgleich_nach_umbenennen_und_fremd_grenze(ort, tmp_path):
    from scripts import ks_ort_abgleich as oa
    repo(ort / "kalter-stern" / "_haupt")
    klon = repo(ort / "ks-bau" / "_haupt")
    baum(klon,ort / "Bau_System.worktrees" / "9102")        # Code-Baum ausserhalb des Projekt-Ordners
    fremd = repo(ort / "Bau_System.fremd" / "spiel" / "_haupt")
    baum(fremd, ort / "woanders" / "9102")
    vorlagen = ordner(tmp_path, "vorlagen", "docs", "worker")
    shutil.copytree(REPO / 'tests/fixtures/worker_vorlagen/docs/worker', vorlagen, dirs_exist_ok=True)
    (vorlagen / "zeitplan.json").write_text('{"ordner": "<Hauptordner>"}', encoding="utf-8")
    assert oa.aufgaben_dateien(str(tmp_path / "vorlagen"), str(ort))["aufgaben/zeitplan.json"] == (
        '{"ordner": "%s/kalter-stern/_haupt"}' % ort.as_posix())

    p = oa.plane(str(ort), str(REPO), alt=[], codex_datei=str(tmp_path / "hooks.json"),
                 vorlagen_repo=REPO / 'tests/fixtures/worker_vorlagen')
    ziele = [os.path.normcase(os.path.realpath(o)) for o, _h in p.git_ziele]
    assert os.path.normcase(os.path.realpath(klon)) in ziele
    abw = oa.abweichungen(p, str(tmp_path / "ziel"), str(ort), [])[0]
    aussen = [a for a in abw if "ausserhalb des Orts" in a]
    assert aussen and all("spiel" in a for a in aussen), aussen
    befehle = [h for h in p.handgriffe if h["befehl"].startswith("python scripts/ks_ort_git.py anwenden")]
    for zeile in befehle:
        hat_ort = [' --ort "%s"' % oa.ort_win(str(ort)) in zeile[k] for k in ("befehl", "vorbereitet", "rueckweg")]
        assert hat_ort == [("spiel" not in zeile["befehl"])] * 3, zeile      # ks-bau und umbenanntes Papier
    assert any("ks-bau" in h["befehl"] for h in befehle)

    for pfad in ("C:/x/kalter-stern/_haupt/scripts/a.py", "C:\\x\\Bau_System\\a.py"):
        assert re.search(oa._PS_HAUPT_MUSTER, pfad), pfad
    for pfad in ("C:/x/kalter-stern/12/a.py", "C:/x/kalter-stern/_haupt2/a.py"):
        assert not re.search(oa._PS_HAUPT_MUSTER, pfad), pfad


def test_werkzeug_klon_folgt_der_grundkopie_regel(ort, monkeypatch, capsys):
    """`--schreiben` gelingt aus dem Werkzeug-Klon vor und nach dem Umbenennen seiner Grundkopie."""
    alt = ordner(ort, "Bau_System.fremd", "ks-bau", "_haupt")
    ordner(alt, ".git")
    (ordner(alt, "scripts", "hooks") / "codex_user_einstieg.py").write_text("", encoding="utf-8")
    datei = ort / "hooks.json"
    neu = ort / "ks-bau" / "_haupt"
    for klon in (alt, neu):
        if klon == neu:
            ordner(neu.parent)
            alt.rename(neu)
        datei.write_text('{"hooks": {}}', encoding="utf-8")
        monkeypatch.setenv("KS_CODEX_HAUPTORDNER", str(klon))
        code = che.main(["--datei", str(datei), "--schreiben"])
        assert code == 0, (klon, capsys.readouterr().err)
        eintraege = json.loads(datei.read_text(encoding="utf-8"))["hooks"].values()
        teile = [teil for gruppen in eintraege for gruppe in gruppen for haken in gruppe["hooks"]
                 for teil in shlex.split(haken["command"])]
        assert (klon / "scripts" / "hooks" / "codex_user_einstieg.py").as_posix() in teile


def test_verbraucher_nach_umbenennen(ort, monkeypatch):
    haupt = ordner(ort, "kalter-stern", "_haupt")
    klon = ordner(ort, "ks-bau", "_haupt")
    ordner(haupt, ".git")
    ordner(klon, ".git")
    alt, neu = ordner(ort, "Bau_System.worktrees", "7"), ordner(ort, "ks-bau", "8")

    gesehen = []
    monkeypatch.setattr(pruef_runden, "runden_je_plan", lambda projekte, **kw: gesehen.extend(projekte))
    cq.pruef_runden_lesen()
    assert gleich(gesehen[0], haupt) and gleich(gesehen[1], klon)

    monkeypatch.setattr(lvb, "_REPO_ROOT", haupt)
    funde = lvb.worktrees(([haupt, alt, neu], None))
    assert sorted(s for _p, s in funde if s) == ["ticket-7", "ticket-8"]

    marker = [m for m in fm.repo_marker(haupt) if "/" in m and not m.endswith("/")]
    for pfad in (alt, neu, klon):
        kette = [{"name": "python.exe", "cmdline": ["python", str(pfad / "a.py")]}]
        assert fm.ordne_zu(kette, marker) == "repo", pfad

    for wurzel in (haupt, ort / "Bau_System"):
        assert w.worktree_prefix_re().match(wurzel.as_posix() + "/scripts/a.py"), wurzel
    assert not w.worktree_prefix_re().match(neu.as_posix() + "/a.py")


@pytest.mark.parametrize("fall", ["doppelt", "schalter"])
def test_doppeltes_papier_endet_als_abbruch(ort, monkeypatch, capsys, fall):
    from tests.test_orca_ticket import FakeB2Auf
    welt = FakeB2Auf(ort, monkeypatch)
    ablage = ort / "Bau_System.fremd"
    ordner(ablage, "ks-bau", "_haupt", ".git")
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(ablage))
    monkeypatch.setenv("KS_TICKET_WEG", "ks-bau")
    alt, neu = ablage / "kalter-stern" / "2700", ort / "kalter-stern" / "2700"
    if fall == "doppelt":
        ordner(alt)
        ordner(neu)
        erwartet = (alt.as_posix(), neu.as_posix())
    else:
        (ordner(ort, "_betrieb", "umzug") / "kalter-stern.json").write_text("kaputt", encoding="utf-8")
        erwartet = ("kalter-stern.json",)
    assert ot.main(["auf", "2700"], naht=welt) == 1
    err = capsys.readouterr().err.replace("\\", "/")
    for teil in erwartet:
        assert teil in err


def test_papier_meldung_liest_keinen_schalter(ort, monkeypatch, tmp_path):
    from scripts import orca_ticket as sot
    from tests.test_orca_ticket import Fake
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(ort / "Bau_System.fremd"))
    (ordner(ort, "_betrieb", "umzug") / "kalter-stern.json").write_text("kaputt", encoding="utf-8")
    welt = Fake(ordner(tmp_path, "welt"), monkeypatch)

    def befund():
        return sot.Befund(sot.Ziel(welt.target, welt.zweig, repo=tmp_path / "klon"), "raeumbar", "OPEN", "an", "Test")

    welt.branch = False                                      # kein Papier-Ordner, kein Papier-Zweig
    ergebnis = sot.werkstuecke_pruefen(welt, befund(), "ja", False, False, {})
    assert ergebnis.urteil == "raeumbar" and ergebnis.papier_schon_weg
    welt.branch = True                                       # Zweig steht: Meldung nennt beide Orte
    with pytest.raises(sot.Abbruch) as fehler:
        sot.werkstuecke_pruefen(welt, befund(), "ja", False, False, {})
    text = str(fehler.value).replace("\\", "/")
    for pfad in (ort / "Bau_System.fremd" / "kalter-stern" / "2118", ort / "kalter-stern" / "2118"):
        assert pfad.as_posix() in text


def test_vorflug_projektform_ks_bau_und_doppeltes_papier(ort, monkeypatch):
    ablage = ort / "Bau_System.fremd"
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(ablage))
    haupt = repo(ort / "ks-bau" / "_haupt")
    ticket = baum(haupt, ort / "ks-bau" / "9102")
    git(haupt, "remote", "add", "origin", str(haupt))
    git(haupt, "update-ref", "refs/remotes/origin/main", "HEAD")
    datei = ordner(ticket, "tests") / "nur_ticket.py"         # steht allein im Ticket-Ordner
    datei.write_text("x = 1\n", encoding="utf-8")
    assert gleich(gv.beispiel_test_ort("ks-bau:tests/nur_ticket.py", str(ticket)), datei)
    git(ticket, "add", "tests/nur_ticket.py")
    git(ticket, "commit", "-qm", "test")
    datei.unlink()
    with pytest.raises(ValueError, match="gelöscht"):
        gv.beispiel_test_ort("ks-bau:tests/nur_ticket.py", str(ticket))

    ordner(ablage, "kalter-stern", "9102")
    ordner(ort, "kalter-stern", "9102")
    with pytest.raises(ValueError, match="beiden Orten"):
        gv.beispiel_test_ort("kalter-stern:tests/a.py", str(ticket))


def test_vorflug_ks_bau_nur_aus_ks_bau_ordner(ort, monkeypatch):
    ablage = ort / "Bau_System.fremd"
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(ablage))
    haupt = repo(ort / "ks-bau" / "_haupt")
    git(haupt, "remote", "add", "origin", str(haupt))
    git(haupt, "update-ref", "refs/remotes/origin/main", "HEAD")
    fremd = repo(ablage / "spiel" / "9102")                  # fremder Ticket-Ordner mit gleichnamiger Datei
    (ordner(fremd, "tests") / "a.py").write_text("x = 1\n", encoding="utf-8")
    assert gleich(gv.beispiel_test_ort("ks-bau:tests/a.py", str(fremd)), haupt / "tests" / "a.py")


def test_abgleich_nennt_neue_ticket_ordner(ort, tmp_path):
    from scripts import ks_ort_abgleich as oa
    klon = repo(ort / "Bau_System.fremd" / "ks-bau" / "_haupt")     # Grundkopie noch am alten Ort
    neu = baum(klon, ort / "ks-bau" / "9102")
    ordner(ort, "ks-bau", "notiz", ".git")
    p = oa.plane(str(ort), str(REPO), alt=[], codex_datei=str(tmp_path / "hooks.json"),
                 vorlagen_repo=REPO / 'tests/fixtures/worker_vorlagen')
    text = p.dateien["orca/orca_befehle.ps1"]
    assert 'setup-existing-folder --project $FremdProjektId --host local --path "%s"' % oa.ort_win(str(neu)) in text
    assert "notiz" not in text


def test_vorflug_und_brief_kennen_neue_orte(ort, monkeypatch):
    ablage = ort / "Bau_System.fremd"
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(ablage))
    basis = str(ort / "Bau_System.worktrees" / "9102")
    # Nur die umbenannte ks-bau-Grundkopie steht; das Fremd-Projekt bleibt unter der Ablage.
    for projekt, haupt in (("ks-bau", ort / "ks-bau" / "_haupt"), ("spiel", ablage / "spiel" / "_haupt")):
        repo(haupt)
        git(haupt, "remote", "add", "origin", str(haupt))     # Frische-Vergleich ohne Netz
        git(haupt, "update-ref", "refs/remotes/origin/main", "HEAD")
        assert gleich(gv.beispiel_test_ort(projekt + ":tests/a.py", basis), haupt / "tests" / "a.py")

    for dach in (ort / "ks-bau", ort / "Bau_System.worktrees"):
        ticket = ordner(dach, "9102")
        ordner(ticket, "agents")
        monkeypatch.setattr(bp, "__file__", str(ordner(ticket, "scripts") / "brief_preflight.py"))
        text = bp.brief_skelett(None)[1].replace("\\", "/")
        assert "`%s/<nr>`" % dach.as_posix() in text, dach


def test_doppelter_ticket_ordner_kein_angebot_und_kein_start(ort, monkeypatch, capsys, tmp_path):
    from scripts import orca_ticket as sot
    from tests.test_ticket_sitzung import LageGh, _tk
    welt = SimpleNamespace(ort=ort, dach=ordner(ort, "Bau_System.worktrees"),
                           ablage=ordner(ort, "Bau_System.fremd"))
    doppelt = (ordner(welt.dach, "11"), ordner(ort, "ks-bau", "11"))
    ordner(welt.dach, "12")
    monkeypatch.setenv("KS_TICKET_WORKTREES", str(welt.dach))
    monkeypatch.setenv("KS_ANGEBOTE_GEGENPROBE_LOG", str(tmp_path / "gegenprobe.log"))
    monkeypatch.setattr(ts, "_gh", LageGh(tickets={
        "100": _tk(100, kinder=[(11, "CLOSED"), (12, "CLOSED")]),
        "11": _tk(11, state="CLOSED"), "12": _tk(12, state="CLOSED")}))

    def angebote(merk, *extra):
        monkeypatch.setenv("KS_ANGEBOTE_MERK_ORDNER", str(tmp_path / merk))
        assert ts.main(["lage", "100", "--angebote", *extra]) == 0
        return capsys.readouterr()

    r = angebote("merk")
    assert "#12" in r.out and "#11" not in r.out, r.out     # das uebrige Ticket laeuft weiter
    zeilen = [z for z in r.err.replace("\\", "/").splitlines() if "beiden Orten" in z]
    assert len(zeilen) == 1 and all(p.as_posix() in zeilen[0] for p in doppelt), r.err
    r = angebote("merk-allein", "--worktrees-dir", str(welt.dach))        # eigene Basis: nur ein Ort
    assert "#11" in r.out and "beiden Orten" not in r.err

    # Ticket vom alten Weg: am alten Ort bei Git gefuehrt, am neuen Ort ein loser Rest.
    fake = auf_welt_am_ort(welt, monkeypatch)
    alt, neu = ordner(welt.dach, "2700"), ordner(ort, "ks-bau", "2700")
    fake.ziele = [(alt, fake.zweig)]                        # Herkunft ohne Eintrag: kalter-stern, also alter Weg
    (alt / "Auftrag.md").write_text("# Auftrag\n", encoding="utf-8")   # Wiederholung: nichts neu zu schreiben
    rc = sot.main(["auf", "2700"], naht=fake)
    err = capsys.readouterr().err.replace("\\", "/")
    assert rc == 1 and wirkungen(fake) == [], (rc, wirkungen(fake), err)
    assert alt.as_posix() in err and neu.as_posix() in err, err


def test_zwei_grundkopien_alter_ort_gilt(ort, monkeypatch, capsys):
    ablage = ort / "Bau_System.fremd"
    code = (ablage / "ks-bau" / "_haupt", ort / "ks-bau" / "_haupt")
    papier = (ort / "Bau_System", ort / "kalter-stern" / "_haupt")
    for alt, _neu in (code, papier):
        ordner(alt, ".git")
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(ablage))
    monkeypatch.setattr(ot, "lage", lambda naht: (['{"x": 1}'], []))
    monkeypatch.setattr(ts, "cmd_wieder", lambda args: print('{"y": 2}') or 0)

    def laeufe():
        """stdout je `main()`; beide muessen normal enden."""
        erg = []
        for aufruf in (lambda: ot.main(["lage"], naht=SimpleNamespace()), lambda: ts.main(["wieder"])):
            assert aufruf() == 0
            erg.append(capsys.readouterr().out)
        return erg

    ohne = laeufe()
    for _alt, neu in (code, papier):
        ordner(neu, ".git")
    assert laeufe() == ohne
    assert gleich(ts.grundkopie_von("ks-bau"), code[0]) and gleich(w.hauptordner_ort(), papier[0])

    with monkeypatch.context() as mp:                        # ein `.git` nicht lesbar: ebenso alt
        sperren(mp, [code[1] / ".git"])
        assert laeufe() == ohne
        assert gleich(ts.grundkopie_von("ks-bau"), code[0])

    welt = SimpleNamespace(ort=ort, dach=ordner(ort, "Bau_System.worktrees"), ablage=ablage)
    fake = auf_welt_am_ort(welt, monkeypatch)                # schreibender Weg laeuft durch
    assert ot.main(["auf", "--titel", "Neu", "--eigenstaendig"], naht=fake) == 0, capsys.readouterr().err


def test_abgleich_befehl_nennt_ort_fuer_umbenannte_papier_grundkopie(ort, monkeypatch, tmp_path, capsys):
    from scripts import ks_ort_abgleich as oa
    haupt = repo(ort / "kalter-stern" / "_haupt")
    baum(haupt, ort / "Bau_System.worktrees" / "9102")       # Arbeitsordner ausserhalb von `<Ort>/kalter-stern`
    ordner(haupt, "scripts", "githooks")                     # wie im echten Hauptordner
    monkeypatch.delenv("KS_SYSTEM_ORT")
    codex = str(tmp_path / "hooks.json")
    vorlagen = REPO / 'tests/fixtures/worker_vorlagen'
    plan = oa.plane(str(ort), str(REPO), alt=[], codex_datei=codex, vorlagen_repo=vorlagen)
    # Nur die Vorlagen kommen aus der Kunst-Werkstatt, der Code-Ort bleibt REPO.
    monkeypatch.setattr(oa.worker_werte, 'werkstatt_wurzel', lambda: vorlagen)
    capsys.readouterr()
    oa.main(["pruefen", "--ort", str(ort), "--alt-ort", str(tmp_path / "frueher"),
             "--ziel", str(tmp_path / "ziel"), "--codex-datei", codex, "--json"])
    ausgabe = json.loads(capsys.readouterr().out)
    for handgriffe in (plan.handgriffe, ausgabe["handgriffe"]):
        befehle = [shlex.split(h["befehl"], posix=False) for h in handgriffe]
        befehle = [[t.strip('"') for t in b] for b in befehle if "scripts/ks_ort_git.py" in b and "anwenden" in b]
        assert befehle
        for teile in befehle:
            assert og.main(teile[2:]) == 0, (teile, capsys.readouterr().err)


def test_einrichten_leerer_rest_neben_umbenannter_grundkopie(einrichtung):
    te.mini_quelle(einrichtung)
    rest = ordner(einrichtung.ks_ort, "Bau_System")          # leerer Rest der Umbenennung
    ordner(einrichtung.ks_ort, "kalter-stern", "_haupt", ".git")
    r = te.ks_lauf(einrichtung)
    assert r.returncode == 2, r.stdout + r.stderr
    assert "kalter-stern" in r.stdout and "KS_SYSTEM_ORT" in r.stdout
    assert not list(rest.iterdir()) and not te.aufrufe(einrichtung)


def test_cockpit_fehlendes_altes_dach_nach_umzug(ort):
    ordner(ort, "Bau_System", "_runtime")
    assert cq.graph()["nicht_lesbar"]                        # ohne neues Dach bleibt die Meldung
    ordner(ort, "ks-bau", "_haupt")
    daten = cq.graph()
    assert "nicht_lesbar" not in daten and daten["worktrees"] == 1
    ordner(ort, "Bau_System.fremd")
    (ort / "Bau_System.fremd" / "ks-bau").write_text("kein Ordner", encoding="utf-8")
    assert cq.graph()["nicht_lesbar"]                        # anderer Lesefehler bleibt gemeldet


@pytest.mark.parametrize("fall", ["anlage", "eltern", "herzschlag", "planer", "uebergabe", "verbrauch",
                                  "messdaten-quellen", "messdaten-tickets", "code-bild", "abgleich-dach",
                                  "abgleich-ordner", "ruhen", "registrierung", "papier-alt", "papier-neu",
                                  "angebote"])
def test_unlesbarer_zweiter_ort_gilt_nirgends_als_fehlend(ort, monkeypatch, capsys, fall):
    dach, ablage = ort / "Bau_System.worktrees", ordner(ort, "Bau_System.fremd")
    neu = ort / "ks-bau" / "7"
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(ablage))
    monkeypatch.setattr(hz, "_bin_naht", lambda *a: ["gh"])
    monkeypatch.setattr(hz, "_orca_weg", lambda: ["orca"])
    monkeypatch.setattr(hz, "_lauf", lambda *a, **k: SimpleNamespace(stdout="[]"))
    ordner(dach, "7")                                        # der lesbare alte Ort

    def nennt(text, pfad):
        return Path(pfad).as_posix() in re.sub(r"\\+", "/", str(text))

    def scheitert(gesperrt, art, aufruf):
        with monkeypatch.context() as mp:
            sperren(mp, [gesperrt])
            with pytest.raises(art) as fehler:
                aufruf()
        assert nennt(fehler.value, gesperrt), fehler.value

    if fall == "anlage":
        def nur_lesen(*args, **kw):
            assert "worktree" not in args, args
            return SimpleNamespace(stdout="", returncode=0)

        os.rmdir(dach / "7")                                 # die Anlage am alten Ort waere sonst frei
        monkeypatch.setattr(ts, "git", nur_lesen)
        monkeypatch.setattr(ts, "basis", lambda args: dach)
        monkeypatch.chdir(ort)
        with monkeypatch.context() as mp:
            sperren(mp, [neu])
            assert ts.main(["start", "7", "kurz"]) == 2
        assert nennt(capsys.readouterr().err, neu)
    elif fall == "eltern":
        os.rmdir(dach / "7")
        scheitert(neu, ot.Abbruch, lambda: ot.github_eltern_ordner("7", [], dach))
    elif fall == "herzschlag":
        monkeypatch.setattr(hz, "_sitzung_waehlen", lambda agenten, alt_chats=(): "sid")
        scheitert(neu, hz.HerzschlagFehler, lambda: hz._sitzung_fuer("7"))
    elif fall == "planer":
        for pfad in (dach / "7", neu):
            (ordner(pfad) / "Auftrag.md").write_text("## Rolle\nPlaner: Probe\n", encoding="utf-8")
        monkeypatch.setattr(hz, "_agenten_aus_json",
                            lambda daten: [{"hostId": "local", "worktreeId": "r::" + str(dach / "7")}])
        monkeypatch.setattr(hz, "_sitzung_waehlen", lambda a, alt_chats=(): "sid" if a else None)
        with monkeypatch.context() as mp:
            sperren(mp, [neu])
            lokal, fehlerliste = hz._planer_sitzungen()
        assert lokal == {} and nennt(fehlerliste["7"], neu)
    elif fall == "uebergabe":
        monkeypatch.setattr(uz, "_offen", lambda *a: True)
        monkeypatch.setattr(uz, "_sitzung", lambda *a: True)
        with monkeypatch.context() as mp:
            sperren(mp, [neu])
            zustand, grund = uz.pruefe("7", aufruf_s=30, gesamt_s=30)
        assert zustand == "unbekannt" and nennt(grund, neu)
    elif fall == "verbrauch":
        with monkeypatch.context() as mp:
            sperren(mp, [neu])
            assert sv.main(["7"]) == 1
        assert nennt(capsys.readouterr().err, neu)
    elif fall == "messdaten-quellen":
        papier_dach = ordner(ort, "kalter-stern", "7").parent
        scheitert(papier_dach, mr.NichtPruefbar, lambda: mr.zusatzquellen(
            {"7": [ablage / "RTS-BR" / "7"]}, [(ort / "Bau_System", "o/kalter-stern")]))
    elif fall == "messdaten-tickets":
        scheitert(neu, mr.NichtPruefbar, lambda: mr._tickets_orte({"7"}, ablage / "RTS-BR", dach))
    elif fall == "code-bild":
        args = SimpleNamespace(datei=None, sitzung="s1", ticket=7)
        scheitert(neu, cb.UsageFehler, lambda: cb.transkript_datei(args))
    elif fall.startswith("abgleich"):
        from scripts import ks_ort_abgleich as oa
        # Beim unlesbaren Dach steht die Grundkopie noch lesbar am alten Ort.
        klon = ordner(ablage if fall == "abgleich-dach" else ort, "ks-bau", "_haupt")
        ordner(klon, ".git")
        ordner(neu)
        gesperrt = ort / "ks-bau" if fall == "abgleich-dach" else neu
        scheitert(gesperrt, oa.wurzeln.WurzelFehler,
                  lambda: oa._code_klon_ergaenzen([], str(klon), str(ort / "ks-bau")))
    elif fall == "ruhen":
        papier = ort / "kalter-stern" / "7"
        naht = ot.Naht()
        monkeypatch.setattr(naht, "papier_soll", lambda nr: papier)
        scheitert(papier, ot.Abbruch, lambda: naht.papier_vorhanden("7"))
    elif fall == "registrierung":
        def git_attrappe(*args, **kw):
            assert "remove" not in args, args                # unlesbar ist kein geloeschter Ordner
            return SimpleNamespace(stdout="worktree %s\0" % neu)

        seite = SimpleNamespace(soll=neu, haupt=ort)
        scheitert(neu, ot.Abbruch,
                  lambda: ot._ruhe_registrierung_austragen(SimpleNamespace(git=git_attrappe), seite))
    elif fall.startswith("papier"):
        papier = ordner(ablage if fall == "papier-alt" else ort, "kalter-stern", "7")
        scheitert(papier, w.WurzelFehler, lambda: ts._werkstuecke("7"))
    else:
        eintraege = [{"nr": "7", "marken": [], "ebene": 2, "vorschlag": "-", "blocker": "-", "zustand": "CLOSED"}]
        with monkeypatch.context() as mp:                    # nur dieses Ticket faellt aus, mit Pfad auf stderr
            sperren(mp, [neu])
            assert ts._angebote_sammeln(eintraege, dach) == {}
        assert nennt(capsys.readouterr().err, neu)


def test_git_grenze_weitet_nur_die_zwei_ks_grundkopien(ort, monkeypatch):
    for projekt in ("ks-bau", "kalter-stern"):
        assert gleich(og.ort_von(str(ort / projekt / "_haupt")), ort), projekt
    # Gleiche Endung genuegt nicht: nur genau `<Ort>/<projekt>/_haupt` zaehlt.
    for teile in (("ablage", "spiel"), ("ablage", "ks-bau"), ("kalter-stern",)):
        haupt = ort.joinpath(*teile, "_haupt") if teile != ("kalter-stern",) else ort / "x" / teile[0] / "_haupt"
        assert gleich(og.ort_von(str(haupt)), haupt.parent), teile
    fremd = repo(ort / "ablage" / "spiel" / "_haupt")       # Fremd-Grundkopie unter eigener Ablage
    baum(fremd, ort / "ablage" / "nachbar" / "9102")
    assert any("ausserhalb des Orts" in p for p in og.probleme(str(fremd)))
    monkeypatch.delenv("KS_SYSTEM_ORT")                     # ohne gesetzten Ort: Elternordner
    assert gleich(og.ort_von(str(ort / "ks-bau" / "_haupt")), ort / "ks-bau")


_LADEN = """
import os, sys
gesperrt = os.environ.get("KS_PROBE_SPERRE")
if gesperrt:
    form = lambda p: os.path.normcase(os.path.normpath(str(p)))
    for name in ("lstat", "stat"):
        def zugriff(pfad, *a, echt=getattr(os, name), **k):
            if not isinstance(pfad, int) and form(pfad).startswith(form(gesperrt)):
                raise PermissionError(13, "verweigert", str(pfad))
            return echt(pfad, *a, **k)
        setattr(os, name, zugriff)
sys.path[:0] = [sys.argv[1], sys.argv[1] + "/scripts", sys.argv[1] + "/scripts/hooks"]
modul = __import__(sys.argv[2], fromlist=["x"])
werte = {n: str(getattr(modul, n)).replace(chr(92), "/") for n in sys.argv[3:]}
print("WERTE " + __import__("json").dumps(werte))
"""


def test_laden_der_module_bei_zwei_grundkopien(ort):
    haupt = repo(ort / "Bau_System")
    klon = repo(ort / "Bau_System.fremd" / "ks-bau" / "_haupt")
    ticket = baum(klon, ort / "Bau_System.worktrees" / "9102")
    papier = baum(haupt, ort / "Bau_System.fremd" / "kalter-stern" / "9102")
    zweite = ort / "kalter-stern" / "_haupt"
    ordner(zweite)
    module = {"scripts.set_schalter": {"TICKET_DACH": (ort / "Bau_System.worktrees").as_posix().lower() + "/"},
              "gate_vorflug": {"MAIN_ROOT_DEFAULT": haupt.as_posix()},
              "hygiene_checks": {"MAIN_ROOT": haupt.as_posix()},
              "pruefer_messung": {"PAPIER": papier.as_posix()},
              "worker_systemzustand": {},
              "uebergabe_waechter": {}}

    def laden(modul, namen, **extra):
        env = dict(os.environ, REPO_ROOT=str(ticket), **extra)
        return subprocess.run([sys.executable, "-B", "-c", _LADEN, str(REPO), modul, *namen], cwd=ticket,
                              capture_output=True, text=True, encoding="utf-8", errors="replace", env=env,
                              timeout=120, stdin=subprocess.DEVNULL, **verborgen_kwargs())

    for fall in ("zwei", "unlesbar"):
        extra = {}
        if fall == "zwei":
            ordner(zweite, ".git")
        else:
            os.rmdir(zweite / ".git")
            extra["KS_PROBE_SPERRE"] = str(zweite / ".git")
        for modul, soll in module.items():
            p = laden(modul, list(soll), **extra)
            assert p.returncode == 0, (fall, modul, p.stderr)
            werte = json.loads(p.stdout.split("WERTE ")[-1])
            assert {n: v.lower() for n, v in werte.items()} == {n: v.lower() for n, v in soll.items()}, (
                fall, modul, p.stderr)
            assert "Traceback" not in p.stderr, (fall, modul, p.stderr)
    kaputt = laden("gate_vorflug", [], KS_SYSTEM_ORT="relativ/ort")     # ungueltiger Ort bricht weiter laut ab
    assert kaputt.returncode != 0 and "system_ort" in kaputt.stderr


def test_sammel_lauf_unlesbares_papier_betrifft_nur_dieses_ticket(ort, tmp_path, monkeypatch, capsys):
    from scripts import orca_ticket as sot
    from tests import test_orca_ticket_wegwerf_b3 as b3
    ablage = ordner(ort, "Bau_System.fremd")
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(ablage))
    welt = b3.Welt(tmp_path, monkeypatch)
    b3._liste(monkeypatch, welt, tmp_path)
    b3._gate(monkeypatch, True)
    echt = SimpleNamespace(legacy=ts)
    welt.werkstuecke = lambda nr: sot.Naht.werkstuecke(echt, nr)
    welt.werkstueck_pfad = lambda projekt, nr: sot.Naht.werkstueck_pfad(echt, projekt, nr)
    kaputt, frei = welt.ticket(611), welt.ticket(612)
    papier = ordner(ablage, "kalter-stern", "611")

    for fall in ("unlesbar", "doppelt"):
        with monkeypatch.context() as mp:
            if fall == "unlesbar":
                sperren(mp, [papier])
            else:
                ordner(ort, "kalter-stern", "611")
            assert sot.main(["ende", "--alle-pruefen"], naht=welt) == 0, fall
            aus = capsys.readouterr().out
            assert "612" in aus and "--tickets 611" not in aus, (fall, aus)
            rc, teil, _ = b3.lauf_json(welt, capsys)
            assert rc == 0 and "611" in b3.eintraege(teil, "uebersprungen"), (fall, teil)
    with monkeypatch.context() as mp:
        sperren(mp, [papier])
        rc, teil, _ = b3.lauf_json(welt, capsys, "--ausfuehren")
    assert rc == 0 and kaputt.is_dir() and not frei.exists(), teil
    assert set(b3.eintraege(teil, "geraeumt")) == {"612"}
