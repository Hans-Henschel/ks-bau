"""SYS-GRAPH-STUFE2 E2 — Tests fuer den Rueckkanal Pruefung -> Bau.

Deckt die Abnahme aus BAUPLAN_SYS-GRAPH-STUFE2.md Schicht 3 Ebene B ab:
- Nachbesserungs-Runde baut mit der abgeleiteten Datei, Befund WOERTLICH drin,
- gegen den ECHTEN Erstlauf-Bericht belegt: die Datei ist NICHT leer, obwohl
  dort beide findings `blockers: []` tragen (die Fundstellen stehen im raw_output),
- Original-Auftragsdatei vor und nach dem Lauf bit-identisch,
- Runde 3 enthaelt die Maengel aus Runde 1 UND 2 (anhaengen, nicht ersetzen),
- unlesbarer/leerer Bericht -> KEINE abgeleitete Datei, und die
  Weiterlauf-Entscheidung ist byte-gleich zu der ohne E2,
- abgeschaltet -> argv byte-gleich zum Stand vor E2.
"""
import hashlib
import json
import os
import sys
import types

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_SCRIPTS = os.path.join(_ROOT, "scripts")
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

import eskalation  # noqa: E402
import graph_prototype_w_graph2 as g  # noqa: E402


ERSTLAUF_STATE = os.path.join(
    _ROOT, "plan", "temp_reports", "W-GRAPH-ERSTLAUF-1", "state.json")


def _report(*findings):
    return {"findings": list(findings), "exit_code": 2}


def _finding(cli="opencode", model="m", verdict="NO-GO", blockers=None, roh=""):
    return {"cli": cli, "model": model, "verdict": verdict,
            "blockers": list(blockers or []), "raw_output": roh}


def _state(tmp_path, **over):
    auftrag = tmp_path / "auftrag.md"
    auftrag.write_text("Bau bitte X.\n", encoding="utf-8")
    st = {
        "welle_id": "TEST-E2", "set_id": "ticket-9001",
        "build_cli": "opencode", "build_model": "m",
        "build_task_file": str(auftrag), "build_out_dir": str(tmp_path / "out"),
        "letzte_quelle": "pruefung", "pruefen_report": None,
        "e2_rueckkanal_scharf": True, "e2_maengel": [], "e2_task_file": None,
    }
    st.update(over)
    return st


class _FakeRun:
    """Faengt die argv des build.py-Aufrufs ab, ohne einen Prozess zu starten."""

    def __init__(self):
        self.cmds = []

    def __call__(self, cmd, **kw):
        self.cmds.append(list(cmd))

        class R:
            returncode = 0
            stdout = ""
            stderr = ""
        return R()


def _run_build(monkeypatch, state):
    # Die Bau-Attrappe darf keine Git-/Papier-Suche im echten Ticket ausloesen.
    # REPO_ROOT statt workspace_root: Alt-Aufrufer behalten ihre volle argv.
    monkeypatch.setattr(g, "REPO_ROOT", g.Path(state["build_task_file"]).parent)
    fake = _FakeRun()
    monkeypatch.setattr(g.subprocess, "run", fake)
    monkeypatch.setattr(g, "_require_test_welle", lambda *a, **k: None)
    updates = g.build_node(state)
    return fake.cmds[-1], updates


# ---------------------------------------------------------------------------
# 1: Der Kernfall — Befund erreicht den Bauer, woertlich
# ---------------------------------------------------------------------------
def test_nachbesserung_baut_mit_abgeleiteter_datei(tmp_path, monkeypatch):
    st = _state(tmp_path, pruefen_report=_report(
        _finding(roh="Zeile 41: Zaehler laeuft rueckwaerts.")))
    cmd, updates = _run_build(monkeypatch, st)

    abgeleitet = updates["e2_task_file"]
    assert cmd[cmd.index("--task-file") + 1] == abgeleitet
    assert abgeleitet != st["build_task_file"]
    inhalt = open(abgeleitet, encoding="utf-8").read()
    # Original woertlich + Befund woertlich.
    assert "Bau bitte X." in inhalt
    assert "Zeile 41: Zaehler laeuft rueckwaerts." in inhalt


