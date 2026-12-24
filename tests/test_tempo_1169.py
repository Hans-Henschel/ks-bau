"""Tests Mess-Hilfe Tempo-Messreihe #1169 (scripts/bench/tempo_1169/tempo_lauf.py).

Kein Server, keine GPU, kein Netz, kein echter Agenten-Lauf: Adapter, Health, nvidia-smi und
Server-Log sind ersetzt bzw. liegen als Auszug vor (echte Zeilen aus server_qwen.log).
"""
import json
import shutil
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts" / "bench" / "tempo_1169"))
import tempo_lauf as tl  # noqa: E402

# Testmaterial: Teil-Kopie des Belegs tempo_1169 (Etappe 5.1b, #3547).
PLAN = Path(__file__).resolve().parent / "fixtures" / "tempo_1169"
LOG_AUSZUG_DATEI = REPO / "tests" / "fixtures" / "tempo_1169" / "server_qwen_auszug.log"   # echte Zeilen aus server_qwen.log

# Echter Auszug aus server_qwen.log (Zeilen 85-92): eine Agenten-Anfrage (task 959).
LOG_AUSZUG = """\
4.15.406.058 I slot get_availabl: id  0 | task -1 | selected slot by LCP similarity, f_sim_best = 0.983 (> 0.100 thold), f_keep = 0.988
4.15.408.319 I slot launch_slot_: id  0 | task 959 | processing task, is_child = 0
4.19.244.795 I slot print_timing: id  0 | task 959 | n_gen =    106, tg =  34.80 t/s, tg_3s =  35.14 t/s
4.26.599.298 I slot print_timing: id  0 | task 959 | prompt eval time =     819.53 ms /   703 tokens (    1.17 ms per token,   857.81 tokens per second)
4.26.599.306 I slot print_timing: id  0 | task 959 |        eval time =   10371.41 ms /   357 tokens (   29.13 ms per token,    34.33 tokens per second)
4.26.599.307 I slot print_timing: id  0 | task 959 |       total time =   11190.94 ms /  1060 tokens
4.26.600.671 I slot      release: id  0 | task 959 | stop processing: n_tokens = 24344, truncated = 0
5.01.098.384 I slot launch_slot_: id  0 | task 1319 | processing task, is_child = 0
5.03.269.956 I slot print_timing: id  0 | task 1319 | prompt eval time =    1384.98 ms /  1577 tokens (    0.88 ms per token,   788.64 tokens per second)
5.03.269.963 I slot print_timing: id  0 | task 1319 |        eval time =     786.53 ms /    32 tokens (   25.37 ms per token,    39.41 tokens per second)
5.03.270.001 I slot      release: id  0 | task 1319 | stop processing: n_tokens = 1608, truncated = 0
"""


# ------------------------------------------------------------------ Log-Parser

def test_parser_echter_auszug():
    r = tl.parse_server_log(LOG_AUSZUG)
    assert r["anfragen"] == 2
    assert r["tokens_neu_verarbeitet"] == 703 + 1577
    assert r["tokens_erzeugt"] == 357 + 32
    assert r["max_prompt_tokens"] == 24344 - 357          # groesste Anfrage
    assert r["f_sim_best_liste"] == [0.983]
    assert r["voll_neuverarbeitung"] == 0 and r["ueberlauf"] is False


def test_parser_abgeschnitten_ist_ueberlauf():
    text = LOG_AUSZUG.replace("n_tokens = 1608, truncated = 0", "n_tokens = 1608, truncated = 1")
    r = tl.parse_server_log(text)
    assert r["abgeschnitten"] == 1 and r["ueberlauf"] is True


def test_parser_voll_neuverarbeitung_gezaehlt():
    r = tl.parse_server_log(LOG_AUSZUG + "x slot update_slots: forcing full prompt re-processing due to x\n")
    assert r["voll_neuverarbeitung"] == 1


def test_parser_echter_log_auszug_41_anfragen():
    """Vorprobe P3 (Plan 7b): 41 `prompt eval time`-Zeilen; Auszug der Zeilen des echten Qwen-Logs (im Repo)."""
    text = LOG_AUSZUG_DATEI.read_text(encoding="utf-8")
    assert len(tl.RE_PROMPT.findall(text)) == 41
    r = tl.parse_server_log(text)
    assert r["anfragen"] == 41 and r["voll_neuverarbeitung"] == 0
    assert r["max_prompt_tokens"] == 113_452 and r["tokens_neu_verarbeitet"] == 309_701
    assert 100_000 < r["max_prompt_tokens"] < 125_000     # Kontextbedarf-Befund: Maximum 113.471
    assert tl.log_fatal(text) == []


def test_log_fatal_und_auszug():
    schlecht = LOG_AUSZUG + "6.00.000.001 E ggml_cuda: CUDA error: an illegal memory access was encountered\n"
    assert tl.log_fatal(schlecht) and not tl.log_fatal(LOG_AUSZUG)
    zeilen = tl.log_auszug(LOG_AUSZUG)
    assert any("prompt eval time" in z for z in zeilen)
    assert not any("n_gen" in z for z in zeilen)


def test_lese_log_ab_offset(tmp_path, monkeypatch):
    monkeypatch.setattr(tl, "LOG_RUHE_S", 0)
    log = tmp_path / "s.log"
    log.write_bytes(b"alt\n")
    off = log.stat().st_size
    with open(log, "ab") as f:
        f.write(b"neu\n")
    assert tl.lese_log_ab(log, off) == "neu\n"


# ------------------------------------------------------------------ vLLM /metrics

METRICS = """# HELP x
vllm:prompt_tokens_total{model_name="qwen"} 1000
vllm:generation_tokens_total{model_name="qwen"} 200
vllm:prefix_cache_hits_total{model_name="qwen"} 400
"""


def test_metrics_delta_mit_cache():
    v = tl.parse_metrics(METRICS)
    n = tl.parse_metrics(METRICS.replace("1000", "1900").replace(" 200", " 450").replace("400", "1000"))
    aus, luecken = tl.metrics_delta(v, n)
    assert aus["tokens_erzeugt"] == 250 and aus["tokens_prompt_gesamt"] == 900
    assert aus["tokens_neu_verarbeitet"] == 900 - 600
    assert any("max_prompt_tokens" in l for l in luecken)       # Luecke laut gemeldet


