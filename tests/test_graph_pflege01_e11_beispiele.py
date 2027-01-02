"""SYS-GRAPH-PFLEGE-01 E11: die drei abgenommenen Beispiele als Tests, VOR dem Bau.

Befund 84-t1443: `modell_wechsel` stieg in `eskalation_node` (VOR der Wahl) und
zaehlte damit auch dann, wenn die Wahl gar kein anderes Modell lieferte. Kuenftig
steigt der Zaehler erst in `build_node`, nach dem Lesen des Wahl-Berichts, nur bei
Art `modell` und nur, wenn das gezogene Paar vom ausgefallenen abweicht.

Beispiel 1: mit `--bau-ausschluss modell=claude:claude-sonnet-5-5` ist das gezogene
  Modell nicht Sonnet 5.5, und der echte Rotations-Vermerk bleibt unberuehrt
  (`KS_PRUEFER_ROTATION` auf eine Wegwerf-Datei). Gegen `scripts/build.py`, ohne
  Modell-Lauf (nur die Wahl-Funktion).
Beispiel 2: zieht die Wahl das ausgefallene Paar wieder oder findet sie keins, zaehlt
  `modell_wechsel` nicht (oder der Lauf endet benannt mit `BAU_KEIN_MODELL`), und der
  Zustand zeigt `modell_wechsel` gleich der Zahl echter Wechsel.
  (Heute rot: `eskalation_node` zaehlt vor der Wahl.)
Beispiel 3: ein echter Wechsel zaehlt weiter 1 und reisst `max_modell_wechsel=2`
  unveraendert beim dritten. (Heute gruen, muss gruen bleiben.)

Keine Modellaufrufe, kein Netz: nur die Prozessgrenze (subprocess.run) ist ersetzt
bzw. die Wahl-Funktion gegen eine eingehaengte Kandidatenliste gerufen. Die Tests
legen sich nicht auf Namen neuer Hilfsfunktionen fest, nur auf das Verhalten.
"""
import json
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build  # noqa: E402  (nur der Test importiert build, der Graph nicht)
import eskalation  # noqa: E402
import graph_prototype_w_graph2 as gp  # noqa: E402
import pruefer_rotation  # noqa: E402

SONNET = ("claude", "claude-sonnet-5-5")
ANDERES_PAAR = ("opencode", "rotation-modell")
START_PAAR = ("opencode", "start-modell")