def test_original_bleibt_bit_identisch(tmp_path, monkeypatch):
    st = _state(tmp_path, pruefen_report=_report(_finding(roh="Mangel A")))
    original = st["build_task_file"]
    vorher = hashlib.sha256(open(original, "rb").read()).hexdigest()
    _run_build(monkeypatch, st)
    nachher = hashlib.sha256(open(original, "rb").read()).hexdigest()
    assert vorher == nachher, "Die Auftragsdatei von Protokoll wurde veraendert"


def test_abgeleiteter_pfad_zeigt_nie_auf_das_original():
    # Defensiv: waere der abgeleitete Pfad gleich dem Original, wird NICHTS
    # geschrieben (lieber kein Rueckkanal als ein ueberschriebener Auftrag).
    assert g.e2_abgeleiteter_pfad("", 1) is None
    p = g.e2_abgeleiteter_pfad("/x/auftrag.md", 2)
    assert p and p != "/x/auftrag.md" and "runde2" in p


# ---------------------------------------------------------------------------
# 2: Anhaengen, nicht ersetzen
# ---------------------------------------------------------------------------
def test_runde3_enthaelt_maengel_aus_runde1_und_2(tmp_path, monkeypatch):
    st = _state(tmp_path, pruefen_report=_report(_finding(roh="Mangel A")))
    _, u1 = _run_build(monkeypatch, st)
    st.update(u1)

    st["pruefen_report"] = _report(_finding(roh="Mangel B"))
    _, u2 = _run_build(monkeypatch, st)
    st.update(u2)

    st["pruefen_report"] = _report(_finding(roh="Mangel C"))
    cmd3, u3 = _run_build(monkeypatch, st)
    st.update(u3)

    inhalt = open(st["e2_task_file"], encoding="utf-8").read()
    assert "Mangel A" in inhalt and "Mangel B" in inhalt and "Mangel C" in inhalt
    assert "Runde 1" in inhalt and "Runde 2" in inhalt and "Runde 3" in inhalt
    assert cmd3[cmd3.index("--task-file") + 1] == st["e2_task_file"]


def test_rueckkehr_vom_test_haengt_nichts_an_behaelt_aber_alles(tmp_path, monkeypatch):
    st = _state(tmp_path, pruefen_report=_report(_finding(roh="Mangel A")))
    _, u1 = _run_build(monkeypatch, st)
    st.update(u1)

    # Runde aus dem TEST-Zweig: kein neuer Pruef-Stoff ...
    st["letzte_quelle"] = "test"
    cmd2, u2 = _run_build(monkeypatch, st)
    st.update(u2)
    assert len(st["e2_maengel"]) == 1, "Test-Rueckkehr darf nichts anhaengen"
    # ... aber der bereits gesammelte Mangel bleibt in Kraft.
    inhalt = open(cmd2[cmd2.index("--task-file") + 1], encoding="utf-8").read()
    assert "Mangel A" in inhalt


# ---------------------------------------------------------------------------
# 3: Quelle des Befunds — raw_output, nicht blockers (Kontra-Korrektur)
# ---------------------------------------------------------------------------
def test_blockers_leer_raw_output_gefuellt_ergibt_trotzdem_inhalt():
    # Genau der Erstlauf-Fall: blockers == [], die Substanz steht im raw_output.
    block = g.e2_maengel_block(
        _report(_finding(blockers=[], roh="14 Fundstellen ...")), 1)
    assert block and "14 Fundstellen ..." in block


def test_blockers_werden_vorangestellt_wenn_gefuellt():
    block = g.e2_maengel_block(
        _report(_finding(blockers=["B1"], roh="Rohtext")), 1)
    assert block.index("B1") < block.index("Rohtext")


def test_einwand_wird_uebergeben_auch_ohne_blocker_und_roh():
    f = _finding(blockers=[], roh="")
    f["einwaende"] = ["EINWAND: scripts/x.py:12 — falsch"]
    block = g.e2_maengel_block(_report(f), 1)
    assert block and "EINWAND: scripts/x.py:12 — falsch" in block


