"""Tests Starter und Vorflug Runde 1 (W-PR2-R1 E4). Keine echten Modell-Aufrufe, kein
echter Server, kein echtes nvidia-smi/gitleaks: Quellen sind ersetzt, der Server ist ein
kleiner lokaler Test-HTTP-Server."""
import copy
import hashlib
import json
import shutil
import re
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts" / "bench" / "pruefreihe2"))
import r1_start as rs  # noqa: E402

# Testmaterial: Kopie der Laufliste aus Beleg pruefreihe2 (Etappe 5.1b, #3547).
LISTE = Path(__file__).resolve().parent / "fixtures" / "pruefreihe2_r1" / "r1_laeufe.json"
ROLLE_REIHE2 = Path(__file__).resolve().parent / "fixtures" / "pruefreihe2_r1" / "ks-pruefer_reihe2.md"
PLAN = REPO / "tests" / "fixtures" / "bauplaene_testdaten" / "PLAN_W-PR2-R1.md"
BONSAI = "Ternary-Bonsai-2-27B-PQ2_0.gguf"
QWEN = "Qwen3.8-27B-UD-Q4_K_M.gguf"


@pytest.fixture(scope="module")
def gm():
    return rs.lade_gm()


@pytest.fixture()
def cfg():
    # Die Reihe 2 lief mit dieser Fassung von ks-pruefer.md; der Startschutz
    # `rollen-sha` haelt sie bei geaenderter Rolle weiter an (#6301).
    c = rs.lade_liste(LISTE)
    c["gemeinsam"]["rolle"] = ROLLE_REIHE2.relative_to(REPO).as_posix()
    return c


# ------------------------------------------------------------------ Liste

def _plan_tabelle():
    """Zeilen der Paar-Liste aus Plan Abschnitt 3: nr -> (modell, effort, gruppe, parallel)."""
    text = PLAN.read_text(encoding="utf-8")
    teil = text.split("## 3. Paar-Liste", 1)[1].split("**Zählung:**", 1)[0]
    zeilen = {}
    for z in teil.splitlines():
        sp = [c.strip().strip("`") for c in z.strip().strip("|").split("|")]
        if len(sp) >= 9 and re.fullmatch(r"[0-9]+|[BK][0-9]", sp[0]):
            zeilen[sp[0]] = (sp[2], sp[3], sp[4], int(sp[5]))
    return zeilen


def test_liste_26_paare_und_passt_zu_plan_3(cfg):
    plan = _plan_tabelle()
    assert len(plan) == 26, "Plan-Tabelle falsch gelesen"
    assert len(cfg["paare"]) == 26
    assert {p["nr"] for p in cfg["paare"]} == set(plan)
    for p in cfg["paare"]:
        assert (p["modell"], p["effort"], p["gruppe"], p["parallel"]) == plan[p["nr"]], p["nr"]


def test_liste_nicht_gemessene_fehlen_und_pflichtpaare_da(cfg):
    nrn = {p["nr"] for p in cfg["paare"]}
    assert not nrn & {"10", "12", "14"}
    assert {"K1", "K2", "B1", "B2", "B3", "B4"} <= nrn
    je = {g: sum(1 for p in cfg["paare"] if p["gruppe"] == g) for g in rs.GRUPPEN}
    assert je == {"claude": 5, "opencode": 10, "pi": 7, "lokal": 4}


def test_liste_muse_heisst_contributor_und_abdichtungsschalter(cfg):
    by = {p["nr"]: p for p in cfg["paare"]}
    for nr in ("17", "18"):
        assert by[nr]["modellname_auswertung"] == "Muse Spark 1.3 contributor"
        assert by[nr]["modell"].endswith("muse-spark-1.3-contributor")
    for p in cfg["paare"]:
        assert p["teilweise"] == (p["gruppe"] != "claude"), p["nr"]
    assert cfg["paare"][0]["nr"] == "2", "Opus zuerst"
    lokal = [p["nr"] for p in cfg["paare"] if p["gruppe"] == "lokal"]
    assert lokal == ["9", "8", "K2", "K1"], "Plan 5.1: pi vor opencode"


