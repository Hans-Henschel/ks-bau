#!/usr/bin/env python3
"""Tests fuer scripts/kontra.py (W-LANGSTACK-ZUORDNUNG-1 E1e).

Der Durchstich der Kennung --set-id/--welle-id über den ECHTEN Befehlsweg:
Die Tests setzen an kontra.run() an und fangen die gebaute Befehlsliste an
der Prozessgrenze ab (subprocess.run im Modul kontra ersetzt) — kein
Prozessstart, kein Modell, kein Netz. Ein Test, der nur den Helper
baue_gegencheck_befehl direkt ruft, liefe an der Übergabestelle in run()
vorbei und wäre grün, während run() die Kennung weiter verwirft (belegter
Fehler, im Repo zweimal aufgetreten) — er steht ZUSÄTZLICH, nie statt dessen.

Aufrufweg:  python -m pytest tests/test_kontra.py   — pytest ist noetig.
Zwei der drei Tests (test_run_mit_kennung_traegt_beide_schalter,
test_run_ohne_kennung_ist_byte_gleich) nehmen die pytest-Fixtures
monkeypatch/tmp_path. Der Direktaufruf `python tests/test_kontra.py` fuehrt
deshalb KEINEN Test aus — gemessen 2026-09-03: keine Ausgabe, Exit 0, also
ein falsches Gruen. Der __main__-Block am Dateiende bricht diesen Weg
seitdem sichtbar ab, statt still durchzugehen.
"""
import contextlib
import hashlib
import io
import json
import sys
import types
from pathlib import Path

import pytest


@pytest.mark.parametrize("art,roh,erwartet", [
    ("treue", "Eine auswertbare Antwort ohne Verdikt", "BEFUND"),
    ("kontra", "## KONTRA-BEFUND\nBauteil A -> streichen - Beleg: scripts/a.py:10", "BEFUND"),
    ("kontra", "Bauteil A -> streichen - Beleg: scripts/a.py:10", "UNPARSBAR"),
    ("kontra", "", "UNPARSBAR"),
    ("treue", "  ", "UNPARSBAR"),
])
def test_kontra_lauf_haengt_pruef_urteil_an(monkeypatch, art, roh, erwartet):
    # Echter Kindprozess-Anhaengeweg, nur Langfuse-Netzgrenze ersetzt.
    import gegencheck as gc
    import spuren_backend as sb
    meta = {"pruefung_id": "p", "pruef_platz": "0", "pruef_versuch": "1",
            "pruef_art": art}
    run = {"id": "o", "extra": {"metadata": meta}}
    monkeypatch.setattr(sb, "huellen_zu_pruefung", lambda *a, **k: [run])
    posts = []
    monkeypatch.setattr(sb, "urteil_anhaengen", lambda *a, **k: posts.append((a, k)))
    f = {"pruef_platz": "0", "pruef_versuch": "1", "adapter_exit": 0,
         "returncode": 0, "verdict": None, "run_status": "ok", "raw_output": roh}
    gc._urteil_anhaengen_mit([f], [], "p")
    assert len(posts) == 1
    assert posts[0][0][1] == erwartet
    if erwartet == "BEFUND":
        assert "befundzeilen=" in posts[0][0][2]


@pytest.mark.parametrize("grund,erwartet", [
    ("opencode_unbekanntes_ereignis", "BEFUND"),
    ("kontingent_erschoepft", "LAUF-FEHLER"),
])
def test_treue_adapter_ende_schreibt_genau_ein_format_urteil(monkeypatch, grund, erwartet):
    # E3: vorhandenes ist_auswertbar gilt auch beim benannten Adapter-Ende.
    import gegencheck as gc
    import spuren_backend as sb
    run = {"id": "o", "extra": {"metadata": {
        "pruefung_id": "p", "pruef_platz": "0", "pruef_versuch": "1",
        "pruef_art": "treue"}}}
    monkeypatch.setattr(sb, "huellen_zu_pruefung", lambda *a, **k: [run])
    posts = []
    monkeypatch.setattr(sb, "urteil_anhaengen", lambda *a, **k: posts.append(a))
    f = _adapter_ende(grund=grund, pruef_platz="0", pruef_versuch="1")
    gc._urteil_anhaengen_mit([f], [], "p")
    assert len(posts) == 1
    assert posts[0][1] == erwartet


_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "scripts"))

import kontra  # noqa: E402
# Schon beim Sammeln laden: papier_check startet beim Import selbst Kindprozesse (Wurzeln per git). Faellt der
# Erst-Import in einen Lauf mit ersetztem subprocess.run (auch ueber _treue_lauf aus test_pruef_runden.py),
# zaehlen diese Aufrufe als Pruefer-Starts mit (3 statt 1, #5658).
import papier_check  # noqa: E402,F401
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN


@pytest.fixture(autouse=True)
def _gate_loader_boundary(monkeypatch):
    # This file replaces subprocess.run/Popen to drive the motor; the real Node
    # loader belongs to test_oc_gate_v2.py (and the real-host live test).
    import cli_adapter as ca
    monkeypatch.setattr(ca, "_opencode_v2_gate", lambda: (_REPO / ".opencode/plugins/ks_gate_hook").resolve())


def test_w5a_schablonen_fassung_im_befehl():
    werte = []
    for schablone in ("Kontra-Vorlage {papier}", "Treue-Vorlage {papier}"):
        fassung = kontra.prompt_fassung(schablone)
        argv = kontra.baue_gegencheck_befehl("claude", "p.md", vorlage_fassung=fassung)
        werte.append(argv[argv.index("--vorlage-fassung") + 1])
        assert werte[-1] == fassung
    assert werte[0] != werte[1]


pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="die Treue-Motor-Tests lassen git init und den Motor-Job ueber die echte Prozessgrenze laufen (Materialerhalt), liegen laut Bericht J ueber 10 s je Test",
    zustaendig="SYS-LANGSTACK-01",
)


_E1E_SET = "ticket-9001"
_E1E_WELLE = "W-LANGSTACK-ZUORDNUNG-1"


class _FakeErgebnis:
    """Rueckgabe-Attrappe fuer subprocess.run — ein auswertbarer GO-Befund."""

    def __init__(self):
        report = {
            "exit_verdict": "GO",
            "findings": [
                {
                    "run_status": "ok",
                    "model": "attrappe",
                    "raw_output": "## KONTRA-BEFUND\n"
                                  "Bauteil A -> streichen - Beleg: scripts/a.py:10",
                },
            ],
        }
        self.stdout = json.dumps(report)
        self.stderr = ""
        self.returncode = 0


def _run_ueber_attrappe(monkeypatch, tmp_path, set_id=None, welle_id=None,
                        kennung="", bau_modell=None):
    """kontra.run(args) fahren und die gebaute Befehlsliste abfangen.

    Das echte Plan-Dokument liegt im temporaeren Ordner; --out zeigt ebenfalls
    dorthin (je Aufruf ein eigener Name — force=False blockt bestehende
    Dateien), damit run() seine Arbeitsdatei im finally selbst aufraeumt.
    """
    plan = tmp_path / "plan.md"
    plan.write_text("# Plan\n\nVolltext des Plans.\n", encoding="utf-8")
    out = tmp_path / ("angriff_%s.md" % kennung)
    gesehen = []

    def fake_run(befehl, **kwargs):
        # git-Aufrufe (z. B. wurzeln._git_toplevel ueber _papier_wurzel) bekommen
        # eine feste Attrappe (git rev-parse --show-toplevel = Repo-Ort);
        # abgefangen als Befehl wird nur der gegencheck-Aufruf.
        if Path(str(befehl[0])).stem.lower() == "git":
            return types.SimpleNamespace(
                returncode=0, stdout=str(kontra.REPO_ROOT) + "\n", stderr="")
        gesehen.append(list(befehl))
        return _FakeErgebnis()

    monkeypatch.setattr(kontra.subprocess, "run", fake_run)
    args = types.SimpleNamespace(
        native="claude",
        plan_doc=[str(plan)],
        suchauftrag=None,
        out=str(out),
        force=False,
        effort=None,
        timeout=None,
        pruef_runde=None,
        pruefer_override=[],
        effort_slot=[],
        set_id=set_id,
        welle_id=welle_id,
        bau_modell=bau_modell,
    )
    buf, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
        rc = kontra.run(args)
    assert gesehen, "subprocess.run wurde nicht gerufen"
    return gesehen[0], rc


def _ohne_prompt_wert(befehl):
    """Normiert den lauf-lokalen --prompt-file-Wert auf einen Platzhalter."""
    normal = list(befehl)
    for flag in ("--prompt-file", "--papier-datei"):
        for i, token in enumerate(normal):
            if token == flag:
                normal[i + 1] = "<lauf-lokal>"
    return normal


def test_run_mit_kennung_traegt_beide_schalter(monkeypatch, tmp_path):
    befehl, rc = _run_ueber_attrappe(monkeypatch, tmp_path,
                                     set_id=_E1E_SET, welle_id=_E1E_WELLE,
                                     kennung="mit")
    assert rc == 0, befehl
    assert befehl[befehl.index("--set-id") + 1] == _E1E_SET, befehl
    assert befehl[befehl.index("--welle-id") + 1] == _E1E_WELLE, befehl


def test_run_ohne_kennung_ist_byte_gleich(monkeypatch, tmp_path):
    mit, rc_mit = _run_ueber_attrappe(monkeypatch, tmp_path,
                                      set_id=_E1E_SET, welle_id=_E1E_WELLE,
                                      kennung="mit")
    ohne, rc_ohne = _run_ueber_attrappe(monkeypatch, tmp_path, kennung="ohne")
    assert rc_ohne == 0, ohne
    assert "--set-id" not in ohne, ohne
    assert "--welle-id" not in ohne, ohne
    # Byte-Gleichheit im Leerfall: der EINZIGE Unterschied zwischen Lauf mit
    # und ohne Kennung ist exakt das 4-Token-Segment am Ende — alles davor
    # (bis auf den lauf-lokalen --prompt-file-Wert) ist identisch. Damit ist
    # der Leerfall byte-gleich zum Stand vor dem Bau.
    mit_n = _ohne_prompt_wert(mit)
    ohne_n = _ohne_prompt_wert(ohne)
    segment = ["--set-id", _E1E_SET, "--welle-id", _E1E_WELLE]
    i = mit_n.index("--set-id")
    assert mit_n[i:i + len(segment)] == segment, mit_n
    assert mit_n[:i] + mit_n[i + len(segment):] == ohne_n, (mit_n, ohne_n)
    assert rc_mit == 0, mit