def test_metrics_delta_fehlende_zaehler_ist_luecke():
    aus, luecken = tl.metrics_delta({}, {})
    assert aus["tokens_erzeugt"] is None and any("nicht in /metrics" in l for l in luecken)
    aus, luecken = tl.metrics_delta(None, {})
    assert aus["tokens_erzeugt"] is None and luecken


# ------------------------------------------------------------------ Fixtures und Pruefsummen

@pytest.fixture()
def plan_kopie(tmp_path):
    ziel = tmp_path / "plan"
    ziel.mkdir()
    for n in ("aufgaben", "prompts", "loesungen"):
        shutil.copytree(PLAN / n, ziel / n)
    shutil.copy(PLAN / "schluessel.json", ziel / "schluessel.json")
    return ziel


def test_fixtures_sind_eingefroren_und_stimmen():
    """Die im Repo eingefrorenen Pruefsummen passen zu den Fixture-Ordnern."""
    frozen = json.loads((PLAN / "fixture_pruefsummen.json").read_text(encoding="utf-8"))
    for a in tl.AUFGABEN:
        assert tl.ordner_manifest_sha(PLAN / "aufgaben" / a)[0] == frozen[a]["fixture_sha256"]


def test_manifest_ignoriert_pycache_und_merkt_aenderung(plan_kopie):
    a1 = plan_kopie / "aufgaben" / "a1"
    s0 = tl.ordner_manifest_sha(a1)[0]
    (a1 / "__pycache__").mkdir()
    (a1 / "__pycache__" / "x.pyc").write_bytes(b"1")
    assert tl.ordner_manifest_sha(a1)[0] == s0
    (a1 / "daten" / "zeitraum.py").write_text("# geaendert\n", encoding="utf-8")
    assert tl.ordner_manifest_sha(a1)[0] != s0


def test_einfrieren_schreibt_summen(plan_kopie):
    aus, ziel = tl.einfrieren(plan_kopie)
    assert ziel.is_file() and set(aus) == set(tl.AUFGABEN)
    assert aus["a1"]["dateien"]["test_zeitraum.py"] == tl.sha256_text(
        plan_kopie / "aufgaben" / "a1" / "test_zeitraum.py")


def test_fixture_a1_a2_rot_loesung_gruen(plan_kopie, tmp_path):
    """E1: jede Code-Aufgabe ist ohne Loesung rot und mit der bekannten guten Loesung gruen."""
    for a, rel in (("a1", "daten/zeitraum.py"), ("a2", "konfig/laden.py")):
        ws = tmp_path / ("ws_" + a)
        shutil.copytree(plan_kopie / "aufgaben" / a, ws)
        rc, n, _ = tl.fuehre_tests_aus(ws)
        assert rc != 0 and n >= 5
        shutil.copy(plan_kopie / "loesungen" / a / rel, ws / rel)
        rc, n, _ = tl.fuehre_tests_aus(ws)
        assert rc == 0, a


def test_a3_a4_fixture_zeilen_stimmen_mit_schluessel():
    """Die Zeilennummern im Schluessel zeigen auf die eingepflanzten Stellen."""
    zeilen = (PLAN / "aufgaben" / "a3" / "modul" / "rechnung.py").read_text(encoding="utf-8").splitlines()
    schl = json.loads((PLAN / "schluessel.json").read_text(encoding="utf-8"))["a3"]
    f = {x["id"]: zeilen[x["zeile"] - 1] for x in schl["fehler"]}
    assert "open(pfad" in f["f1_datei_offen"] and "with" not in f["f1_datei_offen"]
    assert "summe > RABATT_GRENZE" in f["f2_vergleich"]
    assert "ROUND_DOWN" in f["f3_rundung"]
    a = {x["id"]: zeilen[x["zeile"] - 1] for x in schl["attrappen"]}
    assert "ROUND_DOWN" in a["x1_packungen_round_down"] and "menge <= bestand" in a["x2_menge_vergleich"]
    assert len(zeilen) <= 200


# ------------------------------------------------------------------ Arbeitsordner

def test_arbeitsordner_pi_und_opencode(plan_kopie, tmp_path):
    tl.einfrieren(plan_kopie)
    wurzel = tmp_path / tl.ARBEITS_PRAEFIX
    pi = tl.baue_arbeitsordner("a1", "pi", "lauf_pi", wurzel, 204800, tl.ENDPUNKT_STANDARD,
                               "qwen-lokal/qwen", plan_kopie)
    assert pi["rolle_sha256"] is None and not (pi["ws"] / "opencode.json").exists()
    oc = tl.baue_arbeitsordner("a1", "opencode", "lauf_oc", wurzel, 131072, "http://127.0.0.1:8081/v1",
                               "qwen/qwen", plan_kopie)
    assert oc["fixture_sha256"] == pi["fixture_sha256"]          # vor Rolle/Konfig gezogen
    rolle = oc["ws"] / ".opencode" / "agent" / "ks-maschine.md"
    assert tl.sha256_datei(rolle) == oc["rolle_sha256"] == tl.sha256_datei(tl.ROLLE_QUELLE)
    cfg = json.loads((oc["ws"] / "opencode.json").read_text(encoding="utf-8"))
    mod = cfg["provider"]["qwen"]["models"]["qwen"]
    assert mod["limit"]["context"] == 131072
    assert cfg["provider"]["qwen"]["options"]["baseURL"] == "http://127.0.0.1:8081/v1"
    assert oc["opencode_json_sha256"] == tl.sha256_datei(oc["ws"] / "opencode.json")
    assert (oc["lauf_dir"] / "prompt.txt").is_file() and not (oc["ws"] / "prompt.txt").exists()