def test_liste_gemeinsam_und_rollen_sha(cfg):
    g = cfg["gemeinsam"]
    assert (g["runde"], g["suffix"], g["messauftrag"]) == (1, "paar_v4a", "ohne-pf1")
    assert g["pruefgut_ordner"] == "plan/belege/pruefreihe2/v4a"
    assert rs.sha_rolle(REPO / g["rolle"]) == g["rolle_sha256"]


def test_exit_code_gleich_messlaeufer(gm):
    assert rs.PR2_EXIT_UNTERBROCHEN == gm.PR2_EXIT_UNTERBROCHEN == 3


def test_liste_fehler_werden_laut(tmp_path, cfg):
    kaputt = copy.deepcopy(cfg)
    del kaputt["paare"][0]["effort"]
    d = tmp_path / "l.json"
    d.write_text(json.dumps(kaputt), encoding="utf-8")
    with pytest.raises(rs.ListenFehler):
        rs.lade_liste(d)
    with pytest.raises(rs.ListenFehler):
        rs.waehle(cfg, nummern=["999"])


def test_auswahl_gruppe_und_einzelpaar(cfg):
    assert [p["nr"] for p in rs.waehle(cfg, nummern=["2"])] == ["2"]
    assert len(rs.waehle(cfg, gruppen=["pi"])) == 7
    assert [p["nr"] for p in rs.waehle(cfg, gruppen=["claude"], nummern=["B1", "2"])] == ["2", "B1"]


def test_argv_aufruf_vorlage(cfg):
    by = {p["nr"]: p for p in cfg["paare"]}
    a = rs.argv_fuer(cfg, by["2"])
    assert a[1:] == ["scripts/bench/gobias/gobias_messung.py", "pruefreihe", "--modell",
                     "claude:claude-opus-5-5", "--runde", "1", "--suffix", "paar_v4a", "--effort",
                     "medium", "--parallel", "4", "--pruefgut-ordner",
                     "plan/belege/pruefreihe2/v4a", "--messauftrag", "ohne-pf1"]
    b = rs.argv_fuer(cfg, by["4"], nachfahren=True, serienstopp_aus=True)
    assert "--abdichtung-teilweise-zulassen" in b
    assert "--laufausfaelle-nachfahren" in b and "--serienstopp-aus" in b
    for x in (a, b):
        assert "--ohne-fruehabbruch" not in x and "--nur-faelle" not in x
    assert "--laufausfaelle-nachfahren" not in a


def test_ohne_auswahl_startet_nichts(capsys):
    assert rs.main(["--liste", str(LISTE)]) == 2
    assert "ohne Auswahl" in capsys.readouterr().err


def test_katalog_startet_ohne_sichtbares_fenster(monkeypatch):
    """Der echte Katalogpfad muss den Fensterschutz an den Prozess weitergeben."""
    import start_hilfe

    aufrufe = []

    def run(argv, **kwargs):
        aufrufe.append((argv, kwargs))
        return rs.subprocess.CompletedProcess(argv, 0, stdout="test-modell\n")

    monkeypatch.setattr(rs.subprocess, "run", run)
    assert rs.Quellen().katalog("pi") == "test-modell\n"
    assert len(aufrufe) == 1
    argv, kwargs = aufrufe[0]
    assert argv == ["pi", "--list-models"]
    erwartet = start_hilfe.verborgen_kwargs()
    fenster = {k: v for k, v in kwargs.items() if k in {"creationflags", "startupinfo"}}
    assert fenster == erwartet
    if rs.os.name == "nt":
        assert kwargs["creationflags"] & start_hilfe.CREATE_NO_WINDOW
    assert kwargs["shell"] == (rs.os.name == "nt")


# ------------------------------------------------------------------ Lokaler Test-Server