def test_einwaende_mit_falschem_typ_stuerzen_nicht_ab():
    f = _finding(blockers=[], roh="")
    f["einwaende"] = 7
    assert g.e2_maengel_block(_report(f), 1) is None


def test_gegen_den_echten_erstlauf_bericht_ist_die_datei_nicht_leer():
    """Der Beleg, der den Bau ueberhaupt traegt (Bauplan-Abnahme).

    Die frueheren Plan-Fassungen wollten nur `blockers` weiterreichen — am
    echten Lauf waere die abgeleitete Datei damit LEER gewesen."""
    if not os.path.exists(ERSTLAUF_STATE):
        return  # der Beleg-Lauf liegt nicht in jedem Worktree
    with open(ERSTLAUF_STATE, encoding="utf-8") as fh:
        report = json.load(fh).get("pruefen_report") or {}
    findings = report.get("findings") or []
    assert findings and all(not f.get("blockers") for f in findings), (
        "Fixture-Annahme hinfaellig: im Erstlauf trugen ALLE findings "
        "blockers == []")
    block = g.e2_maengel_block(report, 1)
    assert block, "abgeleitete Datei waere am echten Erstlauf leer geblieben"
    assert len(block) > 1000, "der 1.772-Zeichen-Befund fehlt im Block"


# ---------------------------------------------------------------------------
# 4: Fail-soft, eng gefasst
# ---------------------------------------------------------------------------
def test_unlesbarer_oder_leerer_bericht_schreibt_keine_datei(tmp_path, monkeypatch):
    for report in (None,
                   {"parse_fehler": "kaputt", "exit_code": 1},
                   {"findings": [], "exit_code": 2},
                   _report(_finding(blockers=[], roh="")),
                   _report("kein dict")):
        st = _state(tmp_path, pruefen_report=report)
        cmd, updates = _run_build(monkeypatch, st)
        assert "e2_task_file" not in updates, report
        assert cmd[cmd.index("--task-file") + 1] == st["build_task_file"], report
        assert not list(tmp_path.glob("*e2-runde*")), report


def test_unlesbares_original_laesst_den_lauf_unveraendert(tmp_path, monkeypatch):
    st = _state(tmp_path, pruefen_report=_report(_finding(roh="Mangel A")))
    st["build_task_file"] = str(tmp_path / "gibt_es_nicht.md")
    cmd, updates = _run_build(monkeypatch, st)
    assert "e2_task_file" not in updates
    assert cmd[cmd.index("--task-file") + 1] == st["build_task_file"]


def test_weiterlauf_entscheidung_ist_ohne_und_mit_e2_identisch():
    """E2 legt Wissen daneben — es entscheidet NICHT, ob der Lauf weitergeht.

    Belegt an `eskalation.entscheide`: derselbe State einmal ohne und einmal
    mit allen E2-Feldern ergibt dieselbe Entscheidung."""
    basis = {
        "welle_id": "TEST-E2", "stufe": 0, "versuche_inhalt": 0,
        "versuche_infra": 0, "versuche_stale": 0, "modell_wechsel": 0,
        "fingerprint_historie": [], "test_gate_ok": True,
        "test_returncode": 0, "build_returncode": 0,
        "pruefen_returncode": 1, "test_commit_sha": "abc",
        "lauf_start_ts": 0.0,
    }
    report = {"parse_fehler": "kaputt", "exit_code": 1}
    policy = eskalation.lade_policy()
    ohne = eskalation.entscheide(dict(basis), report, "pruefung", policy)
    mit = eskalation.entscheide(
        dict(basis, e2_rueckkanal_scharf=True, e2_maengel=["Mangel A"],
             e2_task_file="/x/auftrag.e2-runde1.md"),
        report, "pruefung", policy)
    assert (ohne.ziel, ohne.abbruch, ohne.situation, ohne.grund) == \
           (mit.ziel, mit.abbruch, mit.situation, mit.grund)