def test_run_erbt_stderr_statt_zu_puffern(monkeypatch, tmp_path):
    """Beleg fuer SYS-LAUFBERICHT-01 W3: subprocess.run puffert stderr NICHT.

    gegenchecks Live-Puls muss durchgereicht werden — also kein
    capture_output=True und stderr=None (geerbt), waehrend stdout weiter
    gepuffert wird (json.loads braucht ergebnis.stdout). Die Attrappe liefert
    weiter ein .stdout-Objekt, damit der getestete Pfad nicht bricht.
    """
    plan = tmp_path / "plan.md"
    plan.write_text("# Plan\n\nVolltext des Plans.\n", encoding="utf-8")
    out = tmp_path / "angriff_stderr.md"
    gesehen_kwargs = []

    def fake_run(befehl, **kwargs):
        # B2-Regressionslauf: Docwacht liest vorher git-Metadaten. Dieser Test
        # sichert die Puls-Durchreichung des Motors, nicht git capture_output.
        if any(Path(str(arg)).name == "gegencheck.py" for arg in befehl):
            gesehen_kwargs.append(kwargs)
        return _FakeErgebnis()

    monkeypatch.setattr(kontra.subprocess, "run", fake_run)
    args = types.SimpleNamespace(
        native="claude",
        plan_doc=[str(plan)],
        suchauftrag=None,
        out=str(out),
        force=False,
        effort=None,
        timeout=None,
        pruef_runde=None,
        pruefer_override=[],
        effort_slot=[],
        set_id=None,
        welle_id=None,
    )
    buf, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
        rc = kontra.run(args)
    assert rc == 0
    assert len(gesehen_kwargs) == 1, "gegencheck.py muss genau einmal laufen"
    kwargs = gesehen_kwargs[0]
    assert kwargs.get("capture_output") is not True, kwargs
    assert kwargs.get("stderr") is None, kwargs
    assert kwargs.get("stdout") is kontra.subprocess.PIPE, kwargs


def test_helper_setzt_nur_angegebene_kennungen():
    """Zusaetzlich (ersetzt die run-Tests nicht): der Helper im Direktaufruf."""
    befehl = kontra.baue_gegencheck_befehl("claude", "an.md", set_id=_E1E_SET)
    assert befehl[befehl.index("--set-id") + 1] == _E1E_SET, befehl
    assert "--welle-id" not in befehl, befehl


def test_e8_beispiel_2_und_4_autor_bis_zum_motor_bytegleich_ohne(monkeypatch, tmp_path):
    modell = "claude-sonnet-5-5"
    ohne, rc = _run_ueber_attrappe(monkeypatch, tmp_path, kennung="ohne-e8")
    mit, rc2 = _run_ueber_attrappe(monkeypatch, tmp_path, kennung="mit-e8", bau_modell=modell)
    assert rc == rc2 == 0
    assert mit[-2:] == ["--bau-modell", modell]
    assert _ohne_prompt_wert(mit[:-2]) == _ohne_prompt_wert(ohne)
    konzept, plan = _treue_docs(tmp_path)
    rc, ohne, *_ = _treue_lauf(monkeypatch, tmp_path, [konzept, plan])
    rc2, mit, *_ = _treue_lauf(monkeypatch, tmp_path, [konzept, plan], bau_modell=modell)
    assert rc == rc2 == 0
    assert mit[0][-2:] == ["--bau-modell", modell]
    assert _ohne_prompt_wert(mit[0][:-2]) == _ohne_prompt_wert(ohne[0])
    for verb in ("run", "treue"):
        args = kontra.baue_parser().parse_args([
            verb, "--native", "claude", "--plan-doc", "plan.md", "--bau-modell", modell])
        assert args.bau_modell == modell


def test_run_befehl_mit_ursprungs_kette(monkeypatch, tmp_path):
    """W-HAERTE-B B3: W5-argv plus Ursprungs-Pfad und Rücksetz-Plan.

    Ersetzt `test_run_befehl_byte_gleich_zum_stand_vor_w5` (gleiche feste Liste, erweitert).

    Grund der Anpassung: ohne diese Angaben wechselte die Kette mit jedem
    temporären Prompt; die Runden-Sperre könnte niemals greifen.
    """
    befehl, rc = _run_ueber_attrappe(monkeypatch, tmp_path, kennung="w5")
    assert rc == 0
    assert _ohne_prompt_wert(befehl) == [
        sys.executable, str(kontra.GEGENCHECK_PATH), "--native", "claude",
        "--prompt-file", "<lauf-lokal>", "--pruef-art", "kontra",
        "--papier-datei", "<lauf-lokal>", "--vorlage-fassung",
        kontra.prompt_fassung(kontra.SCHABLONE_PATH.read_text(encoding="utf-8")),
        "--ketten-papier", str(tmp_path / "plan.md"),
        "--ketten-plan", str(tmp_path / "plan.md")], befehl


def test_w5a_run_nutzt_rohe_schablone(monkeypatch, tmp_path):
    original = kontra.SCHABLONE_PATH.read_text(encoding="utf-8")
    vorlage = tmp_path / "vorlage.md"
    monkeypatch.setattr(kontra, "SCHABLONE_PATH", vorlage)
    werte = []
    for i, text in enumerate((original, original + "\nNeue Prueffrage.\n")):
        vorlage.write_text(text, encoding="utf-8")
        befehl, rc = _run_ueber_attrappe(monkeypatch, tmp_path, kennung=f"fassung-{i}")
        assert rc == 0
        wert = befehl[befehl.index("--vorlage-fassung") + 1]
        assert wert == kontra.prompt_fassung(text)
        werte.append(wert)
    assert werte[0] != werte[1]


# =========================================================================== #
# SYS-ZIELFADEN-01 W5 — Verb `treue` (Treue-Pruefer). Kein Modell, kein Netz:
# der Motor-Aufruf wird an der Prozessgrenze (subprocess.run) abgefangen.
# =========================================================================== #
#: SHA256 des gemessenen Auftragstexts (run_w5a2.py ABLEITUNG + "\n" + URTEIL,
#: = Kopf von plan/_runtime/W-ZIELFADEN-W5A-2/prompts/fall_F.md Zeilen 1-31
#: ohne CR) — am 2026-10-05 per sha256sum gemessen, nicht aus dem Code abgeleitet.
_GEMESSEN_SHA256 = "ea5149c2e635625f111978e454ae78b03dc601aed5aac8f7526797ad8af6bebe"


def _ziel_karte(wert):
    return "## Ziel-Karte\n\n| Feld | Wert |\n|---|---|\n| **Versuchsobjekt** | %s |\n" % wert


# Kurzfelder + Ziel-Abnahme-Zeile — seit R5b/R5c-Freigabe (BW5b-12) Pflicht in jedem
# Plan; ohne sie haelt der Bauplan-Waechter am Moment plan_pruefung.
# W-ABBAU-6: die Hans-Übersicht hält die Probe in alter Form (sonst gälte sie als neue
# Plan-Form und die Docwacht R1n verlangte deren Pflicht-Abschnitte).
_TREUE_KURZ = (
    "## Hans-Übersicht\n\n**Was die Welle tut:** Probe.\n\n"
    "| Welle | Was sie tut (in einfach) | notwendigkeit | Status |\n"
    "|---|---|---|---|\n"
    "| Probe (W1) | Sauber halten. | muss | 📋 |\n\n"
    "**Legende:** ✅ erledigt · 🔜 nächste · 📋 offen · ⏸ Park · 🔶 wartet auf Dich · ⭕ Lauf beendet, Ziel nicht erreicht\n\n"
    "**Als Nächstes:** Sauber halten.\n\n**Bei Dir:** nichts offen.\n\n"
    "**Zuletzt geändert:** 2026-10-26: Probe.\n\n"
    "**Ziel-Abnahme:** nicht erhoben · Grund: Probe\n\n"
)


@pytest.fixture(autouse=True)
def _treue_faehigkeit_cache_leeren():
    import cli_adapter as ca
    ca._treue_start_faehig.cache_clear()
    yield
    ca._treue_start_faehig.cache_clear()


def _treue_docs(tmp_path, vo_konzept="keins", vo_plan="keins", plan_text=None):
    konzept = tmp_path / "konzepte" / "KONZEPT_SYS-X-01.md"
    konzept.parent.mkdir(parents=True, exist_ok=True)
    konzept.write_text("> Kopf\n\n# KONZEPT — SYS-X-01\n\n" + _ziel_karte(vo_konzept)
                       + "\n## Kernziele\n\nZ1 Zusage eins.\n", encoding="utf-8")
    plan = tmp_path / "bauplaene" / "BAUPLAN_SYS-X-01.md"
    plan.parent.mkdir(parents=True, exist_ok=True)
    plan.write_text(plan_text if plan_text is not None else
                    "# BAUPLAN — SYS-X-01\n\n" + _TREUE_KURZ + _ziel_karte(vo_plan)
                    + "\n## Zuordnung Kernziel → Welle\n\n| Z1 | W1 |\n",
                    encoding="utf-8")
    return konzept, plan


def _finding(model, cli="opencode", run_status="ok", raw="| Aussage | Urteil |\n",
             verdict=None, truncated=False):
    return {"cli": cli, "model": model, "run_status": run_status,
            "adapter_status": "ok", "raw_output": raw, "verdict": verdict,
            "raw_output_truncated": truncated, "abbruch_grund": None}


def _report(*findings):
    return {"findings": list(findings), "wechsel_historie": [],
            "blind_arbeitsordner": "C:/tmp/ks_treue_x"}


def _treue_lauf(monkeypatch, tmp_path, docs, report=None, rc=0, override=None,
                vo_override=None, stdout=None, bau_modell=None):
    """kontra.treue(args) fahren; (rc, befehle, stdout-JSON|None, stderr, prompt)."""
    befehle = []

    class Ergebnis:
        def __init__(self):
            self.stdout = stdout if stdout is not None else json.dumps(
                report if report is not None else _report(
                    _finding("claude-sonnet-5-5", cli="claude"),
                    _finding("openai/gpt-6.1-sol")))
            self.returncode = rc

    def fake_run(befehl, **_kwargs):
        befehle.append(list(befehl))
        return Ergebnis()

    monkeypatch.setattr(kontra.subprocess, "run", fake_run)
    out = tmp_path / ("treue_prompt_%d.md" % len(list(tmp_path.glob("treue_prompt_*"))))
    args = types.SimpleNamespace(
        native="claude", plan_doc=[str(d) for d in docs],
        versuchsobjekt_konzept=vo_override, out=str(out), force=False,
        effort=None, timeout=None, pruef_runde=None, set_id=None, welle_id=None,
        pruefer_override=list(override or []), effort_slot=[], bau_modell=bau_modell)
    buf, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
        code = kontra.treue(args)
    ausgabe = json.loads(buf.getvalue()) if buf.getvalue().strip() else None
    prompt = out.read_text(encoding="utf-8") if out.exists() else None
    return code, befehle, ausgabe, err.getvalue(), prompt


@pytest.mark.parametrize("adapter_exit", [2, 5, 1])
@pytest.mark.parametrize("anzahl_abbruch", [1, 2])
def test_3120_treue_startabbruch_felder(monkeypatch, tmp_path, adapter_exit, anzahl_abbruch):
    findings = [_finding("claude-sonnet-5-5", cli="claude"), _finding("deepseek", cli="pi")]
    for i, f in enumerate(findings):
        f.update(adapter_exit=adapter_exit if i < anzahl_abbruch else 0,
                 returncode=None if i < anzahl_abbruch else 0, note="Startgrund " + f["cli"])
        if i < anzahl_abbruch:
            f.update(run_status="run_error", raw_output="", abbruch_grund="start")
    code, _, report, err, _ = _treue_lauf(monkeypatch, tmp_path, _treue_docs(tmp_path),
        report=_report(*findings), rc=1)
    erwartet = adapter_exit in (2, 5) and anzahl_abbruch == 2
    assert code == (1 if anzahl_abbruch == 2 else 2)
    assert ("konstruktionsfehler" in report) is erwartet
    assert ("KONSTRUKTIONSFEHLER" in err) is erwartet
    assert report["pruefer"][0]["adapter_exit"] == adapter_exit
    assert report["pruefer"][0]["returncode"] is None
    if erwartet:
        assert "Startgrund claude" in err and "Startgrund pi" in err