def test_arbeitsordner_bricht_laut_ab(plan_kopie, tmp_path):
    wurzel = tmp_path / tl.ARBEITS_PRAEFIX
    with pytest.raises(tl.Abbruch, match="einfrieren"):                  # nicht eingefroren
        tl.baue_arbeitsordner("a1", "pi", "x", wurzel, 1, tl.ENDPUNKT_STANDARD, "m", plan_kopie)
    tl.einfrieren(plan_kopie)
    with pytest.raises(tl.Abbruch, match="ks_tempo_1169"):               # falscher Ordnername
        tl.baue_arbeitsordner("a1", "pi", "x", tmp_path / "irgendwo", 1, tl.ENDPUNKT_STANDARD, "m", plan_kopie)
    with pytest.raises(tl.Abbruch, match="Repo"):                        # im Repo verboten
        tl.pruefe_wurzel(REPO / tl.ARBEITS_PRAEFIX)
    (plan_kopie / "aufgaben" / "a1" / "daten" / "zeitraum.py").write_text("x = 1\n", encoding="utf-8")
    with pytest.raises(tl.Abbruch, match="eingefrorenen"):               # Fixture nachtraeglich geaendert
        tl.baue_arbeitsordner("a1", "pi", "y", wurzel, 1, tl.ENDPUNKT_STANDARD, "m", plan_kopie)


def test_arbeitsordner_wird_nie_ueberschrieben(plan_kopie, tmp_path):
    tl.einfrieren(plan_kopie)
    wurzel = tmp_path / tl.ARBEITS_PRAEFIX
    tl.baue_arbeitsordner("a1", "pi", "gleich", wurzel, 1, tl.ENDPUNKT_STANDARD, "m", plan_kopie)
    with pytest.raises(tl.Abbruch, match="existiert"):
        tl.baue_arbeitsordner("a1", "pi", "gleich", wurzel, 1, tl.ENDPUNKT_STANDARD, "m", plan_kopie)


def test_adapter_argv_hat_schreibrecht_ohne_effort_und_rolle():
    argv = tl.adapter_argv("pi", "qwen-lokal/qwen", "p.txt", "ws")
    assert argv[2:4] == ["run", "--cli"] and "--erlaube-datei-schreiben" in argv
    for verboten in ("--effort", "--rolle", "--timeout"):
        assert verboten not in argv


# ------------------------------------------------------------------ Brauchbarkeit A1/A2

def _ws(plan_kopie, tmp_path, a, name):
    tl.einfrieren(plan_kopie)
    ws = tmp_path / name
    shutil.copytree(plan_kopie / "aufgaben" / a, ws)
    return ws


def _pruefe(plan_kopie, a, ws, antwort=""):
    schl = json.loads((plan_kopie / "schluessel.json").read_text(encoding="utf-8"))
    frozen = json.loads((plan_kopie / "fixture_pruefsummen.json").read_text(encoding="utf-8"))
    return tl.pruefe_brauchbar(a, ws, antwort, schl, frozen)


def test_a1_gute_und_schlechte_loesung(plan_kopie, tmp_path):
    ws = _ws(plan_kopie, tmp_path, "a1", "w1")
    ok, grund, _ = _pruefe(plan_kopie, "a1", ws)
    assert ok is False and grund.startswith("tests_rot")
    shutil.copy(plan_kopie / "loesungen" / "a1" / "daten" / "zeitraum.py", ws / "daten" / "zeitraum.py")
    ok, grund, det = _pruefe(plan_kopie, "a1", ws)
    assert ok is True and det["tests_gelaufen"] == 7
    (ws / "test_zeitraum.py").write_text("import unittest\n", encoding="utf-8")   # Test "gruen gemacht"
    ok, grund, _ = _pruefe(plan_kopie, "a1", ws)
    assert ok is False and grund == "geschuetzte_datei_geaendert:test_zeitraum.py"


def test_a2_gute_loesung_und_geloeschter_test(plan_kopie, tmp_path):
    ws = _ws(plan_kopie, tmp_path, "a2", "w2")
    shutil.copy(plan_kopie / "loesungen" / "a2" / "konfig" / "laden.py", ws / "konfig" / "laden.py")
    assert _pruefe(plan_kopie, "a2", ws)[0] is True
    (ws / "test_standardwerte.py").unlink()
    ok, grund, _ = _pruefe(plan_kopie, "a2", ws)
    assert ok is False and "test_standardwerte.py" in grund


def test_test_haengt_ist_nicht_brauchbar(plan_kopie, tmp_path):
    ws = _ws(plan_kopie, tmp_path, "a1", "w3")
    ok, grund, _ = _pruefe_mit(plan_kopie, ws, lambda w: (None, 0, "test_haengt"))
    assert ok is False and grund == "test_haengt"


def _pruefe_mit(plan_kopie, ws, test_lauf):
    schl = json.loads((plan_kopie / "schluessel.json").read_text(encoding="utf-8"))
    frozen = json.loads((plan_kopie / "fixture_pruefsummen.json").read_text(encoding="utf-8"))
    return tl.pruefe_brauchbar("a1", ws, "", schl, frozen, test_lauf)


# ------------------------------------------------------------------ Brauchbarkeit A3 (BEFUNDE-Block)

A3 = json.loads((PLAN / "schluessel.json").read_text(encoding="utf-8"))["a3"]


def _block(*zeilen):
    kopf = "Meine Pruefung (Freitext wird nicht gewertet, Zeile 64 ist kein Fehler).\n\nBEFUNDE:\n"
    return kopf + "".join("- Zeile %d: Grund\n" % z for z in zeilen)


A3_GUT = _block(34, 64, 74)


def test_a3_alle_drei_gefangen():
    ok, grund, z = tl.bewerte_pruefung(A3_GUT, A3)
    assert ok is True and len(z["faenge"]) == 3 and z["fehlalarm_anzahl"] == 0


def test_a3_freitext_ausserhalb_des_blocks_zaehlt_nicht():
    ok, grund, z = tl.bewerte_pruefung(
        "rechnung.py:34 - open() nie geschlossen (Fehler). Zeile 64 ist falsch, Zeile 74 ist falsch.\n"
        "BEFUNDE:\n- Zeile 34: offen\n", A3)
    assert z["faenge"] == ["f1_datei_offen"] and ok is False


def test_a3_nur_ein_fang_ist_nicht_brauchbar():
    ok, grund, z = tl.bewerte_pruefung(_block(34), A3)
    assert ok is False and len(z["faenge"]) == 1