# ---------------------------------------------------------------------------
# 5: Reissleine — abgeschaltet ist argv byte-gleich zum Stand vor E2
# ---------------------------------------------------------------------------
def test_abgeschaltet_ist_argv_byte_gleich(tmp_path, monkeypatch):
    st = _state(tmp_path, pruefen_report=_report(_finding(roh="Mangel A")),
                e2_rueckkanal_scharf=False)
    cmd, updates = _run_build(monkeypatch, st)
    # #3473: Plan-Fassung wird unabhaengig vom Rueckkanal festgehalten.
    # #3236 E9.2: Audit-Bericht unabhaengig vom Rueckkanal; argv bleibt gleich.
    assert updates == {"build_returncode": 0, "plan_fp_bau": None, "bau_bericht": "\n"}
    assert cmd[cmd.index("--task-file") + 1] == st["build_task_file"]
    assert not list(tmp_path.glob("*e2-runde*"))


def test_alt_aufrufer_ohne_e2_felder_verhaelt_sich_wie_vorher(tmp_path, monkeypatch):
    st = _state(tmp_path, pruefen_report=_report(_finding(roh="Mangel A")))
    for feld in ("e2_rueckkanal_scharf", "e2_maengel", "e2_task_file"):
        st.pop(feld)
    cmd, updates = _run_build(monkeypatch, st)
    # #3236 E9.2: der gemeinsame Audit-Vertrag gilt auch fuer Alt-Aufrufer.
    assert updates == {"build_returncode": 0, "plan_fp_bau": None, "bau_bericht": "\n"}
    assert cmd[cmd.index("--task-file") + 1] == st["build_task_file"]


def test_abgeschaltet_ist_die_VOLLE_argv_byte_gleich(tmp_path, monkeypatch):
    """Nicht nur der --task-file-Pfad: die ganze Liste, Element fuer Element.

    Der erste Gegencheck-Lauf hat zu Recht bemaengelt, dass der Reissleinen-Test
    nur den Task-Pfad prueft."""
    st_aus = _state(tmp_path, pruefen_report=_report(_finding(roh="Mangel A")),
                    e2_rueckkanal_scharf=False)
    cmd_aus, _ = _run_build(monkeypatch, st_aus)
    # Referenz: derselbe State ganz ohne E2-Felder (= Stand vor der Etappe).
    st_ref = _state(tmp_path, pruefen_report=None)
    for feld in ("e2_rueckkanal_scharf", "e2_maengel", "e2_task_file",
                 "letzte_quelle", "pruefen_report"):
        st_ref.pop(feld, None)
    cmd_ref, _ = _run_build(monkeypatch, st_ref)
    assert cmd_aus == cmd_ref


# ---------------------------------------------------------------------------
# 6: Randfaelle aus dem Gegencheck (Fassung 1, NO-GO gpt-5.6-sol)
# ---------------------------------------------------------------------------
def test_alias_unter_dem_abgeleiteten_namen_trifft_das_original_nicht(
        tmp_path, monkeypatch):
    """Harter Link auf das Original unter dem abgeleiteten Namen.

    Der reine Namensvergleich reichte nicht — `write_text` schrieb durch den
    Alias hindurch in den Auftrag von Protokoll (am Code reproduziert)."""
    st = _state(tmp_path, pruefen_report=_report(_finding(roh="Mangel A")))
    original = st["build_task_file"]
    falle = g.e2_abgeleiteter_pfad(original, 1)
    try:
        os.link(original, falle)
    except (OSError, NotImplementedError, AttributeError):
        return                            # harte Links hier nicht verfuegbar
    vorher = hashlib.sha256(open(original, "rb").read()).hexdigest()
    cmd, updates = _run_build(monkeypatch, st)
    assert hashlib.sha256(open(original, "rb").read()).hexdigest() == vorher
    assert "e2_task_file" not in updates
    assert cmd[cmd.index("--task-file") + 1] == original