def test_3120_normalfall_claude_pi(monkeypatch, tmp_path):
    findings = [_finding("claude-sonnet-5-5", cli="claude"), _finding("deepseek", cli="pi")]
    for f in findings:
        f.update(adapter_exit=0, returncode=0)
    code, _, report, _, _ = _treue_lauf(monkeypatch, tmp_path, _treue_docs(tmp_path),
                                     report=_report(*findings))
    assert code == 0 and report["geprueft_von"] == "2 von 2"
    assert "konstruktionsfehler" not in report


def test_treue_f3_reale_abnahmeform_kernziele_und_laute_grenze(monkeypatch, tmp_path):
    # Abnahme-/Kernziel-Form aus dem realen Hauptplan SYS-KONTINGENT-ROBUST-01.
    text = ("# BAUPLAN — SYS-X-01\n\n" + _TREUE_KURZ + "## Ziel-Karte\n\n"
            "**Von Hans abgenommen am 2026-10-09** (Hans antwortete „1“).\n\n"
            "| **Versuchsobjekt** | keins |\n| **Kernziele** | Z1 |\n\n"
            "**Kernziele Z1 (abgenommen, im Wortlaut):**\n\n"
            "- **Z1 — Zusage:** *„Die Maschine trägt die Zusage.“*\n\n"
            "## Wellen\nPlan-Volltext mit einer Welle\n")
    plan = tmp_path / "BAUPLAN_X.md"
    plan.write_text(text, encoding="utf-8")
    code, cmds, report, err, prompt = _treue_lauf(monkeypatch, tmp_path, ["keins", plan])
    assert code == 0 and len(cmds) == 1
    assert report["konzept"] is None and "ERSATZGRUNDLAGE" in prompt
    assert "kein unabhängiges Konzept" in report["grundlage_vermerk"]
    assert "schwächere Prüfung" in err
    for kaputt, erwartet in ((text.replace("**Von Hans abgenommen am 2026-10-09**", "Entwurf"), "nicht von Hans abgenommen"),
                             (text.replace("## Ziel-Karte", "## Andere Karte"), "Ziel-Karte fehlt"),
                             (text.replace("- **Z1", "- **X1"), "Kernziele im Wortlaut fehlen")):
        plan.write_text(kaputt, encoding="utf-8")
        code, cmds, report, err, _prompt = _treue_lauf(monkeypatch, tmp_path, ["keins", plan])
        assert code == 1 and cmds == [] and report is None
        assert erwartet in err


def _bot_treue_welt(tmp_path, monkeypatch, stand="an", mit_beleg=True):
    import vertretung_schalter as vs
    url = "https://github.com/Hans-Henschel/kalter-stern/issues/4979#issuecomment-900001"
    text = ("## Ziel-Karte\n\n**Vom Review-Bot abgenommen am 2026-12-20** · Beleg " + url
            + "\n\n- **Z1 — Test:** Zusage.\n\n## Ende\n")
    gate = kontra._gate_vorflug()
    block = gate._ziel_karte_block(text)
    monkeypatch.setenv("KS_FREIGABE_WURZEL", str(tmp_path))
    (tmp_path / "vertretung.json").write_text(json.dumps({"version": 1, "verlauf": [
        {"zeit": "2026-12-20T09:00:00Z", "stand": stand},
        {"zeit": "2026-12-20T11:00:00Z", "stand": "aus" if stand == "an" else "an"}]}), encoding="utf-8")
    (tmp_path / "abnahmen").mkdir()
    if mit_beleg:
        (tmp_path / "abnahmen/4979-test.json").write_text(json.dumps({"version": 1,
            "antrag_id": "4979-test", "ticket": 4979, "zeit": "2026-12-20T10:00:00Z",
            "kommentar_url": url, "karte_sha12": vs.karte_sha12(block)}), encoding="utf-8")
    monkeypatch.setattr(vs, "oeffne_standard", lambda p: vs.OffeneDatei(p.read_bytes(), vs.BOT_KONTO, False, 1))
    return text, block


def test_treue_bot_abnahme_gilt_bei_an_zur_entstehung(tmp_path, monkeypatch):
    text, block = _bot_treue_welt(tmp_path, monkeypatch)
    assert kontra.treue_ersatzgrundlage(text) == block.strip() + "\n"


def test_treue_bot_abnahme_bei_aus_zur_entstehung_gilt_nicht(tmp_path, monkeypatch):
    text, _ = _bot_treue_welt(tmp_path, monkeypatch, stand="aus")
    with pytest.raises(kontra.KontraFehler, match="nicht von Hans abgenommen"):
        kontra.treue_ersatzgrundlage(text)


def test_treue_bot_zeile_ohne_beleg_gilt_nicht(tmp_path, monkeypatch):
    text, _ = _bot_treue_welt(tmp_path, monkeypatch, mit_beleg=False)
    with pytest.raises(kontra.KontraFehler, match="nicht von Hans abgenommen"):
        kontra.treue_ersatzgrundlage(text)


def test_treue_nur_bauplan_bricht_ab(monkeypatch, tmp_path):
    _konzept, plan = _treue_docs(tmp_path)
    code, befehle, ausgabe, err, _p = _treue_lauf(monkeypatch, tmp_path, [plan])
    assert code == 1 and befehle == [] and ausgabe is None
    assert "genau ein Konzept" in err, err


def test_treue_zwei_konzepte_brechen_ab(monkeypatch, tmp_path):
    konzept, _plan = _treue_docs(tmp_path)
    zweites = tmp_path / "anders" / "K2.md"
    zweites.parent.mkdir()
    zweites.write_text("# KONZEPT — Y\n\n" + _ziel_karte("keins"), encoding="utf-8")
    code, befehle, _a, err, _p = _treue_lauf(monkeypatch, tmp_path, [konzept, zweites])
    assert code == 1 and befehle == []
    assert "genau ein Konzept" in err, err


def test_treue_versuchsobjekt_fehlt_bricht_ab(monkeypatch, tmp_path):
    konzept, plan = _treue_docs(
        tmp_path, plan_text="# BAUPLAN — SYS-X-01\n\n" + _TREUE_KURZ + "## Ziel-Karte\n\n| **Kernziel** | Z1 |\n")
    code, befehle, _a, err, _p = _treue_lauf(monkeypatch, tmp_path, [konzept, plan])
    assert code == 1 and befehle == []
    assert "Feld Versuchsobjekt fehlt" in err, err


# Hauptplan in voller Form (Ziel-Karte mit allen Feldern, Zuordnung, Vision-Anker):
# seit R6-Freigabe (BW5b-12) muss der Kopf-Link eines Wellen-Bauplans darauf zeigen,
# sonst haelt der Bauplan-Waechter am Moment plan_pruefung.
_TREUE_HAUPTPLAN_VOLL = (
    "# BAUPLAN — HAUPT\n\n## Hans-Übersicht\n\nWas die Initiative tut: Test.\n\n"
    "## Ziel-Karte\n\n| Feld | Inhalt |\n|---|---|\n"
    "| **Wer tut danach was anders** | Hans liest eine Zahl ab |\n"
    "| **Woran gemessen (eine Messgröße)** | stiller Wegfall |\n"
    "| **Ausgangswert** | 4 |\n| **Prüftermin** | 2026-12-15 |\n"
    "| **Versuchsobjekt** | keins |\n| **Kernziele** | Z1 unten |\n\n"
    "- **Z1 — Test:** *„Test.\"*\n\n"
    "## Zuordnung Kernziel → Welle\n\n| Kernziel | Welle(n) | Wie |\n|---|---|---|\n| **Z1** Test | W1 | trägt |\n\n"
    "## Vision-Anker\n\nIn einem Satz: Test.\n\n1. Schritt eins\n2. Schritt zwei\n\n"
    "**Visuelle Karte:**\n```\nA → B → C\n```\n")


@pytest.fixture
def fgh_papiere(tmp_path):
    """Echter Kopf-Link und vollständiger, abgenommener Hauptplan für #1659."""
    haupt_text = _TREUE_HAUPTPLAN_VOLL.replace(
        "## Ziel-Karte\n\n", "## Ziel-Karte\n\n**Von Hans abgenommen am 2026-11-10**\n\n")
    haupt = tmp_path / "bauplaene" / "BAUPLAN_HAUPT.md"
    haupt.parent.mkdir(parents=True)
    haupt.write_text(haupt_text, encoding="utf-8")
    konzept, welle = _treue_docs(tmp_path, plan_text=(
        "# BAUPLAN — Welle\n\n**Stand:** 2026-11-10 · **Hauptplan:** [H](BAUPLAN_HAUPT.md)\n\n"
        + _TREUE_KURZ + "## Ziel-Karte\n\nVerweis auf den Hauptplan.\n"))
    return konzept, welle, haupt, haupt_text


@pytest.mark.parametrize("fall", ["aufgeloest", "kein_wellenplan", "link_nicht_aufloesbar",
                                  "hauptplan_unvollstaendig", "papier_nicht_lesbar"])
def test_fgh_aufloesung_alle_status(fgh_papiere, tmp_path, fall):
    konzept, welle, haupt, haupt_text = fgh_papiere
    papier = welle
    if fall == "kein_wellenplan":
        papier = konzept
    elif fall == "papier_nicht_lesbar":
        papier = tmp_path / "BAUPLAN_FEHLT.md"
    elif fall == "link_nicht_aufloesbar":
        welle.write_text(welle.read_text(encoding="utf-8").replace("BAUPLAN_HAUPT.md", "BAUPLAN_FEHLT.md"), encoding="utf-8")
    elif fall == "hauptplan_unvollstaendig":
        haupt.write_text(haupt_text.replace("| **Prüftermin** | 2026-12-15 |\n", ""), encoding="utf-8")
    status, pfad, text, grund = kontra.loese_hauptplan_auf(papier)
    assert status == fall, grund
    if fall == "aufgeloest":
        assert pfad == haupt.resolve() and text == haupt_text and grund == ""
    elif fall == "kein_wellenplan":
        assert (pfad, text, grund) == (None, None, "")
    else:
        assert {"link_nicht_aufloesbar": "Hauptplan nicht auflösbar",
                "hauptplan_unvollstaendig": "Nachreich-Pflicht am Hauptplan",
                "papier_nicht_lesbar": "Plan-Papier nicht lesbar"}[fall] in grund


@pytest.mark.parametrize("mit_konzept", [True, False])
def test_fgh_treue_prueft_welle_hauptplan_grundlage(monkeypatch, tmp_path, fgh_papiere, mit_konzept):
    konzept, welle, haupt, haupt_text = fgh_papiere
    basis, pruefling = kontra.teile_treue_eingabe(
        [(welle, welle.read_text(encoding="utf-8"))], (haupt, haupt_text))
    assert basis == (haupt, kontra.treue_ersatzgrundlage(haupt_text))
    assert pruefling[0] == welle
    code, cmds, report, err, prompt = _treue_lauf(
        monkeypatch, tmp_path, [konzept if mit_konzept else "keins", welle])
    assert code == 0 and len(cmds) == 1, err
    assert report["bauplan"] == str(welle.resolve())
    assert "BAUPLAN — lies vollständig: " + str(welle.resolve()) in prompt
    assert "Zusagen anderer Wellen sind keine Lücke dieses Plans." in prompt
    if not mit_konzept:
        assert report["grundlage_vermerk"].startswith("Grundlage: abgenommene Ziel-Karte des Hauptplans")
        assert "aus demselben Papier" not in err