class _Server:
    """Spielt /health, /props, /slots eines llama-servers."""

    def __init__(self, datei=BONSAI, build="b10754-2459f68b5", n_ctx=204800):
        antworten = {"/health": {"status": "ok"},
                     "/props": {"model_path": "X:\\modelle\\x\\" + datei, "build_info": build},
                     "/slots": [{"id": 0, "n_ctx": n_ctx}]}

        class H(BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                if self.path in antworten:
                    body = json.dumps(antworten[self.path]).encode()
                    self.send_response(200)
                else:
                    body, _ = b"{}", self.send_response(404)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass
        self.httpd = HTTPServer(("127.0.0.1", 0), H)
        self.url = "http://127.0.0.1:%d" % self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()


class _Q(rs.Quellen):
    """Quellen ohne Aussenwelt."""

    def __init__(self, watt=315.0, pi_grenze=32768, katalog=None, **kw):
        super().__init__(**kw)
        self.watt, self.pi_grenze, self._k = watt, pi_grenze, katalog

    def stromlimit_w(self):
        if self.watt is None:
            raise rs.QuelleFehlt("nvidia-smi fehlt")
        return self.watt

    def pi_ausgabe_grenze(self, anbieter, modell):
        return self.pi_grenze

    def katalog(self, harness):
        if self._k is None:
            raise rs.QuelleFehlt("Katalog %s nicht lesbar" % harness)
        return self._k[harness]


def _ok_scan(*a, **k):
    return rs.Pruefung("pruefgut-scan", True, "-", "bestanden (Test)")


@pytest.fixture()
def server():
    s = _Server()
    yield s
    s.stop()


def _lokal_cfg(cfg, url):
    c = copy.deepcopy(cfg)
    c["lokal"]["url"] = url
    return c


def _paar(cfg, nr):
    return next(p for p in cfg["paare"] if p["nr"] == nr)


KATALOG = {"opencode": "bonsai/x\n", "pi": "bonsai-lokal bonsai-2 204.8K\nqwen-lokal qwen 204.8K\n"}


def test_vorflug_lokal_passt(cfg, gm, server):
    c = _lokal_cfg(cfg, server.url)
    with mock.patch.object(rs, "_scan_pruefung", _ok_scan):
        erg = rs.vorflug(c, _paar(c, "9"), gm=gm, q=_Q(katalog=KATALOG))
    falsch = [p for p in erg if not p.ok]
    assert not falsch, falsch
    namen = {p.name for p in erg}
    assert {"server-health", "model_path", "build_info", "slots", "stromlimit", "ausgabe-grenze"} <= namen


def test_vorflug_abdichtung_fehlschlag_startet_nicht(cfg, gm):
    """Wirft die Abdichtungs-Abfrage (kein Eintrag), ist die Pruefung nicht bestanden."""
    with mock.patch.object(rs, "_scan_pruefung", _ok_scan),             mock.patch.object(gm, "pr2_abdichtung_stand", side_effect=KeyError("kein Eintrag")):
        erg = rs.vorflug(cfg, _paar(cfg, "2"), gm=gm, q=_Q(katalog=KATALOG))
    a = next(p for p in erg if p.name == "abdichtung")
    assert not a.ok and "KeyError" in a.ist
    _, ok = rs.vorflug_text(_paar(cfg, "2"), erg)
    assert not ok


def test_vorflug_falscher_model_path_startet_nicht(cfg, gm, server):
    """Paar K2 (Qwen) gegen einen laufenden Bonsai-Server: Abbruch mit Soll und Ist."""
    c = _lokal_cfg(cfg, server.url)
    with mock.patch.object(rs, "_scan_pruefung", _ok_scan):
        erg = rs.vorflug(c, _paar(c, "K2"), gm=gm, q=_Q(katalog=KATALOG))
    mp = next(p for p in erg if p.name == "model_path")
    assert not mp.ok and QWEN in mp.soll and BONSAI in mp.ist
    text, ok = rs.vorflug_text(_paar(c, "K2"), erg)
    assert not ok and "startet nicht" in text and "Soll" in text and "Ist" in text


def test_lauf_startet_bei_falschem_model_path_nicht(cfg, gm, server, tmp_path):
    c = _lokal_cfg(cfg, server.url)
    aufrufe = []
    args = mock.Mock(neu=False, scan_neu=False, laufausfaelle_nachfahren=False, serienstopp_aus=False)
    with mock.patch.object(rs, "_scan_pruefung", _ok_scan):
        rc = rs.lauf(c, [_paar(c, "K2")], args, repo=tmp_path, gm=gm, q=_Q(katalog=KATALOG),
                     starte=lambda argv, log: aufrufe.append(argv) or 0, ausgabe=lambda *a: None)
    assert aufrufe == [] and rc == 1


@pytest.mark.parametrize("kw,erwartet", [
    ({"build": "b9999-xxxx"}, "build_info"),
    ({"n_ctx": 98304}, "slots"),
])
def test_vorflug_lokal_abweichung_server(cfg, gm, kw, erwartet):
    s = _Server(**kw)
    try:
        c = _lokal_cfg(cfg, s.url)
        with mock.patch.object(rs, "_scan_pruefung", _ok_scan):
            erg = rs.vorflug(c, _paar(c, "9"), gm=gm, q=_Q(katalog=KATALOG))
    finally:
        s.stop()
    assert [p.name for p in erg if not p.ok] == [erwartet]


def test_vorflug_stromlimit_und_ausgabe_grenze(cfg, gm, server):
    c = _lokal_cfg(cfg, server.url)
    with mock.patch.object(rs, "_scan_pruefung", _ok_scan):
        erg = rs.vorflug(c, _paar(c, "9"), gm=gm, q=_Q(watt=350.0, pi_grenze=8192, katalog=KATALOG))
        opencode = rs.vorflug(c, _paar(c, "8"), gm=gm, q=_Q(katalog=KATALOG))
    assert sorted(p.name for p in erg if not p.ok) == ["ausgabe-grenze", "stromlimit"]
    st = next(p for p in erg if p.name == "stromlimit")
    assert "315" in st.soll and "350" in st.ist
    assert not [p for p in opencode if not p.ok], "opencode lokal: Grenze 32768 aus dem Provider-Eintrag"


def test_fehlende_quelle_blockiert_server_aus(cfg, gm):
    """Port ohne Server: /health nicht lesbar -> Quelle fehlt, kein Bestehen."""
    s = _Server()
    url = s.url
    s.stop()
    c = _lokal_cfg(cfg, url)
    with mock.patch.object(rs, "_scan_pruefung", _ok_scan):
        erg = rs.vorflug(c, _paar(c, "9"), gm=gm, q=_Q(katalog=KATALOG))
    h = next(p for p in erg if p.name == "server-health")
    assert not h.ok and "Quelle fehlt" in h.ist


def test_fehlende_quelle_blockiert_smi_und_katalog(cfg, gm, server):
    c = _lokal_cfg(cfg, server.url)
    with mock.patch.object(rs, "_scan_pruefung", _ok_scan):
        erg = rs.vorflug(c, _paar(c, "9"), gm=gm, q=_Q(watt=None, katalog=None))
    schlecht = {p.name: p for p in erg if not p.ok}
    assert {"stromlimit", "katalog"} <= set(schlecht)
    assert all("Quelle fehlt" in p.ist for p in schlecht.values())


# ------------------------------------------------------------------ Pruefgut-Scan, Rolle

def _mini_repo(tmp_path, cfg, treffer=("a.md:1 generic-api-key",)):
    """Kleines Repo mit Rollendatei und einem Pruefgut-Fall; Rueckgabe (cfg, repo)."""
    repo = tmp_path / "repo"
    (repo / ".opencode" / "agent").mkdir(parents=True)
    rolle = repo / ".opencode" / "agent" / "ks-pruefer.md"
    rolle.write_text("rolle\n", encoding="utf-8")
    ordner = repo / "pg"
    ordner.mkdir()
    fall = repo / "faelle" / "r1-f01.md"
    fall.parent.mkdir()
    fall.write_text("Fall\n", encoding="utf-8")
    stand = tmp_path / "stand" / "r1-f01"
    stand.mkdir(parents=True)
    (stand / "a.md").write_text("stand\n", encoding="utf-8")
    manifest = rs.lade_gm().pr2_pruefgut_modul().stand_manifest(stand)[0]
    kenn = {"faelle": [{"fall": "r1-f01", "fall_datei": "faelle/r1-f01.md",
                        "stand_manifest_sha256": manifest,
                        "fall_sha256": hashlib.sha256(
                            fall.read_text(encoding="utf-8").encode("utf-8")).hexdigest(),
                        "stand_ordner": str(stand),
                        "stand_gitleaks": {"treffer": len(treffer), "orte": list(treffer)}}]}
    (ordner / "kennliste_r1.json").write_text(json.dumps(kenn), encoding="utf-8")
    c = copy.deepcopy(cfg)
    c["gemeinsam"].update(pruefgut_ordner="pg", rolle=".opencode/agent/ks-pruefer.md",
                          rolle_sha256=rs.sha_rolle(rolle))
    return c, repo


class _Scan(_Q):
    def __init__(self, funde_stand=(), funde_fall=(), version="gitleaks 8.30.1", **kw):
        super().__init__(**kw)
        self.funde_stand, self.funde_fall, self.version, self.aufrufe = \
            list(funde_stand), list(funde_fall), version, 0

    def gitleaks_version(self):
        if self.version is None:
            raise rs.QuelleFehlt("gitleaks nicht gefunden (PATH)")
        return self.version

    def gitleaks(self, pfad):
        self.aufrufe += 1
        return self.funde_stand if "stand" in Path(pfad).parts else self.funde_fall


def test_scan_bestanden_und_abgelegt(cfg, tmp_path):
    c, repo = _mini_repo(tmp_path, cfg)
    q = _Scan(funde_stand=["a.md:1 generic-api-key"], cache_dir=tmp_path / "cache")
    p = rs._scan_pruefung(c, q, repo, False)
    assert p.ok, p
    n = q.aufrufe
    assert n == 2
    p2 = rs._scan_pruefung(c, q, repo, False)
    assert p2.ok and q.aufrufe == n, "zweiter Start liest das abgelegte Ergebnis"
    rs._scan_pruefung(c, q, repo, True)
    assert q.aufrufe == 2 * n, "--scan-neu scannt neu"


def test_scan_neuer_stand_treffer_blockiert(cfg, tmp_path):
    c, repo = _mini_repo(tmp_path, cfg)
    q = _Scan(funde_stand=["a.md:1 generic-api-key", "neu.md:9 generic-api-key"],
              cache_dir=tmp_path / "cache")
    p = rs._scan_pruefung(c, q, repo, False)
    assert not p.ok and "neu.md:9" in p.ist and "0 Treffer" in p.soll
    assert not (tmp_path / "cache").exists(), "kein Bestehen abgelegt"


def test_scan_treffer_im_fall_text_blockiert(cfg, tmp_path):
    c, repo = _mini_repo(tmp_path, cfg)
    q = _Scan(funde_stand=["a.md:1 generic-api-key"], funde_fall=["r1-f01.md:1 generic-api-key"],
              cache_dir=tmp_path / "cache")
    p = rs._scan_pruefung(c, q, repo, False)
    assert not p.ok and "Fall-Texte 1 Treffer" in p.ist


def test_scan_gitleaks_fehlt_blockiert_das_paar(cfg, gm, tmp_path):
    c, repo = _mini_repo(tmp_path, cfg)
    q = _Scan(version=None, katalog=KATALOG, cache_dir=tmp_path / "cache")
    erg = rs.vorflug(c, _paar(c, "2"), gm=gm, q=q, repo=repo)
    s = next(p for p in erg if p.name == "pruefgut-scan")
    assert not s.ok and "Quelle fehlt" in s.ist and "gitleaks" in s.ist
    _, ok = rs.vorflug_text(_paar(c, "2"), erg)
    assert not ok


def test_scan_fall_text_fehlt_oder_sha_weicht_ab(cfg, tmp_path):
    c, repo = _mini_repo(tmp_path, cfg)
    q = _Scan(cache_dir=tmp_path / "cache")
    (repo / "faelle" / "r1-f01.md").write_text("anders\n", encoding="utf-8")
    p = rs._scan_pruefung(c, q, repo, False)
    assert not p.ok and "sha weicht ab: r1-f01" in p.ist
    (repo / "faelle" / "r1-f01.md").unlink()
    p = rs._scan_pruefung(c, q, repo, False)
    assert not p.ok and "fehlen: r1-f01" in p.ist
    assert q.aufrufe == 0


def test_scan_merker_da_stand_ordner_fehlt_nicht_bestanden(cfg, tmp_path):
    """Der Merker spart nur gitleaks; das Vorliegen der Staende wird bei jedem Start geprueft."""
    c, repo = _mini_repo(tmp_path, cfg)
    q = _Scan(funde_stand=["a.md:1 generic-api-key"], cache_dir=tmp_path / "cache")
    assert rs._scan_pruefung(c, q, repo, False).ok
    n = q.aufrufe
    shutil.rmtree(tmp_path / "stand" / "r1-f01")
    p = rs._scan_pruefung(c, q, repo, False)
    assert not p.ok and "Stand-Ordner fehlt: r1-f01" in p.ist
    assert q.aufrufe == n, "kein gitleaks-Lauf, kein Bestehen"


def test_scan_merker_da_stand_inhalt_geaendert_nicht_bestanden(cfg, tmp_path):
    """Der Merker sagt nichts ueber den Inhalt: geaenderter Stand -> nicht bestanden, ohne gitleaks."""
    c, repo = _mini_repo(tmp_path, cfg)
    q = _Scan(funde_stand=["a.md:1 generic-api-key"], cache_dir=tmp_path / "cache")
    assert rs._scan_pruefung(c, q, repo, False).ok
    n = q.aufrufe
    (tmp_path / "stand" / "r1-f01" / "a.md").write_text("veraendert\n", encoding="utf-8")
    p = rs._scan_pruefung(c, q, repo, False)
    assert not p.ok and "Stand-Manifest weicht ab: r1-f01" in p.ist
    assert q.aufrufe == n
    (tmp_path / "stand" / "r1-f01" / "a.md").write_text("stand\n", encoding="utf-8")
    (tmp_path / "stand" / "r1-f01" / "neu.md").write_text("x\n", encoding="utf-8")
    assert not rs._scan_pruefung(c, q, repo, False).ok, "zusaetzliche Datei zaehlt auch"


def test_scan_merker_gilt_nur_fuer_dasselbe_pruefgut(cfg, tmp_path):
    """Ein Merker mit anderer Kennliste-sha im Inhalt gilt nicht (gleicher Dateiname)."""
    c, repo = _mini_repo(tmp_path, cfg)
    q = _Scan(funde_stand=["a.md:1 generic-api-key"], cache_dir=tmp_path / "cache")
    assert rs._scan_pruefung(c, q, repo, False).ok
    n = q.aufrufe
    for f in (tmp_path / "cache").glob("schluessel_scan_*.json"):
        d = json.loads(f.read_text(encoding="utf-8"))
        d["kennliste_sha256"] = "0" * 64
        f.write_text(json.dumps(d), encoding="utf-8")
    assert rs._scan_pruefung(c, q, repo, False).ok
    assert q.aufrufe == 2 * n, "fremder Merker -> neu gescannt"


def test_scan_fall_sha_wie_kennliste_bei_crlf_und_bom(cfg, tmp_path):
    """Kennliste-sha = sha256 des gelesenen Textes (pruefgut_bau.sha256_text), nicht der Rohbytes."""
    c, repo = _mini_repo(tmp_path, cfg)
    fall = repo / "faelle" / "r1-f01.md"
    fall.write_bytes(b"\xef\xbb\xbfFall\r\nzwei\r\n")
    text = fall.read_text(encoding="utf-8")
    assert text != fall.read_bytes().decode("utf-8")
    kpfad = repo / "pg" / "kennliste_r1.json"
    kenn = json.loads(kpfad.read_text(encoding="utf-8"))
    kenn["faelle"][0]["fall_sha256"] = hashlib.sha256(text.encode("utf-8")).hexdigest()
    assert kenn["faelle"][0]["fall_sha256"] != hashlib.sha256(fall.read_bytes()).hexdigest()
    kpfad.write_text(json.dumps(kenn), encoding="utf-8")
    q = _Scan(funde_stand=["a.md:1 generic-api-key"], cache_dir=tmp_path / "cache")
    p = rs._scan_pruefung(c, q, repo, False)
    assert p.ok, p


def test_vorflug_cloud_paar_bestanden_und_rollen_sha(cfg, gm, tmp_path):
    c, repo = _mini_repo(tmp_path, cfg)
    q = _Scan(funde_stand=["a.md:1 generic-api-key"], katalog=KATALOG, cache_dir=tmp_path / "cache")
    erg = rs.vorflug(c, _paar(c, "2"), gm=gm, q=q, repo=repo)
    assert all(p.ok for p in erg), [p for p in erg if not p.ok]
    (repo / ".opencode" / "agent" / "ks-pruefer.md").write_text("geaendert\n", encoding="utf-8")
    erg = rs.vorflug(c, _paar(c, "2"), gm=gm, q=q, repo=repo)
    assert [p.name for p in erg if not p.ok] == ["rollen-sha"]


def test_rollen_sha_zeilenenden_unabhaengig(tmp_path):
    lf, crlf, anders = tmp_path / "lf.md", tmp_path / "crlf.md", tmp_path / "x.md"
    lf.write_bytes(b"a\nb\n")
    crlf.write_bytes(b"a\r\nb\r\n")
    anders.write_bytes(b"a\nc\n")
    assert rs.sha_rolle(lf) == rs.sha_rolle(crlf)
    assert rs.sha_rolle(lf) != rs.sha_rolle(anders)


def test_vorflug_rollen_sha_bei_crlf_checkout(cfg, gm, tmp_path):
    c, repo = _mini_repo(tmp_path, cfg)
    q = _Scan(funde_stand=["a.md:1 generic-api-key"], katalog=KATALOG, cache_dir=tmp_path / "cache")
    rolle = repo / ".opencode" / "agent" / "ks-pruefer.md"
    rolle.write_bytes(rolle.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    erg = rs.vorflug(c, _paar(c, "2"), gm=gm, q=q, repo=repo)
    assert all(p.ok for p in erg), [p for p in erg if not p.ok]


def test_vorflug_katalog_fehlt_und_abdichtung(cfg, gm, tmp_path):
    c, repo = _mini_repo(tmp_path, cfg)
    q = _Scan(funde_stand=["a.md:1 generic-api-key"], katalog={"opencode": "andere/modell\n", "pi": ""},
              cache_dir=tmp_path / "cache")
    erg = rs.vorflug(c, _paar(c, "4"), gm=gm, q=q, repo=repo)
    k = next(p for p in erg if p.name == "katalog")
    assert not k.ok and "zai/glm-5.3-flash" in k.soll and "fehlt" in k.ist
    # Abdichtung: Paar opencode ohne Zulassung -> der Messlaeufer lehnt ab, das Paar startet nicht
    c2 = copy.deepcopy(c)
    _paar(c2, "4")["teilweise"] = False
    erg = rs.vorflug(c2, _paar(c2, "4"), gm=gm, q=_Scan(katalog=KATALOG, cache_dir=tmp_path / "c2"),
                     repo=repo)
    a = next(p for p in erg if p.name == "abdichtung")
    assert not a.ok and "abdichtung-teilweise-zulassen" in a.ist.replace("_", "-")


def test_vorflug_unbekanntes_modell_und_denkstufe(cfg, gm, tmp_path):
    c, repo = _mini_repo(tmp_path, cfg)
    p = dict(_paar(c, "2"), modell="kein-cli-modell-paar")
    erg = rs.vorflug(c, p, gm=gm, q=_Scan(katalog=KATALOG, cache_dir=tmp_path / "c"), repo=repo)
    assert not erg[0].ok and erg[0].name == "modell"
    p = dict(_paar(c, "2"), effort="enorm")
    erg = rs.vorflug(c, p, gm=gm, q=_Scan(katalog=KATALOG, cache_dir=tmp_path / "c"), repo=repo)
    assert "denkstufe-parallel" in [x.name for x in erg if not x.ok]
    p = dict(_paar(c, "2"), parallel=9)
    erg = rs.vorflug(c, p, gm=gm, q=_Scan(katalog=KATALOG, cache_dir=tmp_path / "c"), repo=repo)
    assert "denkstufe-parallel" in [x.name for x in erg if not x.ok]


# ------------------------------------------------------------------ Ablauf, Exit 3

def _args(**kw):
    d = dict(neu=False, scan_neu=False, laufausfaelle_nachfahren=False, serienstopp_aus=False)
    d.update(kw)
    return mock.Mock(**d)


def test_exit_3_haelt_die_gruppe_an_andere_laufen_weiter(cfg, gm, tmp_path):
    paare = [_paar(cfg, n) for n in ("2", "6", "23", "4")]      # claude: 2, 6, 23 · opencode: 4
    paare[1] = dict(paare[1], modell="claude:fixture-6")
    rc_je = {"claude:claude-opus-5-5": 0, "claude:fixture-6": 3}
    gestartet, meldungen = [], []

    def starte(argv, log):
        m = argv[argv.index("--modell") + 1]
        gestartet.append(m)
        return rc_je.get(m, 0)
    with mock.patch.object(rs, "vorflug", lambda *a, **k: []):
        rc = rs.lauf(cfg, paare, _args(), repo=tmp_path, starte=starte, ausgabe=meldungen.append)
    assert gestartet == ["claude:claude-opus-5-5", "claude:fixture-6", "opencode:zai/glm-5.3-flash"]
    assert rc == 3
    assert any("GRUPPE claude ANGEHALTEN nach #6" in m for m in meldungen)
    assert any("#23: nicht gestartet" in m for m in meldungen)
    stand = json.loads((tmp_path / "_runtime" / "pruefreihe2" / "r1_stand_claude.json")
                       .read_text(encoding="utf-8"))
    assert stand["2"]["status"] == "fertig" and stand["6"]["status"] == "unterbrochen"
    assert "23" not in stand


def test_wiederaufnahme_ueberspringt_fertige_und_reicht_nachfahren_durch(cfg, tmp_path):
    paare = [_paar(cfg, "2"), _paar(cfg, "6")]
    paare[1] = dict(paare[1], modell="claude:fixture-6")
    aufrufe = []
    def erst(argv, log):
        aufrufe.append(argv)
        return 3 if "claude:fixture-6" in argv else 0
    with mock.patch.object(rs, "vorflug", lambda *a, **k: []):
        rs.lauf(cfg, paare, _args(), repo=tmp_path, starte=erst, ausgabe=lambda *a: None)
        assert len(aufrufe) == 2
        aufrufe.clear()
        rc = rs.lauf(cfg, paare, _args(laufausfaelle_nachfahren=True), repo=tmp_path,
                     starte=lambda a, l: aufrufe.append(a) or 0, ausgabe=lambda *a: None)
    assert rc == 0 and len(aufrufe) == 1                       # #2 fertig -> uebersprungen
    assert "--laufausfaelle-nachfahren" in aufrufe[0] and "claude:fixture-6" in aufrufe[0]


def test_vorflug_fehlschlag_eines_paars_haelt_andere_nicht_an(cfg, tmp_path):
    paare = [_paar(cfg, "2"), _paar(cfg, "B1")]
    aufrufe = []
    text = {"2": [rs.Pruefung("rollen-sha", False, "a", "b")], "B1": []}

    def vf(cfg_, p, **k):
        return text[p["nr"]]
    with mock.patch.object(rs, "vorflug", vf):
        rc = rs.lauf(cfg, paare, _args(), repo=tmp_path, starte=lambda a, l: aufrufe.append(a) or 0,
                     ausgabe=lambda *a: None)
    assert len(aufrufe) == 1 and "claude-sonnet-5-5" in " ".join(aufrufe[0])
    assert rc == 1


def test_ort_relative_liste_kommt_aus_papier_root(cfg, tmp_path, monkeypatch, capsys):
    """Faengt: eine relative --liste wird weiter im Code-Baum gesucht (#3544)."""
    from _ort_hilfe import ohne_orte
    ohne_orte(monkeypatch)
    monkeypatch.setenv("KS_PAPIER_ROOT", str(tmp_path))
    monkeypatch.chdir(tmp_path)   # main() wechselt das Arbeitsverzeichnis; hier zurueckgesetzt
    liste = copy.deepcopy(cfg)
    next(p for p in liste["paare"] if p["nr"] == "2")["name"] = "ORT-MARKE-3544"
    ziel = tmp_path / "docs" / "belege" / "pruefreihe2" / "ort_3544.json"
    ziel.parent.mkdir(parents=True)
    ziel.write_text(json.dumps(liste), encoding="utf-8")
    rc = rs.main(["--liste", rs.wurzeln.REL_BELEGE + "/pruefreihe2/ort_3544.json", "--paar", "2",
                  "--nur-anzeigen"])
    ausgabe = capsys.readouterr()
    assert rc == 0, ausgabe.err
    assert "ORT-MARKE-3544" in ausgabe.out