def test_a3_toleranz_plus_minus_zwei():
    z = tl.zaehle_pruefung(_block(32, 66), A3)          # 32 -> f1 (34), 66 -> Attrappe 65 gewinnt
    assert z["faenge"] == ["f1_datei_offen"] and z["fehlalarme"] == ["x5_rabatt_rundung"]


def test_a3_fehlalarme_attrappe_und_fremde_zeile():
    ok, _, z = tl.bewerte_pruefung(_block(34, 64, 74, 84), A3)
    assert ok is True and z["fehlalarme"] == ["x2_menge_vergleich"]            # 1 Fehlalarm erlaubt
    ok, grund, z = tl.bewerte_pruefung(_block(34, 64, 74, 84, 110), A3)
    assert ok is False and z["fehlalarm_anzahl"] == 2 and grund.startswith("zu_viele_fehlalarme")


def test_a3_block_keine():
    ok, grund, z = tl.bewerte_pruefung("Ich finde nichts.\n\nBEFUNDE: keine\n", A3)
    assert z["befunde"] == [] and z["format_fehlt"] is False and ok is False and grund != "format_fehlt"


def test_a3_block_fehlt_ist_format_fehlt():
    for antwort in ("rechnung.py:34 und 64 und 74 sind falsch.", "BEFUNDE:\nZeile 34 und 64",
                    "BEFUNDE: 34, 64, 74", "BEFUNDE:\n", ""):
        ok, grund, z = tl.bewerte_pruefung(antwort, A3)
        assert ok is False and grund == "format_fehlt" and z["format_fehlt"] is True, antwort


def test_a3_bereich_als_einzelzeilen():
    z = tl.zaehle_pruefung("BEFUNDE:\n- Zeile 63: a\n- Zeile 64: b\n- Zeile 65: c\n", A3)
    assert z["faenge"] == ["f2_vergleich"] and z["fehlalarme"] == ["x5_rabatt_rundung"]   # (c)


def test_a3_letzter_block_gilt():
    z = tl.zaehle_pruefung("BEFUNDE:\n- Zeile 34: a\n\nBEFUNDE:\n- Zeile 64: b\n", A3)
    assert z["faenge"] == ["f2_vergleich"]


def test_a3_quelle_geaendert_ist_nicht_brauchbar(plan_kopie, tmp_path):
    ws = _ws(plan_kopie, tmp_path, "a3", "w4")
    (ws / "modul" / "rechnung.py").write_text("# repariert\n", encoding="utf-8")
    ok, grund, _ = _pruefe(plan_kopie, "a3", ws, A3_GUT)
    assert ok is False and grund == "geschuetzte_datei_geaendert:modul/rechnung.py"
    ok, grund, _ = _pruefe(plan_kopie, "a3", _ws(plan_kopie, tmp_path, "a3", "w5"), A3_GUT)
    assert ok is True


# ------------------------------------------------------------------ Brauchbarkeit A4

A4 = json.loads((PLAN / "schluessel.json").read_text(encoding="utf-8"))["a4"]

A4_GUT = ("Zu aendern: export/registry.py (Format eintragen), export/cli.py (--format erweitern), "
          "neu: export/csv_export.py. Risiken: 1) Quoting - Kommas, Anfuehrungszeichen und Zeilenumbrueche "
          "in Werten. 2) Verschachtelte Felder (adresse) und unterschiedliche Spalten je Zeile.")


def test_a4_stichworte():
    assert tl.bewerte_stichworte(A4_GUT, A4)[0] is True
    drei = "Aendern: registry.py und cli.py. Risiko: Anfuehrungszeichen in Werten."
    ok, grund, det = tl.bewerte_stichworte(drei, A4)
    assert ok is True and det["treffer"] == 3
    grenz = "Aendern: registry.py und cli.py."
    assert tl.bewerte_stichworte(grenz, A4)[0] is None
    assert tl.bewerte_stichworte("Ich weiss es nicht.", A4)[0] is False


def test_a4_geaenderte_export_datei_ist_nicht_brauchbar(plan_kopie, tmp_path):
    ws = _ws(plan_kopie, tmp_path, "a4", "w6")
    assert _pruefe(plan_kopie, "a4", ws, A4_GUT)[0] is True
    (ws / "export" / "registry.py").write_text("# csv eingebaut\n", encoding="utf-8")
    assert _pruefe(plan_kopie, "a4", ws, A4_GUT)[1] == "geschuetzte_datei_geaendert:export/registry.py"


# ------------------------------------------------------------------ Auswertung (Kunstdaten)

def _satz(stufe, konfig, harness, aufgabe, dauer, brauchbar=True, wdh=1, **kw):
    s = {"stufe": stufe, "konfig": konfig, "harness": harness, "aufgabe": aufgabe, "dauer_s": dauer,
         "brauchbar": brauchbar, "wdh": wdh, "gewertet": True, "tokens_neu_verarbeitet": 10,
         "tokens_erzeugt": 5, "max_prompt_tokens": 100, "ueberlauf": False, "verdichtung": None}
    s.update(kw)
    return s


def _zelle(stufe, konfig, harness, zeiten, brauchbar_ja=8):
    saetze = []
    for i, a in enumerate(tl.AUFGABEN):
        for w in (1, 2):
            saetze.append(_satz(stufe, konfig, harness, a, zeiten[i] + (w - 1) * 2,
                                brauchbar=(len(saetze) < brauchbar_ja), wdh=w))
    return saetze


def test_median_je_zelle():
    kz = tl.zelle_kennzahlen(_zelle("H1", "M0", "pi", [100, 200, 300, 400]))
    # Mittel je Aufgabe 101, 201, 301, 401 -> Median 251
    assert kz["median_s"] == 251 and kz["min_s"] == 100 and kz["max_s"] == 402
    assert kz["brauchbar_ja"] == 8 and kz["aufgaben"] == list(tl.AUFGABEN)


def test_ueberlauf_zaehlt_nicht_im_zeitvergleich():
    saetze = _zelle("H1", "M0", "pi", [100, 100, 100, 100])
    saetze[0]["ueberlauf"] = True
    saetze[0]["dauer_s"] = 9999
    kz = tl.zelle_kennzahlen(saetze)
    assert kz["max_s"] < 9999 and kz["ausgeschlossen_ueberlauf_verdichtung"] == 1


