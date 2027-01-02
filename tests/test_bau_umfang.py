"""W2: echte Wegwerf-Git-Repos, Beobachtung ohne Bau-Tor."""
from datetime import datetime, timezone
import json
import subprocess

import pytest

from scripts import bau_umfang as bu
from scripts import graph_prototype_w_graph2 as gp
from scripts.start_hilfe import verborgen_kwargs


pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="prüft echte Git-Wegwerf-Repos und Snapshots über Kindprozesse",
    zustaendig="SYS-PONYTAIL-PILENS-01 #1245",
)


def git(root, *args):
    # 30 s: grosszuegige Test-Hangsicherung (H6), keine Produktions-Stoppuhr.
    return subprocess.run(["git", *args], cwd=root, check=True,
                          capture_output=True, text=True, timeout=30,
                          stdin=subprocess.DEVNULL, **verborgen_kwargs()).stdout.strip()


def schreiben(root, pfad, text):
    datei = root / pfad
    datei.parent.mkdir(parents=True, exist_ok=True)
    datei.write_text(text, encoding="utf-8")


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, "init")
    schreiben(tmp_path, ".gitignore", "_runtime/\n")
    schreiben(tmp_path, "a.py", "def alt():\n    pass\n")
    schreiben(tmp_path, "fremd.py", "def vorhanden():\n    pass\n")
    commit(tmp_path)
    return tmp_path


def commit(root):
    git(root, "add", ".")
    git(root, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
        "-c", "commit.gpgsign=false", "commit", "-m", "test")


def auftrag(root, pfade):
    datei = root / "auftrag.md"
    text = "nur Prosa: Plan in BAUPLAN.md" if pfade is None else (
        "### Berührte Dateien\n<!-- reno:dateien -->\n" +
        "\n".join("- " + p for p in pfade) + "\n<!-- /reno:dateien -->\n")
    datei.write_text(text, encoding="utf-8")
    return datei


def anfang(root, pfade):
    datei = auftrag(root, pfade)
    snapshot = bu.vorher(root, datei, "W")
    return (datei, git(root, "rev-parse", "HEAD"), gp._bau_start_stand(root), snapshot)


def ende(root, start, erststand=None):
    datei, head, stand, snapshot = start
    if erststand is None:
        erststand = snapshot["erststand"]
    return bu.messen(datei, head, stand, erststand, root, "W", vorher_stand=snapshot)


def test_vorab_uncommittete_funktion_nicht_neu(repo):
    schreiben(repo, "a.py", "def alt():\n    pass\ndef vorab():\n    pass\n")
    start = anfang(repo, ["a.py"])
    with (repo / "a.py").open("a", encoding="utf-8") as f:
        f.write("async def neu():\n    pass\n")
    umfang = ende(repo, start)
    assert umfang["funktionen_neu"] == {"a.py": ["neu"]}
    assert umfang["zeilen_plus"] == 2 and umfang["zeilen_minus"] == 0


def test_saubere_datei_ausserhalb_alte_funktion_nicht_neu(repo):
    start = anfang(repo, ["a.py"])
    schreiben(repo, "fremd.py", "def vorhanden():\n    pass\ndef neu():\n    pass\n")
    umfang = ende(repo, start)
    assert umfang["funktionen_neu"] == {"fremd.py": ["neu"]}
    assert umfang["ausserhalb"] == ["fremd.py"]
    assert umfang["fehlt"] == ["a.py"]


def test_beispiel_ueberzaehlig_fehlend_tests_und_doku(repo):
    start = anfang(repo, ["a.py", "tests/erwartet.py"])
    schreiben(repo, "extra.py", "def zusaetzlich():\n    pass\n")
    schreiben(repo, "tests/extra.py", "def test_extra():\n    pass\n")
    schreiben(repo, "docs/extra.md", "Doku\n")
    umfang = ende(repo, start)
    assert umfang["geaendert"] == ["docs/extra.md", "extra.py", "tests/extra.py"]
    assert umfang["ausserhalb"] == umfang["geaendert"]
    assert umfang["fehlt"] == ["a.py", "tests/erwartet.py"]
    assert umfang["test_ueberzaehlig"] == ["tests/extra.py"]
    assert umfang["doku_ueberzaehlig"] == ["docs/extra.md"]
    assert umfang["funktionen_neu"]["extra.py"] == ["zusaetzlich"]