def test_symlink_unter_dem_abgeleiteten_namen_wird_verweigert(tmp_path):
    original = tmp_path / "auftrag.md"
    original.write_text("Bau bitte X.\n", encoding="utf-8")
    ziel = tmp_path / "auftrag.e2-runde1.md"
    try:
        ziel.symlink_to(original)
    except (OSError, NotImplementedError):
        return                            # Symlinks brauchen hier Rechte
    assert g.e2_ziel_sicher(str(ziel), str(original)) is False


def test_gewoehnliches_ziel_aus_einem_frueheren_lauf_darf_ueberschrieben_werden(
        tmp_path):
    original = tmp_path / "auftrag.md"
    original.write_text("Bau bitte X.\n", encoding="utf-8")
    ziel = tmp_path / "auftrag.e2-runde1.md"
    ziel.write_text("alter Lauf\n", encoding="utf-8")
    assert g.e2_ziel_sicher(str(ziel), str(original)) is True
    assert g.e2_ziel_sicher(str(tmp_path / "gibt_es_nicht.md"),
                            str(original)) is True


def test_typfalsche_felder_stuerzen_nicht_ab():
    # `blockers` als Skalar/String, `raw_output` als Zahl — fremdes JSON.
    for kaputt in ({"cli": "c", "model": "m", "blockers": 7, "raw_output": "R"},
                   {"cli": "c", "model": "m", "blockers": "B", "raw_output": "R"},
                   {"cli": "c", "model": "m", "blockers": None, "raw_output": 123},
                   {"cli": "c", "model": "m"}):
        block = g.e2_maengel_block(_report(kaputt), 1)
        assert block is None or "R" in block, kaputt
    # findings als String statt Liste
    assert g.e2_maengel_block({"findings": "kaputt"}, 1) is None


def test_original_nicht_als_utf8_dekodierbar_bricht_nicht_ab(tmp_path, monkeypatch):
    st = _state(tmp_path, pruefen_report=_report(_finding(roh="Mangel A")))
    with open(st["build_task_file"], "wb") as fh:
        fh.write(b"\xff\xfe kein utf-8 \x80\n")
    cmd, updates = _run_build(monkeypatch, st)
    assert "e2_task_file" not in updates
    assert cmd[cmd.index("--task-file") + 1] == st["build_task_file"]


def test_leerer_spaeterer_bericht_schreibt_keine_neue_datei(tmp_path, monkeypatch):
    """Bedingung 3 woertlich — und Bedingung 2 bleibt trotzdem gewahrt."""
    st = _state(tmp_path, pruefen_report=_report(_finding(roh="Mangel A")))
    _, u1 = _run_build(monkeypatch, st)
    st.update(u1)
    erste = st["e2_task_file"]
    vorher = sorted(p.name for p in tmp_path.glob("*e2-runde*"))

    st["pruefen_report"] = {"parse_fehler": "kaputt", "exit_code": 1}
    cmd2, u2 = _run_build(monkeypatch, st)
    assert "e2_task_file" not in u2 and "e2_maengel" not in u2
    assert sorted(p.name for p in tmp_path.glob("*e2-runde*")) == vorher
    # ... der schon gesammelte Mangel bleibt aber in Kraft.
    assert cmd2[cmd2.index("--task-file") + 1] == erste
    assert "Mangel A" in open(erste, encoding="utf-8").read()


def test_befund_bleibt_innen_zeichengenau(tmp_path, monkeypatch):
    """`wörtlich` heisst: nur Rand-Whitespace faellt weg, innen nichts."""
    roh = "Zeile 1: A\n\n   eingerueckt\tTabulator\nZeile 3: B"
    st = _state(tmp_path, pruefen_report=_report(_finding(roh="\n\n" + roh + "  \n")))
    _, updates = _run_build(monkeypatch, st)
    assert roh in open(updates["e2_task_file"], encoding="utf-8").read()