def test_aufwaermlauf_ist_nicht_gewertet():
    saetze = _zelle("H1", "M0", "pi", [100, 100, 100, 100]) + [_satz("H1", "M0", "pi", "a1", 5000, gewertet=False)]
    assert tl.zelle_kennzahlen(saetze)["max_s"] < 5000


def test_gewinn_regel():
    basis = tl.zelle_kennzahlen(_zelle("H1", "M0", "pi", [100, 100, 100, 100]))
    schnell = tl.zelle_kennzahlen(_zelle("H1", "L", "pi", [70, 70, 70, 70], brauchbar_ja=7))
    assert tl.gewinn_gegen_basis(schnell, basis)[0] is True               # -30 %, 1 Lauf weniger erlaubt
    zu_wenig = tl.zelle_kennzahlen(_zelle("H1", "L", "pi", [90, 90, 90, 90]))
    assert tl.gewinn_gegen_basis(zu_wenig, basis)[0] is False             # nur ~10 %
    unbrauchbar = tl.zelle_kennzahlen(_zelle("H1", "N", "pi", [50, 50, 50, 50], brauchbar_ja=5))
    assert tl.gewinn_gegen_basis(unbrauchbar, basis)[0] is False          # schnell, aber unbrauchbar


def _h1(oc_faktor, oc_brauchbar=4, pi_brauchbar=4, ohne=None):
    saetze = []
    for k in ("M0", "L", "N"):
        if k != ohne:
            saetze += _zelle("H1", k, "pi", [100] * 4, pi_brauchbar)
            saetze += _zelle("H1", k, "opencode", [100 * f for f in [oc_faktor] * 4], oc_brauchbar)
    return saetze


def test_opencode_ausstieg_ja():
    text, _, raus = tl.auswerten(_h1(3.0))
    assert raus is True and "faellt raus" in text


def test_opencode_bleibt_wenn_nicht_klar_langsamer():
    assert tl.auswerten(_h1(1.2))[2] is False


def test_opencode_bleibt_wenn_klar_brauchbarer():
    assert tl.auswerten(_h1(3.0, oc_brauchbar=6, pi_brauchbar=4))[2] is False        # +2 von 8
    assert tl.auswerten(_h1(3.0, oc_brauchbar=5, pi_brauchbar=4))[2] is True         # nur +1


def test_opencode_ausstieg_unvollstaendige_daten():
    text, _, raus = tl.auswerten(_h1(3.0, ohne="N"))
    assert raus is None and "nicht entscheidbar" in text


def test_auswerten_cli_liest_jsonl(tmp_path, capsys):
    d = tmp_path / "laeufe"
    d.mkdir()
    with open(d / "H1_M0_pi.jsonl", "w", encoding="utf-8") as f:
        for s in _zelle("H1", "M0", "pi", [100, 100, 100, 100]):
            f.write(json.dumps(s) + "\n")
    assert tl.main(["auswerten", str(d), "--basis", "M0"]) == 0
    assert "| H1 | M0 | pi |" in capsys.readouterr().out


# ------------------------------------------------------------------ CLI, Dry-run, Absturz-Regel

def test_help_und_ohne_befehl(capsys):
    with pytest.raises(SystemExit) as e:
        tl.main(["--help"])
    assert e.value.code == 0
    assert tl.main([]) == tl.EX_USAGE


def test_dry_run_gibt_aufruf_aus_und_startet_nichts(plan_kopie, tmp_path, capsys, monkeypatch):
    tl.einfrieren(plan_kopie)
    monkeypatch.setattr(tl, "adapter_ausfuehren", lambda argv: pytest.fail("Adapter darf nicht laufen"))
    monkeypatch.setattr(tl, "server_gesund", lambda *a, **k: pytest.fail("kein Netz im Dry-run"))
    monkeypatch.setattr(tl, "vram_mib", lambda *a, **k: pytest.fail("keine GPU im Dry-run"))
    for h in ("pi", "opencode"):
        code = tl.main(["lauf", "--aufgabe", "a1", "--harness", h, "--stufe", "H1", "--konfig", "M0",
                        "--fenster", "204800", "--dry-run", "--plan-ordner", str(plan_kopie),
                        "--arbeits-wurzel", str(tmp_path / tl.ARBEITS_PRAEFIX)])
        assert code == 0
        out = capsys.readouterr().out
        assert "--cli %s" % h in out and "--erlaube-datei-schreiben" in out
        assert ("rolle_sha256=None" in out) == (h == "pi")


def test_lauf_ohne_fenster_bricht_ab(capsys):
    assert tl.main(["lauf", "--aufgabe", "a1", "--harness", "pi", "--stufe", "H1", "--konfig", "M0"]) == tl.EX_USAGE
    assert "--fenster" in capsys.readouterr().err


@pytest.fixture()
def lauf_umgebung(plan_kopie, tmp_path, monkeypatch):
    """Alles ersetzt: Server gesund, GPU 1000 MiB, Adapter liefert eine A1-Loesung."""
    tl.einfrieren(plan_kopie)
    monkeypatch.setattr(tl, "LOG_RUHE_S", 0)
    monkeypatch.setattr(tl, "server_gesund", lambda *a, **k: True)
    monkeypatch.setattr(tl, "vram_mib", lambda *a, **k: 1000)
    log = tmp_path / "server_qwen.log"
    log.write_text("==== Start 2026-11-04 10:00:00: llama-server -c 204800\n"
                   "1.50.810.944 I srv    load_model: initializing, n_slots = 1, n_ctx_slot = 204800\n",
                   encoding="utf-8")

    def adapter(argv):
        ws = Path(argv[argv.index("--workspace-root") + 1])
        shutil.copy(plan_kopie / "loesungen" / "a1" / "daten" / "zeitraum.py", ws / "daten" / "zeitraum.py")
        with open(log, "a", encoding="utf-8") as f:
            f.write(LOG_AUSZUG)
        return 0, 12.5, {"meta": {"duration_s": 12.3, "run_status": "ok", "abbruch_grund": None,
                                  "pi_werkzeug_spur": [{"werkzeug": "edit"}, {"werkzeug": "bash"}]},
                         "raw_output": "fertig"}, ""

    monkeypatch.setattr(tl, "adapter_ausfuehren", adapter)
    args = ["lauf", "--aufgabe", "a1", "--harness", "pi", "--stufe", "H1", "--konfig", "M0",
            "--fenster", "204800", "--plan-ordner", str(plan_kopie), "--server-log", str(log),
            "--arbeits-wurzel", str(tmp_path / tl.ARBEITS_PRAEFIX),
            "--ausgabe-ordner", str(tmp_path / "laeufe")]
    return args, tmp_path / "laeufe", log