def test_ruecknahme_vorab_aenderung_ohne_commit(repo):
    schreiben(repo, "a.py", "def vorab():\n    pass\n")
    start = anfang(repo, ["a.py"])
    git(repo, "restore", "a.py")
    umfang = ende(repo, start)
    assert umfang["geaendert"] == ["a.py"]
    assert umfang["fehlt"] == []


def test_selbstcommit_fremde_vorab_datei_zaehlt_nicht(repo):
    schreiben(repo, "fremd.py", "def fremde_arbeit():\n    pass\n")
    start = anfang(repo, ["a.py"])
    schreiben(repo, "a.py", "def eigene_arbeit():\n    pass\n")
    commit(repo)
    umfang = ende(repo, start)
    assert umfang["geaendert"] == ["a.py"]
    assert umfang["funktionen_neu"] == {"a.py": ["eigene_arbeit"]}


def test_basis_nicht_zweig_und_vorab_gleicher_fingerabdruck(repo):
    schreiben(repo, "alt.py", "def fruehere_runde():\n    pass\n")
    commit(repo)
    schreiben(repo, "fremd.py", "def vorab():\n    pass\n")
    start = anfang(repo, ["a.py"])
    schreiben(repo, "a.py", "def jetzt():\n    pass\n")
    umfang = ende(repo, start)
    assert umfang["geaendert"] == ["a.py"]
    assert umfang["funktionen_neu"] == {"a.py": ["jetzt"]}


@pytest.mark.parametrize("selbstcommit", [False, True])
@pytest.mark.parametrize("aktion", ["unveraendert", "geaendert", "ruecknahme"])
def test_ausgenommene_ticket_dateien_vollstaendig_gemessen(repo, selbstcommit, aktion):
    import ticket_sitzung
    pfade = [ticket_sitzung.UEBERGABE, ticket_sitzung.AUFTRAG]
    for pfad in pfade:
        schreiben(repo, pfad, "Basis\n")
    commit(repo)
    for pfad in pfade:
        schreiben(repo, pfad, "Fremde Vorab-Arbeit\n")
    # Auftrag.md und auftrag.md sind auf Windows derselbe Pfad: der Bau-Brief
    # liegt deshalb wie im echten Graphen getrennt von den Ticket-Dateien.
    datei = repo / "_runtime/bau_auftrag.md"
    schreiben(repo, "_runtime/bau_auftrag.md",
              "<!-- reno:dateien -->\n- a.py\n<!-- /reno:dateien -->\n")
    snapshot = bu.vorher(repo, datei, "W")
    start = (datei, git(repo, "rev-parse", "HEAD"), gp._bau_start_stand(repo), snapshot)
    assert not set(pfade) & set(start[2])  # Commit-Marke spart sie weiterhin aus.
    if aktion == "geaendert":
        for pfad in pfade:
            schreiben(repo, pfad, "Eigene Aenderung\n")
    elif aktion == "ruecknahme":
        git(repo, "restore", "--", *pfade)
    schreiben(repo, "a.py", "def jetzt():\n    pass\n")
    if selbstcommit:
        commit(repo)
    umfang = ende(repo, start)
    erwartet = [] if aktion == "unveraendert" else sorted(pfade)
    assert umfang["geaendert"] == sorted(["a.py", *erwartet])
    assert umfang["ausserhalb"] == erwartet