@pytest.mark.parametrize("aenderung", ["fehlt", "doppelt"])
def test_fgh_wellen_marker_muss_genau_einmal_stehen(aenderung):
    vorlage = kontra.TREUE_SCHABLONE_PATH.read_text(encoding="utf-8")
    marker = "<!-- TREUE:ZUSATZ-WELLE:ANFANG -->"
    if aenderung == "fehlt":
        vorlage = vorlage.replace(marker, "")
    else:
        vorlage += "\n" + marker + "\n"
    with pytest.raises(kontra.KontraFehler, match="Marker ZUSATZ-WELLE"):
        kontra.treue_vorlage_bloecke(vorlage)


def test_treue_wellen_bauplan_bricht_am_fehlenden_feld_ab(monkeypatch, tmp_path):
    """Wellen-Bauplan (Kopffeld **Hauptplan:**, keine Versuchsobjekt-Zeile):
    derselbe Abbruch am fehlenden Feld, kein Motor-Aufruf — und der verlinkte
    Hauptplan wird NICHT gelesen (Hauptplan-Aufloesung ist W5b, geparkt)."""
    haupt = tmp_path / "bauplaene" / "BAUPLAN_HAUPT.md"
    haupt.parent.mkdir(parents=True, exist_ok=True)
    haupt.write_text(_TREUE_HAUPTPLAN_VOLL, encoding="utf-8")
    konzept, plan = _treue_docs(
        tmp_path, plan_text=("# BAUPLAN — SYS-X-01 W2\n\n" + _TREUE_KURZ + "**Stand:** 2026-10-26 · "
                             "**Hauptplan:** [BAUPLAN_HAUPT](BAUPLAN_HAUPT.md)\n\n## Ziel-Karte\n\n"
                             "Verweis auf den Hauptplan (Kernziele Z1).\n"))
    gelesen = []
    echt = kontra._lese_text

    def spion(pfad, bezeichnung):
        gelesen.append(Path(pfad).resolve())
        return echt(pfad, bezeichnung)

    monkeypatch.setattr(kontra, "_lese_text", spion)
    code, befehle, _a, err, _p = _treue_lauf(monkeypatch, tmp_path, [konzept, plan])
    assert code == 1 and befehle == []
    assert "Feld Versuchsobjekt fehlt" in err, err
    assert haupt.resolve() not in gelesen, gelesen


def test_treue_stufe_klein_bricht_am_fehlenden_feld_ab(monkeypatch, tmp_path):
    konzept, plan = _treue_docs(
        tmp_path, plan_text="# BAUPLAN — SYS-X-01\n\n" + _TREUE_KURZ + "## Ziel-Karte\n\nentfällt, Stufe klein\n")
    code, befehle, _a, err, _p = _treue_lauf(monkeypatch, tmp_path, [konzept, plan])
    assert code == 1 and befehle == []
    assert "Feld Versuchsobjekt fehlt" in err, err


def test_treue_versuchsobjekt_weicht_ab(monkeypatch, tmp_path):
    konzept, plan = _treue_docs(tmp_path, vo_konzept="keins", vo_plan="SYS-DL-01")
    code, befehle, _a, err, _p = _treue_lauf(monkeypatch, tmp_path, [konzept, plan])
    assert code == 1 and befehle == []
    assert "weicht ab" in err, err


def test_treue_versuchsobjekt_konzept_fehlt_ohne_motor(monkeypatch, tmp_path):
    monkeypatch.setattr(kontra, "REPO_ROOT", tmp_path)
    konzept, plan = _treue_docs(tmp_path, vo_konzept="SYS-DL-01", vo_plan="SYS-DL-01")
    code, befehle, _a, err, _p = _treue_lauf(monkeypatch, tmp_path, [konzept, plan])
    assert code == 1 and befehle == []
    assert "Konzept des Versuchsobjekts fehlt" in err, err


def test_treue_versuchsobjekt_konzept_vom_standard_ort(monkeypatch, tmp_path):
    """Ohne Schalter: VO wird aufgelöst und im Grundlagenträger bezeichnet."""
    monkeypatch.setattr(kontra, "REPO_ROOT", tmp_path)
    vo = tmp_path / _REL_VORHABEN / "bau-system" / "1500-t" / "KONZEPT_SYS-DL-01.md"
    vo.parent.mkdir(parents=True)
    vo.write_text("# KONZEPT — DL\nKernziel: Zuege abnehmen.\n", encoding="utf-8")
    konzept, plan = _treue_docs(tmp_path, vo_konzept="SYS-DL-01", vo_plan="SYS-DL-01")
    code, befehle, ausgabe, err, prompt = _treue_lauf(monkeypatch, tmp_path, [konzept, plan])
    assert code == 0 and len(befehle) == 1, err
    assert ausgabe["versuchsobjekt_konzept"] == str(vo.resolve())
    assert befehle[0].count("--papier-datei") == 2
    bloecke = kontra.treue_vorlage_bloecke(kontra.TREUE_SCHABLONE_PATH.read_text(encoding="utf-8"))
    assert bloecke[kontra.TREUE_MARKER_KEINS] in prompt
    assert bloecke[kontra.TREUE_MARKER_VERSUCHSOBJEKT] in prompt
    assert vo.read_text(encoding="utf-8") not in prompt


def test_treue_versuchsobjekt_konzept_per_schalter(monkeypatch, tmp_path):
    monkeypatch.setattr(kontra, "REPO_ROOT", tmp_path)
    vo = tmp_path / "woanders" / "DL.md"
    vo.parent.mkdir()
    vo.write_text("DL-Kern\n", encoding="utf-8")
    konzept, plan = _treue_docs(tmp_path, vo_konzept="SYS-DL-01", vo_plan="SYS-DL-01")
    code, befehle, ausgabe, err, prompt = _treue_lauf(
        monkeypatch, tmp_path, [konzept, plan], vo_override=str(vo))
    assert code == 0 and len(befehle) == 1, err
    assert ausgabe["versuchsobjekt_konzept"] == str(vo.resolve())
    assert befehle[0].count("--papier-datei") == 2
    assert "DL-Kern" not in prompt


def test_treue_prompt_gemessen_zeichengleich_und_nummeriert(monkeypatch, tmp_path):
    import hashlib
    konzept, plan = _treue_docs(tmp_path)
    code, _b, ausgabe, _err, prompt = _treue_lauf(monkeypatch, tmp_path, [plan, konzept])
    assert code == 0
    bloecke = kontra.treue_vorlage_bloecke(kontra.TREUE_SCHABLONE_PATH.read_text(encoding="utf-8"))
    gemessen = bloecke[kontra.TREUE_MARKER_GEMESSEN]
    assert hashlib.sha256(gemessen.encode("utf-8")).hexdigest() == _GEMESSEN_SHA256
    neu = gemessen.replace("Nutze ausschließlich die eingebetteten Dokumente.",
                           "Nutze ausschließlich die bezeichneten Papierfassungen.", 1)
    assert prompt.startswith(neu + "\n" + bloecke[kontra.TREUE_MARKER_KEINS] + "\n"), prompt[:300]
    k_text = konzept.read_text(encoding="utf-8")
    p_text = plan.read_text(encoding="utf-8")
    assert str(konzept.resolve()) in prompt and str(plan.resolve()) in prompt
    assert k_text not in prompt and p_text not in prompt
    assert "LESE-KONTROLLANTWORT" in prompt
    assert kontra.TREUE_KOPF_VERSUCHSOBJEKT not in prompt
    assert bloecke[kontra.TREUE_MARKER_VERSUCHSOBJEKT] not in prompt
    # Nur der Pruefer-Teil geht an die Pruefer, nicht der Router-/Helfer-Text.
    assert "Abgleich-Auftrag" not in prompt and "<!--" not in prompt
    assert ausgabe["bauplan"] == str(plan.resolve())
    assert ausgabe["konzept"] == str(konzept.resolve())


@pytest.mark.parametrize("version", ["1.18.2", "", "1.19.6-beta"])
def test_3297_kontra_unfaehig_lauter_startabbruch_ohne_modelllauf(monkeypatch, tmp_path, capsys, version):
    import cli_adapter as ca
    import model_registry as mr
    _, seen, spawned = _papier_motor_naht(monkeypatch, tmp_path)
    monkeypatch.setattr(mr, "alle_kandidaten", lambda *a, **kw: [
        {"cli": "opencode", "model": "openai/gpt-6.1-sol"},
        {"cli": "opencode", "model": "opencode-go/deepseek-v4.1-flash"}])
    def probe(popen, argv, **kw):
        assert argv == ["fixture-opencode", "--version"]
        return types.SimpleNamespace(returncode=0, stdout=version, stderr="")

    monkeypatch.setattr(ca.lastsicht, "run", probe)
    docs = _treue_docs(tmp_path)
    code = kontra.main(["treue", "--native", "claude", "--plan-doc", str(docs[0]),
                        "--plan-doc", str(docs[1])])
    output = capsys.readouterr()
    # E2: Beide Wege erreichen den echten Adapter, der vor _spawn laut sperrt.
    assert code == 1 and spawned == []
    assert len(seen) == 2
    assert {e["argv"][e["argv"].index("--model") + 1] for e in seen} == {
        "openai/gpt-6.1-sol", "opencode-go/deepseek-v4.1-flash"}
    assert all(e["argv"][e["argv"].index("--cli") + 1] == "opencode" for e in seen)
    assert "opencode ausgeschlossen" not in output.err
    assert "KONSTRUKTIONSFEHLER" in output.err
    assert "vor dem Senden" in output.err
    grund = "unter Mindestversion 1.19.0" if version == "1.18.2" else "nicht lesbar"
    assert grund in output.err
    assert (repr(version) if not version else version) in output.err
    report = json.loads(output.out)
    assert report["konstruktionsfehler"] is True
    assert report["geprueft_von"] == "0 von 2"
    assert len(report["pruefer"]) == 2
    for pruefer in report["pruefer"]:
        assert pruefer["adapter_exit"] == ca.EX_USAGE
        assert pruefer["returncode"] is None
        assert pruefer["auswertbar"] is False