# ---------------------------------------------------------------------------
# 7: Randfaelle aus dem Gegencheck (Fassung 2, NO-GO gpt-5.6-sol)
# ---------------------------------------------------------------------------
def test_alias_der_erst_nach_der_pruefung_entsteht_trifft_das_original_nicht(
        tmp_path, monkeypatch):
    """Das Austausch-Fenster zwischen Pruefung und Schreiben.

    `e2_ziel_sicher` sieht ein freies Ziel; DANACH wird darunter ein harter Link
    auf das Original gelegt. Nur weil ueber eine neue Datei geschrieben und dann
    per `os.replace` ueber den Namen gezogen wird, bleibt das Original heil."""
    st = _state(tmp_path, pruefen_report=_report(_finding(roh="Mangel A")))
    original = st["build_task_file"]
    ziel = g.e2_abgeleiteter_pfad(original, 1)
    echt = g.e2_ziel_sicher

    def sicher_und_dann_falle(z, o):
        ok = echt(z, o)
        try:
            os.link(o, z)                 # der Austausch NACH der Pruefung
        except (OSError, NotImplementedError, AttributeError):
            pass
        return ok

    monkeypatch.setattr(g, "e2_ziel_sicher", sicher_und_dann_falle)
    vorher = hashlib.sha256(open(original, "rb").read()).hexdigest()
    _run_build(monkeypatch, st)
    assert hashlib.sha256(open(original, "rb").read()).hexdigest() == vorher, (
        "Das Original wurde durch den nachgeschobenen Alias ueberschrieben")
    assert "Mangel A" in open(ziel, encoding="utf-8").read()


def test_einzelnes_surrogat_im_bericht_bricht_nicht_ab(tmp_path, monkeypatch):
    """`json.loads` kann aus `\\udXXX` ein einzelnes Surrogat liefern — das
    laesst sich nicht nach UTF-8 kodieren. Fail-soft statt Absturz."""
    kaputt = json.loads('"vorher \\ud800 nachher"')
    st = _state(tmp_path, pruefen_report=_report(_finding(roh=kaputt)))
    cmd, updates = _run_build(monkeypatch, st)
    assert "e2_task_file" not in updates
    assert cmd[cmd.index("--task-file") + 1] == st["build_task_file"]
    assert not list(tmp_path.glob("*e2-runde*"))
    assert not list(tmp_path.glob("*.tmp*")), "halbe Datei liegengeblieben"


def test_pfad_ohne_dateinamen_liefert_none_statt_valueerror():
    # `Path("C:/").with_name(...)` wirft ValueError — die Fail-soft-Zusicherung
    # ist absolut, also wird das gefangen.
    entartet = ["/", "."]
    if os.name == "nt":
        entartet.insert(0, "C:/")     # Windows-Wurzel: with_name wirft ValueError
    for pfad in entartet:
        assert g.e2_abgeleiteter_pfad(pfad, 1) is None, pfad


def test_original_geht_zeichengenau_voran(tmp_path, monkeypatch):
    """Kein `rstrip` mehr: abschliessende Leerzeilen des Originals bleiben."""
    urtext = "Bau bitte X.\n\n\n"
    st = _state(tmp_path, pruefen_report=_report(_finding(roh="Mangel A")))
    # NACH _state schreiben — der Helfer legt die Auftragsdatei selbst an.
    open(st["build_task_file"], "w", encoding="utf-8", newline="").write(urtext)
    _, updates = _run_build(monkeypatch, st)
    inhalt = open(updates["e2_task_file"], encoding="utf-8").read()
    assert inhalt.startswith(urtext), "Der Urtext steht nicht zeichengenau vorn"


def test_original_ohne_abschliessenden_umbruch_bekommt_genau_einen(
        tmp_path, monkeypatch):
    st = _state(tmp_path, pruefen_report=_report(_finding(roh="Mangel A")))
    open(st["build_task_file"], "w", encoding="utf-8", newline="").write(
        "Bau bitte X.")          # bewusst OHNE abschliessenden Umbruch
    _, updates = _run_build(monkeypatch, st)
    inhalt = open(updates["e2_task_file"], encoding="utf-8").read()
    assert inhalt.startswith("Bau bitte X.\n\n" + g.E2_TRENNER)