def test_verzeichnis_block_misst_dateien_und_wellen_erfuellung(repo):
    schreiben(repo, "paket/alt.py", "def alt():\n    pass\n")
    schreiben(repo, "paket/vorab.py", "def alt():\n    pass\n")
    schreiben(repo, "paket2/fremd.py", "def alt():\n    pass\n")
    commit(repo)
    schreiben(repo, "paket/vorab.py", "def vorab():\n    pass\n")
    start = anfang(repo, ["paket/", "tests/"])
    assert ende(repo, start)["fehlt"] == ["paket/", "tests/"]
    schreiben(repo, "paket/alt.py", "def alt():\n    pass\ndef neu():\n    pass\n")
    schreiben(repo, "paket/vorab.py", "def vorab():\n    pass\ndef neu():\n    pass\n")
    schreiben(repo, "tests/neu.py", "def test_neu():\n    pass\n")
    schreiben(repo, "paket2/fremd.py", "def fremd():\n    pass\n")
    umfang = ende(repo, start)
    assert umfang["geaendert"] == ["paket/alt.py", "paket/vorab.py", "paket2/fremd.py", "tests/neu.py"]
    assert umfang["ausserhalb"] == ["paket2/fremd.py"]
    assert umfang["test_ueberzaehlig"] == []
    assert umfang["funktionen_neu"]["paket/alt.py"] == ["neu"]
    assert umfang["funktionen_neu"]["paket/vorab.py"] == ["neu"]
    assert umfang["fehlt"] == []
    assert umfang["leerfall"] is False
    # Der Erststand bleibt auch ueber eine weitere Runde die Vergleichsbasis.
    start2 = anfang(repo, ["paket/", "tests/"])
    assert ende(repo, start2, start[3]["erststand"])["fehlt"] == []


def test_modul_aus_brief_freitext_wird_gemessen(repo):
    from scripts import brief_preflight
    from pruef_stufe import block_pfade
    schreiben(repo, "paket/alt.py", "def alt():\n    pass\n")
    commit(repo)
    _, text = brief_preflight.brief_skelett("3", touches="paket")
    start = anfang(repo, block_pfade(text))
    assert ende(repo, start)["fehlt"] == ["paket/"]
    schreiben(repo, "paket/alt.py", "def alt():\n    pass\ndef neu():\n    pass\n")
    umfang = ende(repo, start)
    assert umfang["leerfall"] is False
    assert umfang["ausserhalb"] == [] and umfang["fehlt"] == []
    assert umfang["funktionen_neu"] == {"paket/alt.py": ["neu"]}


def test_erststand_ueber_fehlgeschlagene_runde_und_spaeter_erfuellt(repo):
    start1 = anfang(repo, ["neu.py", "spaeter.py"])
    erststand = start1[3]["erststand"]
    schreiben(repo, "neu.py", "def aus_fehlrunde():\n    pass\n")
    # Adapterfehler: Runde 1 wird nicht gemessen/protokolliert.
    start2 = anfang(repo, ["neu.py", "spaeter.py"])
    umfang2 = ende(repo, start2, erststand)
    assert umfang2["fehlt"] == ["spaeter.py"]
    assert umfang2["funktionen_neu"] == {}
    start3 = anfang(repo, ["neu.py", "spaeter.py"])
    schreiben(repo, "spaeter.py", "def jetzt():\n    pass\n")
    assert ende(repo, start3, erststand)["fehlt"] == []


@pytest.mark.parametrize("pfade", [None, []])
def test_ohne_block_leerfall_kein_plan_rueckfall(repo, capsys, pfade):
    schreiben(repo, "BAUPLAN.md", "<!-- reno:dateien -->\n- a.py\n<!-- /reno:dateien -->")
    start = anfang(repo, pfade)
    schreiben(repo, "a.py", "def neu():\n    pass\n")
    umfang = ende(repo, start)
    assert umfang["leerfall"] is True
    assert umfang["ausserhalb"] is None and umfang["fehlt"] is None
    assert umfang["funktionen_neu"] == {"a.py": ["neu"]}
    assert "fehlt/außerhalb: nicht gemessen, kein Block" in capsys.readouterr().err


def test_zeilen_nur_beobachtung_keine_schwelle(repo):
    start = anfang(repo, ["a.py"])
    schreiben(repo, "a.py", "# viele Zeilen\n" * 400)
    umfang = ende(repo, start)
    assert umfang["zeilen_plus"] == 400
    assert umfang["zeilen_minus"] == 2
    assert set(umfang) == {"geaendert", "ausserhalb", "fehlt", "funktionen_neu",
                           "test_ueberzaehlig", "doku_ueberzaehlig", "zeilen_plus",
                           "zeilen_minus", "leerfall"}