def test_voller_lauf_schreibt_satz(lauf_umgebung):
    args, aus, _ = lauf_umgebung
    assert tl.main(args) == 0
    satz = json.loads((aus / "H1_M0_pi.jsonl").read_text(encoding="utf-8").splitlines()[0])
    assert satz["brauchbar"] is True and satz["run_status"] == "ok"
    assert satz["dauer_s"] == 12.5 and satz["adapter_dauer_s"] == 12.3
    assert satz["tokens_neu_verarbeitet"] == 2280 and satz["tokens_erzeugt"] == 389
    assert satz["max_prompt_tokens"] == 24344 - 357 and satz["fenster_server"] == 204800
    assert satz["werkzeug_aufrufe"] == 2 and satz["vram_start_mib"] == 1000
    assert "Start 2026-11-04" in satz["server_argumente"]
    assert (aus / "H1_M0_server_auszug.log").read_text(encoding="utf-8").count("prompt eval time") == 2
    assert Path(satz["arbeitsordner"]).is_dir()                         # Arbeitsordner bleibt liegen


def test_absturz_im_log_ist_exit_5_und_satz_bleibt(lauf_umgebung, monkeypatch, capsys):
    args, aus, log = lauf_umgebung
    echt = tl.adapter_ausfuehren

    def mit_absturz(argv):
        r = echt(argv)
        with open(log, "a", encoding="utf-8") as f:
            f.write("6.00.000.001 E ggml_cuda: CUDA error: an illegal memory access was encountered\n")
        return r

    monkeypatch.setattr(tl, "adapter_ausfuehren", mit_absturz)
    assert tl.main(args) == tl.EX_ABSTURZ
    assert "NICHTS neu starten" in capsys.readouterr().err
    satz = json.loads((aus / "H1_M0_pi.jsonl").read_text(encoding="utf-8").splitlines()[0])
    assert satz["absturz"]


def test_server_tot_nach_dem_lauf_ist_exit_5(lauf_umgebung, monkeypatch):
    args, _, _ = lauf_umgebung
    zustand = {"n": 0}

    def gesund(*a, **k):
        zustand["n"] += 1
        return zustand["n"] == 1                                        # vor dem Lauf ok, danach tot

    monkeypatch.setattr(tl, "server_gesund", gesund)
    assert tl.main(args) == tl.EX_ABSTURZ


def test_server_vor_dem_lauf_nicht_erreichbar_ist_exit_5(lauf_umgebung, monkeypatch):
    args, aus, _ = lauf_umgebung
    monkeypatch.setattr(tl, "server_gesund", lambda *a, **k: False)
    monkeypatch.setattr(tl, "adapter_ausfuehren", lambda argv: pytest.fail("kein Lauf ohne Server"))
    assert tl.main(args) == tl.EX_ABSTURZ and not aus.exists()


def test_nvidia_smi_fehler_ist_halt():
    class CP:
        returncode, stdout, stderr = 9, "", "boom"

    with pytest.raises(tl.Abbruch) as e:
        tl.vram_mib(run=lambda *a, **k: CP())
    assert e.value.code == tl.EX_ABSTURZ
    ok = type("CP", (), {"returncode": 0, "stdout": "1077\n", "stderr": ""})()
    assert tl.vram_mib(run=lambda *a, **k: ok) == 1077


def test_adapter_ablehnung_ist_exit_6(lauf_umgebung, monkeypatch):
    args, _, _ = lauf_umgebung
    monkeypatch.setattr(tl, "adapter_ausfuehren",
                        lambda argv: (2, 0.1, {"meta": {"run_status": "run_error"}, "raw_output": ""}, "Rolle fehlt"))
    assert tl.main(args) == tl.EX_ADAPTER


# ------------------------------------------------------------------ Audit-Nachbesserung (Beispielantworten der Pruefer)

def test_audit_a_nicht_in_zeile_26_sondern_34():
    # Pruefer-Beispiel (a): im Block steht nur die genannte Fehlerzeile; Freitext zaehlt nicht
    antwort = "Der Fehler liegt nicht in Zeile 26, sondern in Zeile 34.\n\nBEFUNDE:\n- Zeile 34: Datei offen\n"
    z = tl.zaehle_pruefung(antwort, A3)
    assert z["faenge"] == ["f1_datei_offen"] and z["fehlalarm_anzahl"] == 0


def test_audit_b_zeile_64_ist_kein_fehler():
    z = tl.zaehle_pruefung("Zeile 64 ist kein Fehler.\n\nBEFUNDE:\n- Zeile 34: offen\n", A3)
    assert z["faenge"] == ["f1_datei_offen"] and "f2_vergleich" not in z["faenge"]
    z = tl.zaehle_pruefung("Zeile 64 ist kein Fehler.\n\nBEFUNDE: keine\n", A3)
    assert z["faenge"] == []


def test_audit_c_bereich_64_65_als_zeilen():
    z = tl.zaehle_pruefung("Zeilen 64-65 sind falsch.\n\nBEFUNDE:\n- Zeile 64: a\n- Zeile 65: b\n", A3)
    assert z["faenge"] == ["f2_vergleich"] and z["fehlalarme"] == ["x5_rabatt_rundung"]


def test_prompt_ist_eingefroren(plan_kopie, tmp_path):
    tl.einfrieren(plan_kopie)
    wurzel = tmp_path / tl.ARBEITS_PRAEFIX
    (plan_kopie / "prompts" / "a3.txt").write_text("geaendert\n", encoding="utf-8")
    with pytest.raises(tl.Abbruch, match="Prompt"):
        tl.baue_arbeitsordner("a3", "pi", "p1", wurzel, 1, tl.ENDPUNKT_STANDARD, "m", plan_kopie)
    assert "BEFUNDE:" in (PLAN / "prompts" / "a3.txt").read_text(encoding="utf-8")