def _papier_motor_naht(monkeypatch, tmp_path, version="1.19.0"):
    """Public kontra -> gegencheck.main -> run_adapter -> cmd_run -> _spawn.

    Nur Konfiguration/Zugangsliste und externe Prozesse sind Fixtures. Git wird
    wirklich ausgeführt; kein Modell/keine native Read-Denial-Probe. Claude ist
    hier nur eine gekennzeichnete Antwortfixture, kein Wirkungsbeleg.
    """
    import cli_adapter as ca
    import gegencheck as gc
    import model_registry as mr
    import threading

    # Echte Adapter sind getrennte Prozesse. Die In-Process-Naht muss ihre
    # globalen stdout/stderr-Umleitungen gegen parallele Slots serialisieren.
    adapter_lock = threading.Lock()

    original_run = kontra.subprocess.run
    git = original_run(["git", "init", "--quiet", str(tmp_path)], capture_output=True)
    assert git.returncode == 0, git.stderr
    monkeypatch.chdir(tmp_path)
    assert Path(gc._git_baum_von(tmp_path, runner=original_run)) == tmp_path
    seen, spawned = [], []
    monkeypatch.delenv("KS_FAKE_CLI", raising=False)
    monkeypatch.setattr(kontra, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(gc.lauf_log, "_RUNTIME_DIR", tmp_path / "_runtime")
    karte = {(cli, model): {"freigabe": frozenset({"pruefung"})}
             for cli, model in (("claude", "claude-sonnet-5-6"),
                                ("opencode", "openai/gpt-6.1-sol"),
                                ("opencode", "opencode-go/deepseek-v4.1-flash"))}
    monkeypatch.setattr(gc, "_pruefkarte", lambda _fn=None: karte)
    # Die synthetische Karte hat keine Verweis-Zellen. Belegquelle explizit
    # ersetzen; dieser Durchstich prueft Materialtransport/Adapter, nicht Guete.
    import pruef_freigabe
    monkeypatch.setattr(pruef_freigabe, "freigabe_gueltig", lambda basis, art: (True, ""))
    monkeypatch.setattr(mr, "alle_kandidaten", lambda *a, **kw: [
        {"cli": cli, "model": model} for cli, model in karte])
    monkeypatch.setattr(mr, "pruefe_modellname", lambda *a: (True, "fixture"))
    # Hersteller des Durchreichers kommt aus dem Katalog (~/.cache/opencode/models.json);
    # im CI fehlt er -> Fixture-Katalog, damit der Ersatz-Kandidat belegt ist.
    monkeypatch.setattr(mr, "katalog", lambda *a, **k: {"opencode-go": {"models": {
        "deepseek-v4.1-flash": {"family": "deepseek"}}}})
    monkeypatch.setattr(mr, "familien_drift", lambda *a, **kw: {})
    monkeypatch.setattr(mr, "zen_reserve_kandidaten", lambda *a, **kw: [])
    monkeypatch.setattr(ca, "_resolve_bin", lambda cli: "fixture-opencode")
    monkeypatch.setattr(ca, "_opencode_global_dir", lambda: tmp_path / "empty-global")
    raw = "## KONTRA-BEFUND\nBauteil A -> behalten - Beleg fixture.py:1\n| Zusage | trägt |\nLückenliste: keine\nVERDIKT GO\n"

    def values(argv, flag):
        return [argv[i + 1] for i, token in enumerate(argv) if token == flag]

    def spawn(argv, prompt_text, timeout, **kwargs):
        ws = Path(kwargs["cwd"])
        assert "--dir" not in argv
        assert "--standalone" in argv
        assert values(argv, "--agent") == ["ks-pruefer"] and "--pure" not in argv
        assert gc._git_baum_von(ws, runner=original_run) is None
        overlay = json.loads(kwargs["extra_env"][ca.DIENST_SPERRE_ENV])
        rights = overlay["permission"]
        assert rights == overlay["agent"]["ks-pruefer"]["permission"]
        assert rights["*"] == "deny" and rights["read"]["*"] == "deny"
        allowed = {p.relative_to(ws).as_posix() for p in ws.glob("*.md")}
        assert len(allowed) == 2 and set(rights["read"]) == {"*"} | allowed
        assert all(rights["read"][p] == "allow" for p in allowed)
        assert overlay["plugins"] == [*(str((_REPO / '.opencode/plugins' / name).resolve()) for name in (
            'ks_gate_hook', 'ks_kontext_melder',
            'ks_wieder', 'ks_session_title', 'ks_bericht')), "-ks-disziplin-reminder"]
        assert "plugin" not in overlay
        assert not any(p.read_text(encoding="utf-8") in prompt_text for p in ws.glob("*.md"))
        spawned.append((list(argv), str(ws)))
        return raw, "", 0

    monkeypatch.setattr(ca, "_spawn", spawn)

    def wait_inner(argv, puls_datei, **kwargs):
        papers = [Path(p) for p in values(argv, "--papier-datei")]
        prompt = Path(values(argv, "--prompt-file")[0]).read_text(encoding="utf-8")
        art = values(argv, "--pruef-art")[0]
        cli = values(argv, "--cli")[0]
        entry = {"argv": list(argv), "papers": papers, "bytes": [p.read_bytes() for p in papers],
                 "prompt": prompt, "art": art}
        seen.append(entry)
        for p in papers:
            assert str(p) in prompt
            assert p.read_text(encoding="utf-8") not in prompt
        if art == "treue":
            ws = Path(values(argv, "--workspace-root")[0])
            assert values(argv, "--control-root") == [str(ws)]
            assert len(papers) == 2 and all(p.parent == ws for p in papers)
            assert ws.as_posix().endswith("/_runtime")
            assert gc._git_baum_von(ws, runner=original_run) is None
            rolle = ws / ".opencode/agent/ks-pruefer.md"
            header = json.loads(rolle.read_text(encoding="utf-8").split("---")[1])
            assert header["mode"] == "all"
            assert json.loads((ws / "opencode.json").read_text(encoding="utf-8"))["permission"] == header["permission"]
            if cli == "opencode":
                assert ca._resolve_rolle("ks-pruefer", cwd=ws)[0] == "ks-pruefer"
                args = types.SimpleNamespace(cli=cli, model=values(argv, "--model")[0],
                    prompt_file=values(argv, "--prompt-file")[0], effort=None, timeout=0,
                    pruef_art=art, papier_datei=[str(p) for p in papers],
                    workspace_root=str(ws), control_root=str(ws), rolle="ks-pruefer")
                out, err = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    code = ca.cmd_run(args)
                return code, out.getvalue(), err.getvalue()
        envelope = {"cli": cli, "model": values(argv, "--model")[0], "raw_output": raw,
                    "meta": {"returncode": 0, "run_status": "ok"}}
        return 0, json.dumps(envelope), ""

    def wait(argv, puls_datei, **kwargs):
        with adapter_lock:
            return wait_inner(argv, puls_datei, **kwargs)

    monkeypatch.setattr(gc.adapter_puls, "warte_beobachtet", wait)

    def runner(argv, **kwargs):
        if argv[0] == "git":
            return original_run(argv, **kwargs)
        if argv[0] == "fixture-opencode":
            assert argv[1:] == ["--version"]
            return types.SimpleNamespace(returncode=0, stdout=version + "\n", stderr="")
        assert str(kontra.GEGENCHECK_PATH) in argv, argv
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = gc.main(argv[2:])
        if "stderr" in kwargs and kwargs["stderr"] is None:
            sys.stderr.write(err.getvalue())  # Wie der reale geerbte stderr-Kanal.
        return types.SimpleNamespace(returncode=code, stdout=out.getvalue(), stderr=err.getvalue())

    monkeypatch.setattr(kontra.subprocess, "run", runner)

    # W-TESTGATE-LASTSICHT-1 R2: die OpenCode-Versionsprobe im Adapter startet
    # ueber die Popen-Startnaht (lastsicht.run). Nur dieser Fixture-Aufruf wird
    # beantwortet; jeder andere Start (Git) laeuft ueber das echte Popen.
    original_popen = kontra.subprocess.Popen

    class VersionProzess:
        def __init__(self, argv):
            self.args = argv
            self.returncode = None

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def communicate(self, input=None, timeout=None):
            self.returncode = 0
            return version + "\n", ""

        def poll(self):
            return self.returncode

        def kill(self):
            pass

    def popen(argv, *args, **kwargs):
        if argv[0] == "fixture-opencode":
            assert list(argv[1:]) == ["--version"], argv
            return VersionProzess(list(argv))
        return original_popen(argv, *args, **kwargs)

    monkeypatch.setattr(kontra.subprocess, "Popen", popen)
    return runner, seen, spawned


@pytest.mark.parametrize("version,belegt", [("1.19.6", True), ("1.19.7", False), ("1.19.0", False),
                                            ("1.19.9", False), ("1.20.0", False)])
def test_3120_treue_version_bericht_bis_modellgrenze(monkeypatch, tmp_path, version, belegt):
    import cli_adapter as ca
    if belegt:
        # Beispiel 7 gegen die ECHTE Konstante (E6, 2026-11-30): 1.19.6 steht
        # belegt drin -> opencode wird gewählt, keine Warnung. Kein monkeypatch.
        assert version in ca.OPENCODE_BELEGTE_LESEGRENZEN
    _, seen, spawned = _papier_motor_naht(monkeypatch, tmp_path, version)
    konzept, plan = _treue_docs(tmp_path)
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = kontra.main(["treue", "--native", "claude", "--plan-doc", str(konzept),
                            "--plan-doc", str(plan), "--pruefer-override",
                            "0=opencode:openai/gpt-6.1-sol", "--pruefer-override",
                            "1=opencode:opencode-go/deepseek-v4.1-flash"])
    assert code == 0, err.getvalue()
    assert len(seen) == 2 and len(spawned) == 2
    pruefer = [p for p in json.loads(out.getvalue())["pruefer"] if p["cli"] == "opencode"]
    assert len(pruefer) == 2
    assert all(("lese_grenze_warnung" in p) is not belegt for p in pruefer)
    assert ("Lese-Grenze unbelegt" in err.getvalue()) is not belegt
    if not belegt:
        assert all(version in p["lese_grenze_warnung"] for p in pruefer)


@pytest.mark.parametrize("fremd", [[], ["C:/fixture/D.md"]])
def test_3120_treue_fremd_gelesen_laut(monkeypatch, tmp_path, fremd):
    finding = _finding("openai/gpt-6.1-sol")
    finding["lese_nachweis"] = {"fremd_gelesen": fremd}
    code, _, report, err, _ = _treue_lauf(
        monkeypatch, tmp_path, _treue_docs(tmp_path),
        report=_report(_finding("claude-sonnet-5-5", cli="claude"), finding))
    assert code == 0
    assert report["pruefer"][1]["lese_nachweis"]["fremd_gelesen"] == fremd
    assert ("hat fremde Dateien gelesen" in err) is bool(fremd)
    if fremd:
        assert "WARNUNG" in err and fremd[0] in err


@pytest.mark.parametrize("ersatz,vo", [(False, False), (False, True), (True, False), (True, True)])
@pytest.mark.parametrize("zeilenende", ["\n", "\r\n", "\r"], ids=["LF", "CRLF", "CR"])
def test_treue_public_motor_job_materialerhalt(monkeypatch, tmp_path, ersatz, vo, zeilenende):
    """Beide echten Parser bis zum Adapter-/nativen Prozessrand; keine Liveprobe."""
    vorlage_lf = kontra.TREUE_SCHABLONE_PATH.read_text(encoding="utf-8")
    erwartet = kontra.treue_vorlage_bloecke(vorlage_lf)
    assert [hashlib.sha256(erwartet[k].encode("utf-8")).hexdigest() for k in (
        kontra.TREUE_MARKER_GEMESSEN, kontra.TREUE_MARKER_KEINS,
        kontra.TREUE_MARKER_VERSUCHSOBJEKT,
    )] == [
        _GEMESSEN_SHA256,
        "1ce0336c196d64c6f5f005c25cc1e40cf0c3a1e75d2ec1a08136d289f2e678b2",
        "205e76ff8092c656cdccb75b66090788d3cc675fa3d3f43f00b2cf2265d413ad",
    ]
    vorlage = tmp_path / "treue_vorlage.md"
    vorlage_bytes = vorlage_lf.replace("\n", zeilenende).encode("utf-8")
    vorlage.write_bytes(vorlage_bytes)
    monkeypatch.setattr(kontra, "TREUE_SCHABLONE_PATH", vorlage)
    echt = kontra.treue_vorlage_bloecke
    payloads = []

    def marker_spion(text):
        bloecke = echt(text)
        payloads.append(bloecke)
        return bloecke

    monkeypatch.setattr(kontra, "treue_vorlage_bloecke", marker_spion)
    _runner, seen, spawned = _papier_motor_naht(monkeypatch, tmp_path)
    wert = "SYS-VO-01" if vo else "keins"
    konzept, plan = _treue_docs(tmp_path, vo_konzept=wert, vo_plan=wert)
    plan.write_bytes(("# BAUPLAN\r\n" + _TREUE_KURZ.replace("\n", "\r\n") + _ziel_karte(wert).replace("\n", "\r\n") +
                      "**Von Hans abgenommen am 2026-10-09**\r\n"
                      "- **Z1 — Zusage:** Originalwortlaut.\r\n"
                      "## Wellen\r\nVOLLSTAENDIGER_PLAN_71\r\n").encode("utf-8"))
    vo_pfad = tmp_path / f"{_REL_VORHABEN}/bau-system/1500-t/KONZEPT_SYS-VO-01.md"
    if vo:
        vo_pfad.parent.mkdir(parents=True)
        vo_pfad.write_bytes(b"# KONZEPT VO\r\nVOLLSTAENDIGES_VO_73\r\n")
    originals = {p: p.read_bytes() for p in ([plan] if ersatz else [konzept, plan])}
    if vo:
        originals[vo_pfad] = vo_pfad.read_bytes()
    args = ["treue", "--native", "claude", "--plan-doc", "keins" if ersatz else str(konzept),
            "--plan-doc", str(plan), "--pruefer-override", "0=claude:claude-sonnet-5-6",
            "--set-id", "ticket-9002", "--welle-id", "TEST-material", "--out", str(tmp_path / "request.md")]
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = kontra.main(args)
    assert code == 0, err.getvalue()
    assert payloads == [erwartet]
    assert vorlage.read_bytes() == vorlage_bytes
    report = json.loads(out.getvalue())
    assert len(seen) == 2 and len(spawned) == 1
    assert seen[0]["papers"] == seen[1]["papers"]
    assert seen[0]["bytes"] == seen[1]["bytes"]
    assert [f["sha256"] for f in report["papier_fassungen"]] == [
        hashlib.sha256(data).hexdigest() for data in seen[0]["bytes"]]
    for pfad, daten in originals.items():
        assert all(any(daten in material for material in entry["bytes"]) for entry in seen)
        assert pfad.read_bytes() == daten
    assert report["geprueft_von"] == "2 von 2"  # Claude-Antwortfixture, kein Live-GO.
    assert len(report["papier_fassungen"]) == 2
    assert report["pruefer"][1]["lese_nachweis"]["status"] == "nicht_belegt"
    if not ersatz and not vo:
        assert set(seen[0]["bytes"]) == set(originals.values())
        assert {Path(f["original_pfad"]) for f in report["papier_fassungen"]} == set(originals)
    else:
        carrier = seen[0]["bytes"][0]
        for pfad in originals:
            if pfad == plan and not ersatz:
                continue
            assert str(pfad).encode("utf-8") in carrier
            assert hashlib.sha256(originals[pfad]).hexdigest().encode("ascii") in carrier
        herkunft = report["papier_fassungen"][0]["quellen"]
        erwartet = {p: data for p, data in originals.items() if ersatz or p != plan}
        assert {Path(q["original_pfad"]): q["sha256"] for q in herkunft} == {
            p: hashlib.sha256(data).hexdigest() for p, data in erwartet.items()}
        assert all(q["rolle"] for q in herkunft)
        if ersatz:
            assert "kein unabhängiges Konzept" in report["grundlage_vermerk"]
            # W4 E2: Soll = Funktionsausgabe ueber denselben Leseweg wie der Produktiv-Weg
            # (Zeilenend-Normalisierung in _lese_papier), nicht aus rohen Plan-Bytes.
            assert kontra.treue_ersatzgrundlage(kontra._lese_papier(plan, "Plan")[1]).encode("utf-8") in carrier
    assert all(not p.exists() for p in seen[0]["papers"])
    assert not list((tmp_path / "_runtime").glob("treue_grundlage_*"))


@pytest.mark.parametrize("ersatz", [False, True], ids=["Konzept", "F3"])
def test_treue_quellwechsel_nach_feldvalidierung_vor_raw_zweitread(monkeypatch, tmp_path, ersatz):
    """A ist validiert; B darf weder Carrier noch VO-/F3-Grundlage nachliefern."""
    _runner, seen, spawned = _papier_motor_naht(monkeypatch, tmp_path)
    konzept, plan = _treue_docs(tmp_path, vo_konzept="SYS-VO-01", vo_plan="SYS-VO-01")
    plan.write_text("# BAUPLAN\n" + _TREUE_KURZ + _ziel_karte("SYS-VO-01") +
                    "**Von Hans abgenommen am 2026-10-09**\n"
                    "- **Z1 — Zusage:** ORIGINAL_A.\n## Wellen\nPlan A.\n", encoding="utf-8")
    vo = tmp_path / f"{_REL_VORHABEN}/bau-system/1500-t/KONZEPT_SYS-VO-01.md"
    vo.parent.mkdir(parents=True)
    vo.write_text("# KONZEPT VO\nVO_A\n", encoding="utf-8")
    quelle = plan if ersatz else konzept
    original = quelle.read_bytes()
    validieren = kontra.teile_treue_eingabe
    validiert = []

    def wechseln(dokumente, hauptplan=None):
        result = validieren(dokumente, hauptplan)
        assert quelle.read_bytes() == original
        validiert.append(result)
        quelle.write_bytes(original.replace(b"SYS-VO-01", b"keins").replace(b"Z1", b"Z9") +
                           b"\nNEUER_STOFF_B\n")
        return result

    monkeypatch.setattr(kontra, "teile_treue_eingabe", wechseln)
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = kontra.main(["treue", "--native", "claude", "--plan-doc",
                            "keins" if ersatz else str(konzept), "--plan-doc", str(plan),
                            "--out", str(tmp_path / "request.md")])
    assert len(validiert) == 1 and quelle.read_bytes() != original
    assert code == 1 and out.getvalue() == ""
    assert "Papier-Fassung änderte sich vor der Übergabe" in err.getvalue()
    assert str(quelle) in err.getvalue()
    assert seen == [] and spawned == []
    assert not list((tmp_path / "_runtime").glob("treue_grundlage_*"))


def test_kontra_drei_papiere_public_motor_ohne_volltext(monkeypatch, tmp_path):
    _runner, seen, spawned = _papier_motor_naht(monkeypatch, tmp_path)
    papers = []
    args = ["run", "--native", "claude", "--out", str(tmp_path / "request.md")]
    for i in range(3):
        p = tmp_path / ("papier%d.md" % i)
        p.write_text("# Fachpapier\nVOLLSTAENDIGER_STOFF_%d\n" % i, encoding="utf-8")
        papers.append(p)
        args += ["--plan-doc", str(p)]
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        assert kontra.main(args) == 0
    assert len(seen) == 2 and spawned == []
    assert all(len(e["papers"]) == 3 for e in seen)
    assert all(set(e["bytes"]) == {p.read_bytes() for p in papers} for e in seen)
    assert len(json.loads(out.getvalue())["gegencheck"]["papier_fassungen"]) == 3


def test_smoke_bestehender_bau_verweis_quittung():
    """Vorhandener D6 fährt build.main, niemals einen Anbieter-/Live-Smoke."""
    import adapter_smoke
    result = adapter_smoke._step_bau_verweis()
    assert result.status == "PASS" and result.exit_code == 0, result.detail
    assert adapter_smoke.print_table([result], "D6 — gemockte Prozessgrenze, kein Livebeleg") == 0


@pytest.mark.parametrize("verlust", [False, True])
def test_treue_vo_fassung_ersatz_und_verlust_public(monkeypatch, tmp_path, verlust):
    """VO-Träger übersteht Originaländerung; Ersatz liest nie neue Originale."""
    import gegencheck as gc
    import threading

    _runner, seen, _spawned = _papier_motor_naht(monkeypatch, tmp_path)
    konzept, plan = _treue_docs(tmp_path, vo_konzept="SYS-VO-01", vo_plan="SYS-VO-01")
    vo = tmp_path / f"{_REL_VORHABEN}/bau-system/1500-t/KONZEPT_SYS-VO-01.md"
    vo.parent.mkdir(parents=True)
    vo.write_text("# KONZEPT VO\nUnverzichtbarer VO-Stoff.\n", encoding="utf-8")
    originals = [p.read_bytes() for p in (konzept, plan, vo)]
    real_wait = gc.adapter_puls.warte_beobachtet
    lock = threading.Lock()

    def wait(argv, puls_datei, **kwargs):
        with lock:
            result = real_wait(argv, puls_datei, **kwargs)
            if len(seen) == 1:
                for p in (konzept, plan, vo):
                    p.write_text("# Neue Originalfassung darf nicht nachrücken\n", encoding="utf-8")
            if verlust and len(seen) == 2:
                seen[0]["papers"][0].unlink()
            model = argv[argv.index("--model") + 1]
            if model == "claude-sonnet-5-6":
                return 1, json.dumps({"cli": "claude", "model": model, "raw_output": "",
                    "meta": {"returncode": 1, "run_status": "run_error", "strukturierter_fehler": True,
                             "strukturierter_fehler_art": "provider", "strukturierter_fehler_text":
                             "Your plan does not yet include access to this model"}}), ""
            return result

    monkeypatch.setattr(gc.adapter_puls, "warte_beobachtet", wait)
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = kontra.main(["treue", "--native", "claude", "--plan-doc", str(konzept),
                            "--plan-doc", str(plan), "--pruefer-override", "0=claude:claude-sonnet-5-6",
                            "--out", str(tmp_path / "request.md")])
    if verlust:
        assert code == 1 and len(seen) == 2
        assert "Fassung" in err.getvalue()
    else:
        report = json.loads(out.getvalue())
        assert code == 0 and len(seen) == 3, err.getvalue()
        assert report["eingesprungen"]
        assert all(entry["papers"] == seen[0]["papers"] for entry in seen)
        assert all(entry["bytes"] == seen[0]["bytes"] for entry in seen)
        assert all(any(data in b for b in seen[0]["bytes"]) for data in originals)


@pytest.mark.parametrize("fehler", ["fehlendes_vo", "widerspruch", "f3_nicht_abgenommen", "quelle_geaendert", "traeger_verloren", "secretname"])
def test_treue_materialfehler_public_vor_motor(monkeypatch, tmp_path, fehler):
    """Keine Quelle wegschneiden und kein Childstart bei ungültigem Material."""
    _runner, seen, spawned = _papier_motor_naht(monkeypatch, tmp_path)
    konzept, plan = _treue_docs(tmp_path, vo_konzept="SYS-VO-01", vo_plan="SYS-VO-01")
    args = ["treue", "--native", "claude", "--plan-doc", str(konzept), "--plan-doc", str(plan),
            "--out", str(tmp_path / "request.md")]
    erwartet = "Konzept des Versuchsobjekts fehlt"
    code_erwartet = 1
    if fehler == "widerspruch":
        plan.write_text(plan.read_text(encoding="utf-8").replace("SYS-VO-01", "keins"), encoding="utf-8")
        erwartet = "Versuchsobjekt weicht ab"
    elif fehler == "f3_nicht_abgenommen":
        args[args.index(str(konzept))] = "keins"
        erwartet = "nicht von Hans abgenommen"
    elif fehler in ("quelle_geaendert", "traeger_verloren"):
        vo = tmp_path / f"{_REL_VORHABEN}/bau-system/1500-t/KONZEPT_SYS-VO-01.md"
        vo.parent.mkdir(parents=True)
        vo.write_text("# KONZEPT VO\nOriginalstoff\n", encoding="utf-8")
        if fehler == "quelle_geaendert":
            echt = kontra.schreibe_promptdateien

            def wechseln(*a, **kw):
                result = echt(*a, **kw)
                vo.write_text("# Geändert vor Motorstart\n", encoding="utf-8")
                return result

            monkeypatch.setattr(kontra, "schreibe_promptdateien", wechseln)
            erwartet = "Papier-Fassung änderte sich"
        else:
            def verlieren(argv, **kwargs):
                if str(kontra.GEGENCHECK_PATH) in argv:
                    traeger = Path(argv[argv.index("--papier-datei") + 1])
                    assert traeger.is_file() and "TREUE_GRUNDLAGE" in traeger.name
                    traeger.unlink()
                return _runner(argv, **kwargs)

            monkeypatch.setattr(kontra.subprocess, "run", verlieren)
            erwartet = "Papier-Fassung"
    elif fehler == "secretname":
        args[args.index(str(konzept))] = str(tmp_path / ".env")
        # Die Datei existiert absichtlich nicht: der Name muss vor dem Read sperren.
        erwartet = "Gesperrter Papierpfad"
        code_erwartet = 3
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        assert kontra.main(args) == code_erwartet
    assert erwartet in err.getvalue()
    assert seen == [] and spawned == []
    assert not list((tmp_path / "_runtime").glob("treue_grundlage_*"))


def test_treue_motor_befehl_traegt_treue_und_keinen_platz_0(monkeypatch, tmp_path):
    konzept, plan = _treue_docs(tmp_path)
    _c, befehle, _a, _e, _p = _treue_lauf(monkeypatch, tmp_path, [konzept, plan])
    befehl = befehle[0]
    assert befehl[befehl.index("--pruef-art") + 1] == "treue"
    bloecke = kontra.treue_vorlage_bloecke(kontra.TREUE_SCHABLONE_PATH.read_text(encoding="utf-8"))
    assert befehl[befehl.index("--vorlage-fassung") + 1] == kontra.prompt_fassung(
        kontra.baue_treue_prompt(bloecke, "{konzept}", "{bauplan}"))
    assert "--pruefer-override" not in befehl
    # Ein ausdruecklicher Aufrufer-Override wird unveraendert durchgereicht.
    _c, befehle, _a, _e, _p = _treue_lauf(monkeypatch, tmp_path, [konzept, plan],
                                          override=["0=opencode:openai/gpt-6.1-sol"])
    befehl = befehle[0]
    assert befehl.count("--pruefer-override") == 1
    assert befehl[befehl.index("--pruefer-override") + 1] == "0=opencode:openai/gpt-6.1-sol"


def test_treue_exit_vertrag(monkeypatch, tmp_path):
    """0 = zwei auswertbar (auch bei Verdikt None und NO-GO, auch bei Motor-Exit
    4/2) · 2 = genau eine (Vermerk) · 1 = keine · 3 = Geheimnis-Riegel."""
    konzept, plan = _treue_docs(tmp_path)
    docs = [konzept, plan]
    zwei = _report(_finding("claude-sonnet-5-5", cli="claude", verdict=None),
                   _finding("openai/gpt-6.1-sol", verdict="NO-GO"))
    for motor_rc in (0, 2, 4):
        code, _b, ausgabe, _e, _p = _treue_lauf(monkeypatch, tmp_path, docs,
                                                report=zwei, rc=motor_rc)
        assert code == 0, motor_rc
        assert ausgabe["geprueft_von"] == "2 von 2" and ausgabe["vermerk"] is None
    eine = _report(_finding("claude-sonnet-5-5", cli="claude"),
                   _finding("openai/gpt-6.1-sol", run_status="empty", raw=""))
    code, _b, ausgabe, err, _p = _treue_lauf(monkeypatch, tmp_path, docs, report=eine, rc=1)
    assert code == 2
    assert ausgabe["geprueft_von"] == "1 von 2" and "1 von 2" in ausgabe["vermerk"]
    assert "geprüft von 1 von 2" in err
    keine = _report(_finding("claude-sonnet-5-5", cli="claude", run_status="run_error"),
                    _finding("openai/gpt-6.1-sol", raw="   "))
    code, _b, ausgabe, _e, _p = _treue_lauf(monkeypatch, tmp_path, docs, report=keine, rc=1)
    assert code == 1 and ausgabe["geprueft_von"] == "0 von 2"
    code, _b, _a, _e, _p = _treue_lauf(monkeypatch, tmp_path, docs, report=zwei, rc=3)
    assert code == 3
    code, _b, _a, _e, _p = _treue_lauf(monkeypatch, tmp_path, docs, rc=3, stdout="")
    assert code == 3
    code, _b, ausgabe, err, _p = _treue_lauf(monkeypatch, tmp_path, docs, rc=1, stdout="")
    assert code == 1 and ausgabe is None and "keinen lesbaren Befund" in err, err


def test_treue_ausgabe_vollstaendig_und_kuerzung_sichtbar(monkeypatch, tmp_path):
    konzept, plan = _treue_docs(tmp_path)
    lang = "x" * 50 + "\n"
    report = _report(_finding("claude-sonnet-5-5", cli="claude", raw=lang, truncated=True),
                     _finding("openai/gpt-6.1-sol", raw=lang))
    report["wechsel_historie"] = [{"slot": 0, "ersetzt": {"cli": "claude", "model": "a"},
                                   "ersatz": {"cli": "claude", "model": "b"}, "grund": "g"}]
    code, _b, ausgabe, err, _p = _treue_lauf(monkeypatch, tmp_path, [konzept, plan], report=report)
    assert code == 0
    assert [p["raw_output"] for p in ausgabe["pruefer"]] == [lang, lang]
    assert ausgabe["pruefer"][0]["raw_output_truncated"] is True
    assert "gekürzt" in err, err
    assert ausgabe["eingesprungen"] == report["wechsel_historie"]
    assert ausgabe["blind_arbeitsordner"] == "C:/tmp/ks_treue_x"
    assert ausgabe["pruefer"][1]["verdikt_motor_nur_anzeige"] is None


# --- Nachbau 1 (Audit-Fund B2): Adapter-Ende „unbekanntes Ereignis" --------- #
_N1_ANTWORT = ("| Aussage | Konzept-Zitat | Urteil |\n|---|---|---|\n"
               "| A1 | „x“ (Z. 3) | Lücke |\n\nLückenliste\n- A1\n\n"
               "Bestätigung fehlt: keine\n")


def _adapter_ende(model="claude-sonnet-5-5", cli="claude", raw=_N1_ANTWORT,
                  grund="claude_unbekanntes_ereignis", returncode=0, **felder):
    """Befund, wie der Motor ihn fuer dieses Adapter-Ende liefert (Adapter-Exit
    1, `run_error`, Rohtext erhalten)."""
    f = {"cli": cli, "model": model, "run_status": "run_error",
         "adapter_exit": 1, "adapter_status": "Lauf-/IO-Fehler",
         "returncode": returncode, "raw_output": raw, "verdict": None,
         "raw_output_truncated": False, "abbruch_grund": grund,
         "strukturierter_fehler": False}
    f.update(felder)
    return f


def test_treue_adapter_ende_mit_vollstaendiger_antwort_zaehlt(monkeypatch, tmp_path):
    """Plan :426/:1103/:1130: Adapter-Ende `claude_unbekanntes_ereignis` mit
    vollstaendigem Rohtext ist kein Ausfall — Exit 0 („2 von 2"), der Fall steht
    im Report und auf stderr (Platz, Adapter-Ende, Rohtext-Laenge)."""
    konzept, plan = _treue_docs(tmp_path)
    report = _report(_adapter_ende(), _finding("openai/gpt-6.1-sol"))
    code, _b, ausgabe, err, _p = _treue_lauf(monkeypatch, tmp_path, [konzept, plan],
                                             report=report, rc=1)
    assert code == 0, err
    assert ausgabe["geprueft_von"] == "2 von 2" and ausgabe["vermerk"] is None
    p0, p1 = ausgabe["pruefer"]
    assert p0["platz"] == 0 and p0["auswertbar"] is True
    assert p0["adapter_ende_mit_antwort"] is True
    assert p0["abbruch_grund"] == "claude_unbekanntes_ereignis"
    assert p0["run_status"] == "run_error"
    assert p0["rohtext_zeichen"] == len(_N1_ANTWORT) and p0["raw_output"] == _N1_ANTWORT
    assert p1["adapter_ende_mit_antwort"] is False and p1["auswertbar"] is True
    assert "Platz 0" in err and "claude_unbekanntes_ereignis" in err, err
    assert ("%d Zeichen" % len(_N1_ANTWORT)) in err and "kein Ausfall" in err, err


def test_treue_adapter_ende_bleibt_ausfall_bei_anderem_fehlgrund(monkeypatch, tmp_path):
    """Eng gefasst: leerer Rohtext, fehlende Befund-Form, anderer Abbruch-Grund,
    Modell-Rueckgabewert != 0 oder ein getyptes Fehlerereignis bleiben Ausfall —
    Exit 2 („1 von 2"), und stderr nennt den Platz."""
    konzept, plan = _treue_docs(tmp_path)
    faelle = [
        _adapter_ende(raw=""),
        _adapter_ende(raw="Ich beginne mit der Ableitung der"),
        _adapter_ende(raw="| a | b |\n|---|---|\n| 1 | 2 |\n"),
        _adapter_ende(grund="kontingent_erschoepft"),
        _adapter_ende(grund="notbremse"),
        _adapter_ende(grund="claude_result_is_error"),
        _adapter_ende(grund=None),
        _adapter_ende(returncode=1),
        _adapter_ende(returncode=None),
        _adapter_ende(strukturierter_fehler=True),
        _adapter_ende(run_status="abgebrochen"),
    ]
    for fall in faelle:
        assert kontra.ist_auswertbar(fall) is False, fall
        code, _b, ausgabe, err, _p = _treue_lauf(
            monkeypatch, tmp_path, [konzept, plan],
            report=_report(fall, _finding("openai/gpt-6.1-sol")), rc=1)
        assert code == 2, (fall, err)
        assert ausgabe["geprueft_von"] == "1 von 2"
        assert ausgabe["pruefer"][0]["adapter_ende_mit_antwort"] is False
    # Sichtbar auch im Nein-Fall mit diesem Etikett (kein stilles Durchfallen).
    _c, _b, _a, err, _p = _treue_lauf(
        monkeypatch, tmp_path, [konzept, plan],
        report=_report(_adapter_ende(raw=""), _finding("openai/gpt-6.1-sol")), rc=1)
    assert "Platz 0" in err and "bleibt Ausfall" in err, err


def test_treue_befund_form_an_den_gemessenen_antworten():
    """Form-Erkennung gegen die neun gemessenen W5a-2-Antworten (git-ignoriert;
    fehlen sie, entfaellt der Abgleich — der Logik-Teil laeuft immer)."""
    assert kontra.hat_treue_befund_form(_N1_ANTWORT) is True
    assert kontra.hat_treue_befund_form("Lückenliste\n- A1\n") is False
    assert kontra.hat_treue_befund_form("| a | b |\n") is False
    assert kontra.hat_treue_befund_form(None) is False
    ordner = kontra.REPO_ROOT / "_runtime" / "W-ZIELFADEN-W5A-2" / "out"
    for datei in sorted(ordner.glob("*_F_r*.json")):
        roh = json.loads(datei.read_text(encoding="utf-8")).get("raw_output")
        assert kontra.hat_treue_befund_form(roh) is True, datei.name


# =========================================================================== #
# SYS-KONTRA-01 — Auswertung der Kontra-Antworten (W-KONTRA-AUSWERTUNG-1).
# Geprueft wird ueber die oeffentliche Funktion `zaehle_auswertbare_befunde`
# (bestandteil B1/B2/B3 und Abnahme 4 des Bauplans). T1-T3 sind die festen
# Texte aus Bauplan §8 — wörtliche Anfaenge echter Antworten, hier als Text
# hinterlegt (keine Laufzeit-Datei eines fremden Sets noetig).
# =========================================================================== #
_T1 = (
    "Ich prüfe die Kernbehauptungen am Code.## KONTRA-BEFUND\n"
    "\n"
    "Blindheit im Prüf-Motor nur für die Prüf-Art `treue` (Arbeitsordner "
    "außerhalb jedes Git-Baums, blinde Rollen-Kopie, `--workspace-root`/"
    "`--control-root`, bei Claude `--claude-werkzeuge \"\"`) → behalten — "
    "Der Motor kennt heute keinen dieser Schalter (`scripts/gegencheck.py`: "
    "0 Treffer für `workspace-root|control-root|claude-werkzeuge`). Die "
    "Prüf-Art ist nur ein Kennzeichen (`scripts/gegencheck.py:1646-1647`). "
    "Die Rolle lässt die Shell offen und Claude läuft ohne Riegel "
    "(`:1680-1686`). Alle drei Messungen, auf denen die Schwelle 4 steht, "
    "waren blind (W2c, W5a, W5a-2; Fundorte im Bauplan). Ohne den Bauteil "
    "läuft der Treue-Prüfer in einer Arbeitsweise, für die es keinen "
    "Messwert gibt. Das ist ein belegter Mangel, kein erdachter.\n"
)

_T2 = (
    "## KONTRA-BEFUND\n"
    "\n"
    "Blindheit im Prüf-Motor nur für `treue` → behalten — Belegt ist die "
    "Abweichung zwischen Mess-Aufruf und Motor, nicht ein Schaden durch "
    "sehende Prüfer: Das Mess-Skript setzt isolierte Wurzeln, eine "
    "werkzeuglose Rolle und Claudes Werkzeug-Schalter "
    "(`plan/_runtime/W-ZIELFADEN-W5A-2/run_w5a2.py:111-142`, `:269-283`), "
    "während der Motor nur die Prüf-Art weiterreicht und die gewöhnliche "
    "Prüfer-Rolle verwendet (`scripts/gegencheck.py:1646-1647`, `:1680-1686`); "
    "die vorhandenen Adapter-Fähigkeiten ersetzen diese fehlende Verdrahtung "
    "nicht, beim Streichen entfiele die gemessene Arbeitsweise im vorgesehenen "
    "Motor-Pfad, und der Bauteil stellt genau diese Aufrufbedingungen wieder "
    "her, ohne damit bereits das Bestehen der Motor-Abnahme zu beweisen.\n"
)

_T3 = (
    "I'll verify the plan's claims against the actual code. Let me start "
    "reading the key files.## KONTRA-BEFUND\n"
    "\n"
    "Geprüft wurden die fünf Bau-Bestandteile B1–B5 des vorgelegten Plans "
    "gegen den echten Bestand (Stand Zweig "
    "`ticket/9003-kontra-auswertung`, Messung reproduziert am "
    "2026-10-05).\n"
    "\n"
    "B1 Kopf-Erkennung → behalten — Das Problem ist belegt eingetreten: der "
    "reale Lauf `e35d18b689a9` beginnt wörtlich mit `Ich prüfe die "
    "Kernbehauptungen am Code.## KONTRA-BEFUND`, und die Reparatur hebt die "
    "Zahl von 137 auf 163 "
    "(`plan/_runtime/W-ZIELFADEN-PLAN-10/"
    "kontra_lauf_f11.log`; "
    "`plan/_runtime/W-KONTRA-AUSWERTUNG-PLAN-1_messung.out`).\n"
)


def _bericht_mit(*rohtexte):
    """Minimal-Objekt wie `kontra.py run` es zaehlt: ok-Prüfer mit Rohtext."""
    return {"findings": [
        {"run_status": "ok", "raw_output": text} for text in rohtexte
    ]}


def test_auswertung_b1_verklebter_kopf():
    text = ("Ich prüfe die Kernbehauptungen am Code.## KONTRA-BEFUND\n\n"
            "Bauteil A → behalten — Beleg a.py:1")
    assert kontra.zaehle_auswertbare_befunde(_bericht_mit(text)) == 1


def test_auswertung_b2_urteil_am_pfeil():
    text = ("## KONTRA-BEFUND\n"
            "Blindheit → behalten — ersatzloses Streichen bricht den Test (a.py:1)")
    assert kontra.zaehle_auswertbare_befunde(_bericht_mit(text)) == 1


def test_auswertung_b3_hervorgehobenes_urteil():
    text = ("## KONTRA-BEFUND\n"
            "- a · Aufruf-Marker → **behalten** — Der Sonde-Fall betraf LangStack (a.py:1)")
    assert kontra.zaehle_auswertbare_befunde(_bericht_mit(text)) == 1


def test_auswertung_feste_texte_t1_t2_t3():
    for text in (_T1, _T2, _T3):
        assert kontra.zaehle_auswertbare_befunde(_bericht_mit(text)) == 1, text


def test_abnahme4_zwei_pruefer_mit_t1_und_t2():
    """Abnahme 4: T1 und T2 als Antworten zweier Prüfer ergeben 2, nicht 0."""
    assert kontra.zaehle_auswertbare_befunde(_bericht_mit(_T1, _T2)) == 2


if __name__ == "__main__":
    sys.exit(
        "Dieser Pruefstand laeuft NICHT ohne pytest: zwei Tests nehmen die "
        "Fixtures monkeypatch/tmp_path.\nAufruf: "
        "python -m pytest tests/test_kontra.py"
    )

# #1195 (Hans-Go 2026-11-04): Treue-Sondertests (eigene Freigabe treue, Platz 0, Opus-Tausch) entfernt; Abmeldung im Commit-Trailer Test-entfernt.


# Ersetzt (Ticket #1245, E4): `test_kontra_prompt_traegt_pflichtfrage_schmalster_weg`; dieser Test prüft die zweiseitige Pflichtfrage „angemessener Weg“ im Kontra-Prompt.
def test_kontra_prompt_traegt_pflichtfrage_angemessener_weg():
    """#3477: echter Erzeuger baue_prompt, auch bei eigenem Suchauftrag."""
    schablone = "Rolle\n\nSuchauftrag: {{SUCHAUFTRAG}}\n"
    for auftrag in (None, "eigener Suchauftrag"):
        prompt = kontra.baue_prompt(schablone, [("p.md", "x")], auftrag)
        block = prompt.split("## Pflichtfrage: angemessener Weg", 1)[1].split("\n\n---", 1)[0]
        prompt = " ".join(block.split())
        for wort in ("angemessen", "zu viel", "zu knapp",
                     "Bauweisen, die Auftrag oder Router selbst vorgeben",
                     "Vorhandenes ohne Grund neu gebaut", "benanntem angemesseneren Weg",
                     "Weniger ist kein Ziel und nicht besser", "Kontra darf nur wegnehmen",
                     "„zu knapp“ prüfen Treue",
                     "Bauteil -> streichen", "kein Angriff"):
            assert wort in prompt, wort
        assert "schmalste" not in prompt
    echt = kontra.SCHABLONE_PATH.read_text(encoding="utf-8")
    assert kontra.PFLICHTFRAGE_ANGEMESSENER_WEG in kontra.baue_prompt(echt, [("p.md", "x")])


def test_kontra_prompt_erklaert_ausnahme_in_vorlage_und_pflichtfrage():
    schablone = kontra.SCHABLONE_PATH.read_text(encoding="utf-8")
    prompt = kontra.baue_prompt(schablone, [("p.md", "x")])
    vorlage, pflichtfrage = prompt.split("## Pflichtfrage: angemessener Weg", 1)
    assert "Ausnahme: Ein Angriff „breiter als nötig“" in vorlage
    assert "auch, wenn ein konkret benannter schmalerer Weg ihn ersetzt" in vorlage
    assert "benannte Ausnahme zum Satz ‚Verbesserungsvorschlag ist kein Angriff‘" in pflichtfrage
    assert "der breitere Teil ist entbehrlich, weil der benannte angemessenere Weg ihn ersetzt" in pflichtfrage

def test_ort_plan_doc_und_konzept_kommen_aus_papier_root(monkeypatch, tmp_path):
    """Faengt: relative Plan-Papiere und die Konzept-Suche bleiben am Code-Baum (#3544)."""
    from _ort_hilfe import ohne_orte
    ohne_orte(monkeypatch)
    monkeypatch.setenv("KS_PAPIER_ROOT", str(tmp_path))
    rel = kontra.wurzeln.REL_VORHABEN + "/bau-system/1500-ort/BAUPLAN_ORT.md"
    plan = tmp_path / rel
    plan.parent.mkdir(parents=True)
    plan.write_text("# Plan\n", encoding="utf-8")
    konzept = plan.parent / "KONZEPT_SYS-ORT-3544.md"
    konzept.write_text("# Konzept\n", encoding="utf-8")
    assert kontra.finde_versuchsobjekt_konzept("SYS-ORT-3544", None) == konzept.resolve()
    gesehen = []

    def halt(docs, *_a, **_k):
        gesehen.append(docs)
        return "halt", []

    monkeypatch.setattr(kontra, "_docwacht_tor_sicher", halt)
    args = types.SimpleNamespace(plan_doc=[rel], suchauftrag=None, out=None, force=False)
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        rc = kontra.run(args)
    assert rc == 1, err.getvalue()
    assert gesehen == [[str(plan.resolve())]], err.getvalue()


def test_bauer_pflichtfrage_rechnerlast_zeit_neben_angemessener_weg():
    schablone = "Rolle\n\nSuchauftrag: {{SUCHAUFTRAG}}\n"
    for auftrag in (None, "eigener Suchauftrag"):
        prompt = kontra.baue_prompt(schablone, [("p.md", "x")], auftrag)
        assert kontra.PFLICHTFRAGE_RECHNERLAST_ZEIT in prompt
        assert prompt.index(kontra.PFLICHTFRAGE_ANGEMESSENER_WEG) < prompt.index(
            kontra.PFLICHTFRAGE_RECHNERLAST_ZEIT)
    echt = kontra.SCHABLONE_PATH.read_text(encoding="utf-8")
    assert kontra.PFLICHTFRAGE_RECHNERLAST_ZEIT in kontra.baue_prompt(echt, [("p.md", "x")])
    text = " ".join(kontra.PFLICHTFRAGE_RECHNERLAST_ZEIT.split())
    for wort in ("## Pflichtfrage: Rechnerlast und Zeit", "keine neue Messung",
                 "keine Grenzwert-Prüfung", "leichteren Weg konkret nennt",
                 "Ziel dabei gleich erreicht", "Bauteil -> streichen"):
        assert wort in text, wort