@pytest.mark.parametrize("fehler", ["head", "snapshot", "syntax", "git"])
def test_messfehler_laut_und_ohne_ergebnis(repo, capsys, monkeypatch, fehler):
    datei, head, stand, snapshot = anfang(repo, ["a.py"])
    if fehler == "head":
        head = None
    elif fehler == "snapshot":
        snapshot = None
    elif fehler == "syntax":
        schreiben(repo, "a.py", "def kaputt(\n")
    else:
        def kaputt(*a):
            raise RuntimeError("git nicht lesbar")
        monkeypatch.setattr(bu, "_git", kaputt)
    assert bu.messen(datei, head, stand, {}, repo, "W", vorher_stand=snapshot) is None
    assert "[UMFANG] nicht gemessen:" in capsys.readouterr().err


T0 = datetime(2026, 12, 4, 12, tzinfo=timezone.utc)


def zeile(ts="2026-12-04T12:00:01+00:00", **kw):
    obj = dict(ts=ts, welle_id="W", set_id="S", cli="test", model="m",
               erfolg=True, quittung=True, gemeldet=["a.py"], exit=0)
    obj.update(kw)
    return obj


def bericht(root, objekte):
    pfad = root / "_runtime/bau_berichte/W.jsonl"
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text("".join(json.dumps(z) + "\n" for z in objekte), encoding="utf-8")
    return pfad


def test_nachtragen_nur_eigene_zeile_und_konsumenten_gleich(tmp_path):
    from scripts import bilanz_belege, langfuse_verlust_bericht
    objekte = [zeile("2026-12-04T11:00:00+00:00"), zeile(), zeile(set_id="fremd")]
    pfad = bericht(tmp_path, objekte)
    von = datetime(2026, 12, 4, tzinfo=timezone.utc)
    bis = datetime(2026, 12, 5, tzinfo=timezone.utc)
    bilanz = bilanz_belege.bau_berichte("W", tmp_path)
    verlust = langfuse_verlust_bericht.bau_berichte_lesen([(tmp_path, "S")], von, bis)
    assert len(verlust) == 3
    assert bu.nachtragen(tmp_path, "W", "S", {"leerfall": False}, t0=T0)
    nachher = [json.loads(z) for z in pfad.read_text(encoding="utf-8").splitlines()]
    assert nachher[0] == objekte[0] and nachher[2] == objekte[2]
    assert nachher[1] == dict(objekte[1], umfang={"leerfall": False})
    assert bilanz_belege.bau_berichte("W", tmp_path) == bilanz
    assert langfuse_verlust_bericht.bau_berichte_lesen([(tmp_path, "S")], von, bis) == verlust
    assert list(pfad.parent.iterdir()) == [pfad]


@pytest.mark.parametrize("objekte", [[], [zeile("2026-12-04T11:00:00+00:00")],
                                      [zeile(), zeile()], [zeile(welle_id="fremd")]])
def test_nachtragen_fehlend_oder_mehrdeutig_nichts_geschrieben(tmp_path, capsys, objekte):
    pfad = bericht(tmp_path, objekte)
    original = pfad.read_bytes()
    assert bu.nachtragen(tmp_path, "W", "S", {}, t0=T0) is False
    assert pfad.read_bytes() == original
    assert "[UMFANG] nicht gemessen:" in capsys.readouterr().err


def test_nachtragen_ohne_bericht_laut(tmp_path, capsys):
    assert bu.nachtragen(tmp_path, "W", "S", {}, t0=T0) is False
    assert not (tmp_path / "_runtime").exists()
    assert "[UMFANG] nicht gemessen:" in capsys.readouterr().err