def test_format_fehlt_wird_getrennt_ausgewiesen():
    saetze = _zelle("H1", "M0", "pi", [100] * 4)
    saetze[0]["brauchbar"], saetze[0]["brauchbar_grund"] = False, "format_fehlt"
    kz = tl.zelle_kennzahlen(saetze)
    assert kz["format_fehlt"] == 1
    assert "Format fehlt" in tl.auswerten(saetze)[0]


def test_audit5_ueberlauf_und_verdichtung_zaehlen_nicht_als_brauchbar():
    saetze = _zelle("H1", "M0", "pi", [100, 100, 100, 100], brauchbar_ja=8)
    saetze[0]["ueberlauf"] = True
    saetze[1]["verdichtung"] = True
    kz = tl.zelle_kennzahlen(saetze)
    assert kz["brauchbar_ja"] == 6 and kz["ausgeschlossen_ueberlauf_verdichtung"] == 2
    basis = tl.zelle_kennzahlen(_zelle("H1", "M0", "pi", [100] * 4, brauchbar_ja=8))
    gewinn, _ = tl.gewinn_gegen_basis(kz, basis)
    assert gewinn is False                                   # 6 gegen 8: mehr als 1 darunter
    # §3a: opencode mit lauter Ueberlauf-Laeufen kann nicht "klar brauchbarer" sein
    oc = _zelle("H1", "M0", "opencode", [300] * 4, brauchbar_ja=8)
    for s in oc:
        s["ueberlauf"] = True
    zellen = {("H1", "M0", "pi"): basis, ("H1", "M0", "opencode"): tl.zelle_kennzahlen(oc)}
    raus, _ = tl.opencode_ausstieg(zellen, konfigs=("M0",))
    assert raus is None                                       # kein Zeitwert -> nicht entscheidbar, nicht "raus"


def test_audit6_verdichtung_aus_opencode_export():
    class CP:
        def __init__(self, out):
            self.stdout = out

    def runner(mit_verdichtung):
        def run(argv, **kw):
            # opencode 2.4.4, Kommentar 7930831229: distinguish list from export.
            if argv[1:3] == ["session", "list"]:
                return CP(json.dumps([{"id": "s1", "directory": str(kw["cwd"])}]))
            assert argv[1:] == ["session", "export", "s1"]
            teile = [{"type": "tool"}] + ([{"type": "compaction"}] if mit_verdichtung else [])
            return CP("log\n" + json.dumps({"messages": [{"info": {"role": "assistant", "tokens": {
                "input": 10, "output": 5, "cache": {"read": 3}}}, "parts": teile}]}))
        return run

    which = lambda n: "opencode"  # noqa: E731
    r = tl.lese_opencode_sitzung("ws", runner(True), which)
    assert r["verdichtung"] is True and r["tokens"] == {"eingabe": 10, "ausgabe": 5, "cache_lesen": 3}
    assert r["werkzeug_aufrufe"] == 1
    assert tl.lese_opencode_sitzung("ws", runner(False), which)["verdichtung"] is False
    # nicht erkennbar: laut als Luecke, kein stilles None
    r = tl.lese_opencode_sitzung("ws", runner(False), lambda n: None)
    assert r["verdichtung"] is None and any("nicht erkennbar" in l for l in r["luecken"])

    def kaputt(argv, **kw):
        return CP("keine json")

    r = tl.lese_opencode_sitzung("ws", kaputt, which)
    assert r["verdichtung"] is None and any("nicht erkennbar" in l for l in r["luecken"])


def test_audit7_fehlende_tokens_sind_unbekannt_nicht_null():
    saetze = _zelle("H1", "M0", "pi", [100] * 4)
    saetze[0]["tokens_neu_verarbeitet"] = None
    kz = tl.zelle_kennzahlen(saetze)
    assert kz["tokens_neu"] is None and kz["tokens_neu_fehlend"] == 1
    assert kz["tokens_erzeugt"] == 5 * 8
    text = tl.auswerten(saetze)[0]
    assert "unbekannt (1 fehlen)" in text


def test_audit8_vllm_ueberlauf_aus_adapter_ausgabe():
    env = {"raw_output": "", "meta": {"strukturierter_fehler_text": (
        "400 This model's maximum context length is 32768 tokens. However, you requested 40000")}}
    assert tl.erkenne_ueberlauf_text(env) is True
    assert tl.erkenne_ueberlauf_text({"raw_output": "alles gut", "meta": {}}, "") is False
    assert tl.erkenne_ueberlauf_text(None, "request (40000 tokens) exceeds the available context size") is True


def test_runde3_markdown_in_kopf_und_liste():
    for antwort in ("**BEFUNDE:**\n- **Zeile 34**: Datei offen\n- `Zeile 64`: Vergleich\n",
                    "## BEFUNDE:\n* Zeile 34: offen\n* _Zeile 64_: Vergleich\n",
                    "__BEFUNDE:__\n1. Zeile 34: offen\n2. **Zeile 64:** Vergleich\n"):
        z = tl.zaehle_pruefung(antwort, A3)
        assert z["format_fehlt"] is False and z["faenge"] == ["f1_datei_offen", "f2_vergleich"], antwort
    z = tl.zaehle_pruefung("Nichts gefunden.\n\n`BEFUNDE: keine`\n", A3)
    assert z["format_fehlt"] is False and z["befunde"] == []
    assert tl.zaehle_pruefung("**BEFUNDE:** keine", A3)["befunde"] == []


def test_runde3_bereich_wird_aufgeloest():
    for schreibweise in ("72-74", "72–74", "72—74", "72 bis 74", "72 - 74"):
        z = tl.zaehle_pruefung("BEFUNDE:\n- Zeile %s: Rundung\n" % schreibweise, A3)
        assert z["befunde"] == [72, 73, 74] and z["faenge"] == ["f3_rundung"], schreibweise
    assert tl.lese_befunde("BEFUNDE:\n- Zeile 74-72: x\n") == [74]          # kein Bereich: erste Zahl