# --------------------------------------------------------------------------- #
# Bausteine
# --------------------------------------------------------------------------- #
class _Fertig:
    def __init__(self, returncode, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


def _gezogen(cli, model):
    """Der Bericht, den build.py nach einer Wahl schreibt (Form aus dem Graph)."""
    return {gp.WAHL_BERICHT_FELD_WAHL: gp.WAHL_GEZOGEN,
            gp.WAHL_BERICHT_FELD_CLI: cli,
            gp.WAHL_BERICHT_FELD_MODEL: model}


def _kein_modell_frei():
    return {gp.WAHL_BERICHT_FELD_WAHL: eskalation.BAU_WAHL_KEIN_MODELL_FREI}


_GO_STDOUT = json.dumps({"native": "claude", "findings": [],
                         "exit_verdict": "GO"})


def _state(**over):
    st = {
        "welle_id": "TEST-e11-beispiele", "set_id": "ticket-9001",
        "build_cli": START_PAAR[0], "build_model": START_PAAR[1],
        "build_task_file": "task.md", "build_out_dir": "out",
        "build_returncode": None, "test_path": "tests/some_test.py",
        "test_returncode": None, "test_commit_sha": None, "native": "claude",
        "prompt_file": "prompt.md", "pruefen_returncode": None,
        "pruefen_verdict": None, "stufe": 0, "versuche_inhalt": 0,
        "versuche_infra": 0, "versuche_stale": 0, "versuche_kontingent": 0,
        "modell_wechsel": 0, "fingerprint_historie": [],
        "pruefer_override": [], "wechsel_vermerk": [], "effort_override": [],
        "bau_modell_override": None, "bau_cli_override": None,
        "bau_wahl_lage": None, "bau_wechsel_ausschluss": None,
        "pruefen_report": None, "eskalation_log": [], "abbruch_grund": None,
        "lauf_start_ts": None, "eskalation_aktiv": True, "letzte_quelle": "",
        "naechstes_ziel": "", "test_gate_ok": None, "test_output_tail": [],
        "main_root": None,
    }
    st.update(over)
    return st


@pytest.fixture(autouse=True)
def _lauf_umgebung(monkeypatch, tmp_path_factory):
    """Wegwerf-Hauptordner + Determinismus: kein git, keine echte Policy-Datei."""
    root = tmp_path_factory.mktemp("wegwurf-hauptordner-e11")
    monkeypatch.setattr(gp, "DEFAULT_MAIN_ROOT", str(root))
    monkeypatch.setattr(gp, "plan_wurzel", lambda state: root)
    monkeypatch.setattr(gp, "_current_head_sha", lambda cwd=None: "deadbeef")
    monkeypatch.setattr(gp, "_check_test_gate", lambda st: (True, ""))
    monkeypatch.setattr(gp.eskalation, "lade_policy",
                        lambda: gp.eskalation.DEFAULT_POLICY)
    return str(root)


def _lauf(bau):
    """subprocess.run-Ersatz. `bau`: Liste je Bau-Aufruf: dict(rc, stdout,
    bericht). Ist `bericht` gesetzt, schreibt die Attrappe ihn in die Datei, die
    der Aufruf per --wahl-bericht nennt (der build.py-Vertrag). Test und Pruefer
    liefern Gruen; erschoepfte Liste = gruener Bau."""
    aufrufe = {"bau": []}
    schritte = list(bau)

    def fake_run(cmd, capture_output=True, text=True, **_kw):
        teile = [str(c) for c in cmd]
        if str(gp.BUILD_SCRIPT) in teile:
            aufrufe["bau"].append(teile)
            schritt = schritte.pop(0) if schritte else {"rc": 0}
            bericht = schritt.get("bericht")
            if bericht is not None:
                pfad = teile[teile.index("--wahl-bericht") + 1]
                with open(pfad, "w", encoding="utf-8") as datei:
                    json.dump(bericht, datei)
            return _Fertig(schritt.get("rc", 0), schritt.get("stdout", ""))
        if str(gp.GEGENCHECK_SCRIPT) in teile:
            return _Fertig(0, _GO_STDOUT)
        return _Fertig(0, "")

    return aufrufe, fake_run


def _ausschluss_arg(teile):
    return teile[teile.index("--bau-ausschluss") + 1]


def _bau_wechsel_vorbereiten():
    """Zustand an der Schwelle zum Bau-Modellwechsel: zweiter identischer
    Bau-Fehlschlag. Der Fingerabdruck der ersten Runde steht schon in der
    Historie, die Leiter springt damit von der Denkstufe (Stufe 1) zum
    Modellwechsel (Stufe 2)."""
    st = _state(build_returncode=1, letzte_quelle="bau", stufe=1,
                versuche_inhalt=1)
    erster = gp.eskalation_node(st)
    assert erster["naechstes_ziel"] == "bauen" and not erster.get("abbruch_grund")
    st.update(erster)
    st["build_returncode"] = 1
    st["letzte_quelle"] = "bau"
    return st


def _eskalation_und_bau(st, schritt):
    """Eine Bau-Eskalation wie im Graph: `eskalation_node`, dann `build_node`
    (mit gefaelschter Prozessgrenze). Rueckgabe: Zustand nach beiden Knoten."""
    esk = gp.eskalation_node(st)
    st = dict(st)
    st.update(esk)
    assert st["naechstes_ziel"] == "bauen", esk
    assert not st.get("abbruch_grund"), st["abbruch_grund"]
    assert st["bau_wechsel_ausschluss"], \
        "die Eskalation hat keinen Bau-Modellwechsel angestossen"
    aufrufe, fake_run = _lauf([schritt])
    with patch.object(subprocess, "run", side_effect=fake_run):
        bau = gp.build_node(st)
    st.update(bau)
    return st, aufrufe


# --------------------------------------------------------------------------- #
# Beispiel 1 — build.py: Ausschluss wirkt, echter Rotations-Vermerk unberuehrt
# --------------------------------------------------------------------------- #
def _pool(*paare):
    """Kandidaten + Karte mit Bau-Freigabe; Basismodell = Modellname."""
    pool = [{"cli": c, "model": m, "rang_gesperrt": 0, "konto": "konto-%s" % m}
            for c, m in paare]
    karte = {(c, m): {"freigabe": frozenset({"bau"}), "basismodell": m}
             for c, m in paare}
    return pool, karte


def _echter_vermerk():
    """(Pfad, Zustand) des ECHTEN Rotations-Vermerks ohne die Umleitung. None,
    wenn das System kein %LOCALAPPDATA% kennt (dann gibt es keinen festen Ort)."""
    wurzel = os.environ.get("LOCALAPPDATA")  # benutzerpfad-ok: lazy Helfer nur fuer nur_lokal-Tests
    if not wurzel:
        return None, None
    pfad = os.path.join(wurzel, "ks-bau", "pruefer_rotation.json")
    if not os.path.exists(pfad):
        return pfad, None
    with open(pfad, "rb") as datei:
        inhalt = datei.read()
    return pfad, (inhalt, os.stat(pfad).st_mtime_ns)


def test_beispiel_1_ausschluss_arg_hat_die_form_des_graphen():
    """Die Form, die der Graph in argv schreibt (`ART=CLI:MODELL`), liest build.py
    als Art `modell` und das Sonnet-Paar."""
    assert build._parse_bau_ausschluss("modell=claude:claude-sonnet-5-5") == \
        ("modell", SONNET[0], SONNET[1])


@pytest.mark.nur_lokal("echter Rotations-Vermerk im Benutzerprofil")
def test_beispiel_1_gezogenes_modell_ist_nicht_sonnet_und_vermerk_unberuehrt(
        tmp_path, monkeypatch):
    """Kandidatenliste mit Sonnet 5.5 an erster Stelle: ohne Ausschluss zieht die
    Wahl Sonnet (Gegenprobe), mit `modell=claude:claude-sonnet-5-5` nicht. Der
    Vermerk liegt in der Wegwerf-Datei, der echte bleibt unberuehrt."""
    pool, karte = _pool(SONNET, ("opencode", "anderes-modell"),
                        ("agy", "weiteres-modell"))
    import modellkarte
    monkeypatch.setattr(modellkarte, "kategorie_quelle", lambda: karte)
    monkeypatch.setattr(pruefer_rotation, "sortiere", lambda roh, **kw: roh)
    monkeypatch.setattr(eskalation, "kandidaten",
                        lambda rolle, *a, **kw: [dict(k, familie="Test", konto=k["model"]) for k in pool])
    monkeypatch.setattr(build, "_bau_karte", lambda melder=None: karte)
    wegwerf = tmp_path / "rotation.json"
    monkeypatch.setenv(pruefer_rotation.SPEICHER_ENV, str(wegwerf))
    echt_pfad, vorher = _echter_vermerk()
    stumm = lambda text: None  # noqa: E731

    ohne = build._waehle_bau_modell(melder=stumm)
    assert ohne == SONNET, "Gegenprobe: ohne Ausschluss ist Sonnet an der Reihe"

    wegwerf.unlink()   # frischer Vermerk: der Ausschluss, nicht die Rotation, wirkt
    ausschluss = build._parse_bau_ausschluss("modell=claude:claude-sonnet-5-5")
    gezogen = build._waehle_bau_modell(melder=stumm, ausschluss=ausschluss)
    assert gezogen is not None, "kein Modell gezogen, obwohl andere frei sind"
    assert gezogen != SONNET and gezogen[1] != SONNET[1], gezogen

    assert wegwerf.exists(), "der Vermerk ging nicht in die Wegwerf-Datei"
    if echt_pfad is not None:
        _pfad, nachher = _echter_vermerk()
        assert nachher == vorher, \
            "der echte Rotations-Vermerk %s wurde beruehrt" % echt_pfad


@pytest.mark.nur_lokal("echter Rotations-Vermerk und Modell-Karte")
def test_beispiel_1_echte_kandidatenliste_zieht_nicht_sonnet(
        tmp_path, monkeypatch):
    """Dasselbe gegen die echte Karte und Kandidatenliste dieses Rechners (nur
    lesend, Wegwerf-Vermerk, kein Modell-Lauf)."""
    wegwerf = tmp_path / "rotation.json"
    monkeypatch.setenv(pruefer_rotation.SPEICHER_ENV, str(wegwerf))
    echt_pfad, vorher = _echter_vermerk()
    ausschluss = build._parse_bau_ausschluss("modell=claude:claude-sonnet-5-5")
    gezogen = build._waehle_bau_modell(melder=lambda text: None,
                                       ausschluss=ausschluss)
    assert gezogen is not None, "kein bau-faehiges Modell frei (echte Liste)"
    assert gezogen != SONNET, gezogen
    if echt_pfad is not None:
        _pfad, nachher = _echter_vermerk()
        assert nachher == vorher, \
            "der echte Rotations-Vermerk %s wurde beruehrt" % echt_pfad


# --------------------------------------------------------------------------- #
# Beispiel 2 — gleiches Paar wieder gezogen / kein Modell frei: zaehlt nicht
# --------------------------------------------------------------------------- #
def test_beispiel_2_gleiches_paar_wieder_gezogen_zaehlt_nicht():
    """Knoten-Ebene: nach `eskalation_node` + `build_node` steht modell_wechsel
    auf der Zahl echter Wechsel (0), weil das gezogene Paar das ausgefallene ist."""
    st = _bau_wechsel_vorbereiten()
    st, aufrufe = _eskalation_und_bau(
        st, {"rc": 1, "bericht": _gezogen(*START_PAAR)})
    assert _ausschluss_arg(aufrufe["bau"][0]) == "modell=%s:%s" % START_PAAR
    assert st["modell_wechsel"] == 0, \
        "Wechsel gezaehlt, obwohl dasselbe Paar wieder gezogen wurde"


def test_beispiel_2_kein_modell_frei_zaehlt_nicht():
    """Knoten-Ebene: `kein_modell_frei` im Bericht -> kein Wechsel, Zaehler 0."""
    st = _bau_wechsel_vorbereiten()
    st, _aufrufe = _eskalation_und_bau(
        st, {"rc": 1, "bericht": _kein_modell_frei()})
    assert st["bau_wahl_lage"] == eskalation.BAU_WAHL_KEIN_MODELL_FREI
    assert st["modell_wechsel"] == 0, \
        "Wechsel gezaehlt, obwohl kein Modell frei war"


def _benanntes_ende_oder_weiter(final):
    """Endet der Lauf mit Abbruch, dann benannt als BAU_KEIN_MODELL."""
    if final.get("abbruch_grund"):
        assert final["eskalation_log"][-1]["situation"] == "BAU_KEIN_MODELL", \
            (final["abbruch_grund"], final["eskalation_log"][-1])


def test_beispiel_2_graph_gleiches_paar_zaehlt_nicht():
    """Ganzer Lauf: Bau scheitert zweimal, der Wechsel zieht dasselbe Paar wieder."""
    aufrufe, fake_run = _lauf([
        {"rc": 1}, {"rc": 1},
        {"rc": 0, "bericht": _gezogen(*START_PAAR)}])
    with patch.object(subprocess, "run", side_effect=fake_run):
        final = gp.run(_state())
    wechsel = [c for c in aufrufe["bau"] if "--modellwahl" in c]
    assert len(wechsel) == 1, "genau ein Wechsel-Aufruf erwartet"
    assert final["modell_wechsel"] == 0
    _benanntes_ende_oder_weiter(final)


def test_beispiel_2_graph_kein_modell_frei_zaehlt_nicht_und_endet_benannt():
    """Ganzer Lauf: Wechsel findet kein Modell -> benanntes Ende, Zaehler 0."""
    aufrufe, fake_run = _lauf([
        {"rc": 1}, {"rc": 1}, {"rc": 1, "bericht": _kein_modell_frei()}])
    with patch.object(subprocess, "run", side_effect=fake_run):
        final = gp.run(_state())
    assert len(aufrufe["bau"]) == 3, "nach kein_modell_frei darf kein Bau folgen"
    assert final["abbruch_grund"]
    assert final["eskalation_log"][-1]["situation"] == "BAU_KEIN_MODELL"
    assert final["modell_wechsel"] == 0, \
        "stiller Wechsel gezaehlt, obwohl keiner stattfand"


# --------------------------------------------------------------------------- #
# Beispiel 3 — echter Wechsel zaehlt 1, max_modell_wechsel=2 reisst beim dritten
# --------------------------------------------------------------------------- #
def test_beispiel_3_echter_wechsel_zaehlt_eins():
    st = _bau_wechsel_vorbereiten()
    st, aufrufe = _eskalation_und_bau(
        st, {"rc": 0, "bericht": _gezogen(*ANDERES_PAAR)})
    assert _ausschluss_arg(aufrufe["bau"][0]) == "modell=%s:%s" % START_PAAR
    assert st["bau_wahl_lage"] == gp.WAHL_GEZOGEN
    assert st["bau_modell_override"] == ANDERES_PAAR[1]
    assert st["modell_wechsel"] == 1


def test_beispiel_3_nach_zwei_echten_wechseln_reisst_der_dritte_die_grenze():
    """Entscheid der Eskalation selbst: bei 2 gezaehlten Wechseln ist der dritte
    Bau-Modellwechsel ein Abbruch."""
    st = _state(build_returncode=1, letzte_quelle="bau", stufe=1,
                versuche_inhalt=1, modell_wechsel=2)
    st["fingerprint_historie"] = [
        eskalation.fingerprint(eskalation.Situation.BAU_FEHLER, st, None)]
    esk = gp.eskalation_node(st)
    assert esk.get("abbruch_grund"), esk
    assert "max_modell_wechsel=2" in esk["abbruch_grund"]


def test_beispiel_3_graph_zwei_echte_wechsel_dann_abbruch_am_dritten():
    """Ganzer Lauf, unterscheidbare Fehler (A, A, B, C): Bau 1+2 fest, Bau 3 und
    4 sind echte Wechsel (anderes Paar je Zug), der dritte Wechsel-Entscheid
    reisst max_modell_wechsel=2 — ohne einen fuenften Bau."""
    aufrufe, fake_run = _lauf([
        {"rc": 1, "stdout": "FEHLER: A\n"},
        {"rc": 1, "stdout": "FEHLER: A\n"},
        {"rc": 1, "stdout": "FEHLER: B\n",
         "bericht": _gezogen("opencode", "rotation-modell")},
        {"rc": 1, "stdout": "FEHLER: C\n",
         "bericht": _gezogen("opencode", "rotation-modell-2")}])
    with patch.object(subprocess, "run", side_effect=fake_run):
        final = gp.run(_state(e1_bau_ausgabe_scharf=True))
    assert len(aufrufe["bau"]) == 4, "Bau-Aufrufe: %d" % len(aufrufe["bau"])
    wechsel = [c for c in aufrufe["bau"] if "--modellwahl" in c]
    assert len(wechsel) == 2
    assert _ausschluss_arg(wechsel[0]) == "modell=opencode:start-modell"
    assert _ausschluss_arg(wechsel[1]) == "modell=opencode:rotation-modell"
    assert final["modell_wechsel"] == 2
    assert "max_modell_wechsel=2" in (final.get("abbruch_grund") or ""), \
        final.get("abbruch_grund")