def test_nachtragen_und_echter_append_verlieren_keine_zeile(repo, monkeypatch, capsys):
    from concurrent.futures import ThreadPoolExecutor
    from contextlib import contextmanager
    import threading
    from types import SimpleNamespace
    import bau_umfang as writer_umfang
    from scripts import build

    pfad = bericht(repo, [zeile()])
    original_sperre = bu.bericht_sperre
    original_temp = bu.tempfile.NamedTemporaryFile
    lokal = threading.local()
    versucht = threading.Event()
    los = threading.Event()
    aktiv = []

    @contextmanager
    def beobachtete_sperre(directory):
        if threading.current_thread() is not threading.main_thread():
            versucht.set()
        with original_sperre(directory):
            # Echte OS-Sperre bleibt bestehen; beobachtet wird nur ihr Vertrag.
            assert not aktiv
            aktiv.append(threading.get_ident())
            lokal.gesperrt = True
            try:
                yield
            finally:
                lokal.gesperrt = False
                aktiv.pop()

    def temp_mit_konkurrent(**kwargs):
        # Genau die gefaehrliche Luecke: alter Bericht gelesen, noch nicht ersetzt.
        assert lokal.gesperrt
        los.set()
        # 30 s nur Hangsicherung des Tests, Synchronisation durch Events, kein sleep.
        assert versucht.wait(30), "Append muss dieselbe Sperre betreten"
        return original_temp(**kwargs)

    args = SimpleNamespace(out_dir=str(repo), welle_id="W", set_id="fremd",
                           _bericht_pfade=["a.py"], _bericht_quittung=True,
                           cli="test", model="m")

    def append():
        assert los.wait(30)
        build._schreibe_bau_bericht(args, 0)

    monkeypatch.setattr(bu, "bericht_sperre", beobachtete_sperre)
    monkeypatch.setattr(writer_umfang, "bericht_sperre", beobachtete_sperre)
    monkeypatch.setattr(bu.tempfile, "NamedTemporaryFile", temp_mit_konkurrent)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(append)
        try:
            assert bu.nachtragen(repo, "W", "S", {"leerfall": False}, t0=T0)
        finally:
            los.set()
        future.result(timeout=30)
    objekte = [json.loads(z) for z in pfad.read_text(encoding="utf-8").splitlines()]
    assert len(objekte) == 2
    assert objekte[0] == dict(zeile(), umfang={"leerfall": False})
    assert objekte[1]["set_id"] == "fremd" and objekte[1]["gemeldet"] == ["a.py"]
    assert "umfang" not in objekte[1]
    assert not capsys.readouterr().err
    assert list(pfad.parent.iterdir()) == [pfad]  # keine neue Sperr-/Zustandsdatei


@pytest.mark.parametrize("modul", [False, True])
def test_echter_graph_pfad_mit_fake_bauer_und_fehlrunde(repo, monkeypatch, modul):
    # Nur die Fremd-CLI ist Fake; Git, Snapshot, Messung und Bericht sind echt.
    import graph_prototype_w_graph2 as graph
    if modul:
        schreiben(repo, "paket/alt.py", "def alt():\n    pass\n")
        commit(repo)
    neu_pfad = "paket/neu.py" if modul else "neu.py"
    datei = auftrag(repo, ["paket/" if modul else "neu.py", "a.py"])
    from subprocess import run as real_run
    runden = []

    def fake_bau(cmd, **kwargs):
        if len(cmd) > 1 and str(cmd[1]) == str(graph.BUILD_SCRIPT):
            runden.append(cmd)
            if len(runden) == 1:
                schreiben(repo, neu_pfad, "def aus_fehlrunde():\n    pass\n")
                return subprocess.CompletedProcess(cmd, 1, "", "Adapterfehler")
            schreiben(repo, "a.py", "def neu():\n    pass\n")
            bericht(repo, [zeile(datetime.now(timezone.utc).isoformat())])
            return subprocess.CompletedProcess(cmd, 0, "", "")
        return real_run(cmd, **{**kwargs, **verborgen_kwargs(kwargs.get("creationflags", 0))})

    monkeypatch.setattr(graph, "_require_test_welle", lambda *a, **k: None)
    monkeypatch.setattr(graph.subprocess, "run", fake_bau)
    state = dict(welle_id="W", set_id="S", native="claude", workspace_root=str(repo),
                 build_cli="opencode", build_model="m", build_task_file=str(datei),
                 build_out_dir=str(repo / "out"), bau_commits=0)
    up1 = graph.build_node(state)
    assert up1["build_returncode"] == 1
    assert not (repo / "_runtime").exists()
    state.update(up1)
    up2 = graph.build_node(state)
    assert up2["build_returncode"] == 0
    assert "umfang_erststand" not in up2
    obj = json.loads((repo / "_runtime/bau_berichte/W.jsonl").read_text(encoding="utf-8"))
    assert obj["umfang"]["fehlt"] == []
    assert obj["umfang"]["geaendert"] == ["a.py"]
    assert obj["umfang"]["funktionen_neu"] == {"a.py": ["neu"]}