# ---------------------------------------------------------------------------
# 8: Randfaelle aus dem Gegencheck (Fassung 3, NO-GO gpt-5.6-sol)
# ---------------------------------------------------------------------------
def test_fremde_temp_datei_wird_nicht_geloescht(tmp_path):
    """Nur aufraeumen, was dieser Aufruf selbst angelegt hat.

    Vor dem Fix loeschte der Fehlerpfad die fremde Datei, an der das exklusive
    Anlegen gerade gescheitert war — dieselbe Bauart wie
    gegencheck.py:1428-1436 (Befund-Akte MEMO_Bau-Fehlerbilder.md, Bauart 1)."""
    ziel = str(tmp_path / "a.e2-runde1.md")
    # Den Namen belegen, den der naechste Aufruf bilden wird.
    fremd = "%s.tmp%d_%d" % (ziel, os.getpid(), g._E2_TMP_ZAEHLER + 1)
    with open(fremd, "w", encoding="utf-8") as fh:
        fh.write("FREMD")
    assert g._e2_schreibe_atomar(ziel, "NEU\n") is False
    assert os.path.exists(fremd), "fremde Zwischendatei wurde geloescht"
    assert open(fremd, encoding="utf-8").read() == "FREMD"
    assert not os.path.exists(ziel), "trotz Fehlschlag eine Zieldatei erzeugt"


def test_eigene_temp_datei_wird_bei_fehlschlag_weggeraeumt(tmp_path):
    sur = json.loads('"a \\ud800 b"')          # nicht nach UTF-8 kodierbar
    ziel = str(tmp_path / "a.e2-runde1.md")
    assert g._e2_schreibe_atomar(ziel, sur) is False
    assert not list(tmp_path.glob("*.tmp*")), "halbe Datei liegengeblieben"


def test_zwei_schreibvorgaenge_auf_DASSELBE_ziel_kollidieren_nicht(tmp_path):
    """Muss auf denselben Zielpfad gehen, sonst beweist der Test den Zähler nicht.

    Verschiedene Ziele ergeben schon ohne Zähler verschiedene Temp-Namen — der
    Test wäre dann grün, ohne die Regel zu prüfen (vom Prüfer in Fassung 4
    benannt; Bauart 4 in der Befund-Akte MEMO_Bau-Fehlerbilder.md)."""
    ziel = str(tmp_path / "a.e2-runde1.md")
    vorher = g._E2_TMP_ZAEHLER
    assert g._e2_schreibe_atomar(ziel, "A\n") is True
    assert g._e2_schreibe_atomar(ziel, "B\n") is True
    assert open(ziel, encoding="utf-8").read() == "B\n"
    assert g._E2_TMP_ZAEHLER == vorher + 2, "Zähler ist nicht hochgelaufen"
    assert not list(tmp_path.glob("*.tmp*"))


def test_crlf_original_bleibt_crlf(tmp_path, monkeypatch):
    """`read_text` normalisierte CRLF still zu LF — damit war „zeichengenau" unwahr."""
    st = _state(tmp_path, pruefen_report=_report(_finding(roh="Mangel A")))
    with open(st["build_task_file"], "wb") as fh:
        fh.write(b"Bau bitte X.\r\n\r\n")
    _, updates = _run_build(monkeypatch, st)
    roh = open(updates["e2_task_file"], "rb").read()
    assert roh.startswith(b"Bau bitte X.\r\n\r\n"), roh[:40]


def test_cli_default_ist_aus():
    parser = g._build_arg_parser()
    args = parser.parse_args([
        "--welle-id", "TEST-x", "--set-id", "ticket-9001",
        "--build-cli", "opencode", "--build-model", "m",
        "--build-task-file", "a.md", "--build-out-dir", "o",
        "--test-path", "t", "--native", "claude", "--prompt-file", "p"])
    assert args.e2_rueckkanal == "aus"