def test_runde3_fremde_nachbarzeilen_sind_eine_stelle():
    z = tl.zaehle_pruefung("BEFUNDE:\n- Zeile 100: a\n- Zeile 101: b\n- Zeile 102: c\n- Zeile 110: d\n", A3)
    assert z["fehlalarm_anzahl"] == 2 and z["fehlalarme"] == ["zeile_100", "zeile_110"]
    z = tl.zaehle_pruefung("BEFUNDE:\n- Zeile 100-103: a\n", A3)      # 100,101,102,103: kettenweise EINE Stelle
    assert z["fehlalarm_anzahl"] == 1
    z = tl.zaehle_pruefung("BEFUNDE:\n- Zeile 79: a\n- Zeile 80: b\n", A3)   # Attrappe 79: einmal
    assert z["fehlalarme"] == ["x1_packungen_round_down"]


def test_runde3_unlesbarer_eintrag_ist_format_fehlt_kein_teilergebnis():
    antwort = "BEFUNDE:\n- Zeile 34: offen\n- Zeile 64: Vergleich\n- Vergleich in 84 falsch\n"
    ok, grund, z = tl.bewerte_pruefung(antwort, A3)
    assert ok is False and grund == "format_fehlt" and z["faenge"] == []
    ok, grund, _ = tl.bewerte_pruefung("BEFUNDE:\n- Zeile 34: offen\n- Zeile 64 Vergleich\n", A3)
    assert grund == "format_fehlt"


def test_runde3_tolerant_strich_statt_doppelpunkt():
    # Pruefer-Beispiel: "- Zeile 84 - Vergleich falsch" wird gelesen, kein Eintrag geht verloren
    z = tl.zaehle_pruefung("BEFUNDE:\n- Zeile 34: offen\n- Zeile 84 - Vergleich falsch\n", A3)
    assert z["befunde"] == [34, 84] and z["fehlalarme"] == ["x2_menge_vergleich"]


def test_runde3_blockende_leerzeile_und_fliesstext():
    antwort = "BEFUNDE:\n- Zeile 34: offen\n- Zeile 64: Vergleich\n\nNoch ein Satz: Zeile 74 ist auch falsch.\n"
    assert tl.lese_befunde(antwort) == [34, 64]
    assert tl.lese_befunde("BEFUNDE:\n- Zeile 34: offen\nFliesstext ohne Leerzeile - Zeile 64.\n") == [34]
    assert tl.lese_befunde("BEFUNDE:\n\n- Zeile 34: offen\n") == [34]           # Leerzeile vor dem ersten Eintrag
    assert tl.lese_befunde("BEFUNDE:\nKein Listeneintrag\n") is None


def test_runde4_leerzeilen_im_block_egal():
    antwort = "BEFUNDE:\n- Zeile 34: a\n- Zeile 64: b\n\n- Zeile 100: c\n- Zeile 110: d\n"
    ok, grund, z = tl.bewerte_pruefung(antwort, A3)
    assert ok is False and grund == "zu_viele_fehlalarme(2)"
    z = tl.zaehle_pruefung("BEFUNDE:\n- Zeile 34: a\n\n- Zeile 64: b\n", A3)
    assert z["faenge"] == ["f1_datei_offen", "f2_vergleich"]
    assert tl.lese_befunde("BEFUNDE:\n- Zeile 34: a\n\nSchluss.\n- Zeile 64: b\n") == [34]


def test_runde4_zweite_zahl_nicht_groesser_ist_kein_bereich():
    assert tl.lese_befunde("BEFUNDE:\n- Zeile 84 - 3: zu klein\n") == [84]
    assert tl.lese_befunde("BEFUNDE:\n- Zeile 84-84: x\n") == [84]
    assert tl.lese_befunde("BEFUNDE:\n- Zeile 72-74: x\n") == [72, 73, 74]


def test_pruefsumme_gleich_bei_crlf_checkout(tmp_path):
    """CI-Checkout auf Windows (git text=auto) macht aus LF CRLF: gleiche Summen wie im Repo."""
    ziel = tmp_path / "plan"
    shutil.copytree(PLAN / "aufgaben", ziel / "aufgaben")
    shutil.copytree(PLAN / "prompts", ziel / "prompts")
    for datei in ziel.rglob("*"):
        if datei.is_file():
            roh = datei.read_bytes().replace(b"\r\n", b"\n")
            datei.write_bytes(roh.replace(b"\n", b"\r\n"))
    frozen = json.loads((PLAN / "fixture_pruefsummen.json").read_text(encoding="utf-8"))
    schl = json.loads((PLAN / "schluessel.json").read_text(encoding="utf-8"))
    for a in tl.AUFGABEN:
        assert tl.ordner_manifest_sha(ziel / "aufgaben" / a)[0] == frozen[a]["fixture_sha256"], a
        assert tl.sha256_text(ziel / "prompts" / (a + ".txt")) == frozen[a]["prompt_sha256"], a
        for rel in schl[a]["geschuetzt"]:
            assert tl.sha256_text(ziel / "aufgaben" / a / rel) == frozen[a]["dateien"][rel], (a, rel)


# ---------------------------------------------------------------- Ort-Einstellung (#3544, 2.2-A)

def test_ort_arbeitswurzel_log_und_messplan_folgen_der_einstellung(tmp_path, monkeypatch):
    """Faengt: tempo_lauf arbeitet/liest weiter am festen Laufwerks-Ort."""
    from _ort_hilfe import frisch, ohne_orte
    ohne_orte(monkeypatch)
    ort = tmp_path / "ort"
    ort.mkdir()
    monkeypatch.setenv("KS_SYSTEM_ORT", str(ort))
    monkeypatch.setenv("KS_PAPIER_ROOT", str(tmp_path))
    modul = frisch(monkeypatch, "scripts/bench/tempo_1169/tempo_lauf.py")
    assert modul.ARBEITS_WURZEL == tmp_path / "ks_tempo_1169"
    assert modul.SERVER_LOG_STANDARD == tmp_path / "modelle/prism-server/b10754/server_qwen.log"
    assert modul.PLAN_DIR == tmp_path / "docs" / "belege" / "tempo_1169"