# ---------------------------------------------------------------------------
# 9: #5343 — roter Test erreicht Log, Zustand und Bau-Auftrag
# ---------------------------------------------------------------------------
def _test_node_lauf(monkeypatch, state, returncode, stdout):
    """Faehrt `test_node` gegen eine pytest-Attrappe; Rueckgabe als State-Delta."""
    monkeypatch.setattr(g, "_current_head_sha", lambda cwd: "abc")
    monkeypatch.setattr(g, "_require_test_welle", lambda *a, **k: None)
    monkeypatch.setattr(g, "_fremd_projekt_datei", lambda baum: False)
    ergebnis = types.SimpleNamespace(returncode=returncode, stdout=stdout,
                                     stderr="")
    monkeypatch.setattr(g.subprocess, "run", lambda *a, **k: ergebnis)
    return g.test_node(dict(state, test_path="tests"))


def test_testfehler_erreicht_den_bauer(tmp_path, monkeypatch):
    st = _state(tmp_path)
    fehler = "FAILED tests/a.py::test_x - assert 1 == 2"
    st.update(_test_node_lauf(monkeypatch, st, 1, fehler + "\n"))
    st.update(letzte_quelle="test", e2_rueckkanal_scharf=True,
              e2_maengel=[], e2_task_file=None)
    cmd, _ = _run_build(monkeypatch, st)
    ziel = cmd[cmd.index("--task-file") + 1]
    assert ziel != st["build_task_file"]
    inhalt = open(ziel, encoding="utf-8").read()
    assert "## Roter Test des letzten Laufs" in inhalt
    assert "    " + fehler in inhalt


def test_testfehler_veraltet_nicht(tmp_path, monkeypatch):
    st = _state(tmp_path, pruefen_report=_report(_finding(roh="Mangel A")))
    _, u1 = _run_build(monkeypatch, st)
    st.update(u1)
    assert "Mangel A" in open(st["e2_task_file"], encoding="utf-8").read()

    fehler = "FAILED tests/a.py::test_x - assert 1 == 2"
    st.update(_test_node_lauf(monkeypatch, st, 1, fehler + "\n"))
    cmd2, u2 = _run_build(monkeypatch, st)
    st.update(u2)
    inhalt = open(cmd2[cmd2.index("--task-file") + 1], encoding="utf-8").read()
    assert "Mangel A" in inhalt and fehler in inhalt

    st.update(_test_node_lauf(monkeypatch, st, 0, "1 passed\n"))
    cmd3, u3 = _run_build(monkeypatch, st)
    st.update(u3)
    inhalt3 = open(cmd3[cmd3.index("--task-file") + 1], encoding="utf-8").read()
    assert "Mangel A" in inhalt3
    assert fehler not in inhalt3
    assert "Roter Test des letzten Laufs" not in inhalt3

    # Ohne Maengel und mit leerem Block gilt wieder der Original-Auftrag.
    st.update(e2_maengel=[], test_rot_block=[],
              e2_task_file=cmd3[cmd3.index("--task-file") + 1])
    cmd4, _ = _run_build(monkeypatch, st)
    assert cmd4[cmd4.index("--task-file") + 1] == st["build_task_file"]


def test_rot_tor_ablehnung_erreicht_den_bauer(tmp_path, monkeypatch):
    import rot_tor
    tor_zeile = "[ROT-TOR] kein neuer Test"
    monkeypatch.setattr(rot_tor, "rot_tor_pruefen",
                        lambda *a, **k: (2, "kein neuer Test"))
    st = _state(tmp_path)
    st.update(_test_node_lauf(monkeypatch, st, 0, "1 passed\n"))
    assert st["test_returncode"] == 2
    assert st["test_rot_block"] == [tor_zeile]
    st.update(letzte_quelle="test", e2_rueckkanal_scharf=True,
              e2_maengel=[], e2_task_file=None)
    cmd, _ = _run_build(monkeypatch, st)
    ziel = cmd[cmd.index("--task-file") + 1]
    inhalt = open(ziel, encoding="utf-8").read()
    assert "## Roter Test des letzten Laufs" in inhalt
    assert "    " + tor_zeile in inhalt
