# ruff: noqa: F811  (Fixture `lauf` kommt per Import, Tests nennen sie als Argument)
"""Beispiel-Tests Ticket #3818 (N6, W-VORFELD-HALT): der Vorfeld-Halt nennt seinen Grund.

Unabhaengig vom Bauer geschrieben, gegen den Wortlaut der Beispiele im Auftrag.
Heute liest `main()` das Zustandsfeld `vorfeld_block_grund` nirgends: ein Teil-Lauf
mit Vorfeld-Halt endet mit der falschen Zeile `[TEST-TOR]`, ein Voll-Lauf still mit
Exit 1, und sieben Rueckgaben im `treue_node` schreiben keine Fehlerkanal-Zeile.
Kuenftig druckt `main()` `[VORFELD] ⛔ Lauf im Vorfeld beendet — <Grund>` (Exit 1),
`treue_node` schreibt `"[VORFELD-TREUE] " + grund` auf den Fehlerkanal.

Echte Graph-Laeufe (`gp.main`); Modelle und Pruefer sind die Grenze (Attrappe fuer
`subprocess.run`), Git laeuft echt im Wegwerf-Ticket-Ordner. Beispiele 1-4 und 8
sind auf dem Stand vor dem Bau rot, 5-7 sind Gegenproben.
"""
import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="faehrt den echten Graph (gp.main) mit Checkpoint-DB und git im Wegwerf-Ordner; geprueft wird genau die Prozessgrenze (Exit-Code, Ausgabe), eine Attrappe wuerde sie nicht belegen",
    zustaendig="SYS-GRAPH-PFLEGE-01",
)

from test_graph_prototype_w_graph2 import (  # noqa: F401  (Fixtures + Helfer)
    FakeCompletedProcess, _e2_go_stdout, _kein_echter_hauptordner, _wb3_finding,
    _wb3_gc_stdout, gp,
)
from test_graph_steuer_profil import PLAN_DOC, lauf  # noqa: F401
from test_graph_teile_beispiele import _argv, _rig, spur  # noqa: F401
from test_graph_treue_beispiele import _zwei_von_zwei  # noqa: F401

_OHNE_KARTE = "# BAUPLAN — X\n\nEinzel-Welle, keine Karte.\n"
_KARTE_FEHLT = "Ziel-Karte fehlt — für eine Einzel-Welle ohne Konzept die Zeile"
_VORFELD = "[VORFELD] ⛔ Lauf im Vorfeld beendet — "
_NICHT_GEBAUT = ("build_node", "uebernahme_node", "commit_node", "test_node",
                 "pruefen_node")


def _zeile_vorfeld(grund):
    return _VORFELD + grund


def _vorfeld_zeile_am_anfang(out, grund):
    """Die Meldung steht am Anfang einer eigenen Zeile (erste Grund-Zeile vollstaendig)."""
    erste = _VORFELD + grund.split(chr(10))[0]
    return any(z.startswith(erste) for z in out.splitlines())


# --------------------------------------------------------------------------- #
# Beispiel 1 — Teil kontra..treue, Ziel-Karte fehlt
# --------------------------------------------------------------------------- #

def test_beispiel_1_teil_treue_vorfeld_halt_nennt_grund(
        lauf, tmp_path, monkeypatch, spur, capsys):
    rig = _rig(tmp_path, monkeypatch, spur, plan_text=_OHNE_KARTE)
    code = gp.main(_argv(rig, "--von", "kontra", "--bis", "treue",
                         "--konzept-doc", "keins", "--hauptplan-doc", PLAN_DOC))
    cap = capsys.readouterr()
    gesamt = cap.out + cap.err
    final = rig.final[-1]
    grund = final.get("vorfeld_block_grund")
    assert grund and grund.startswith(_KARTE_FEHLT), grund
    assert code == 1, gesamt
    assert _zeile_vorfeld(grund) in cap.out, \
        "Zeile '[VORFELD] ⛔ …' mit vollem Grund fehlt; Ausgabe: " + gesamt
    assert "[TEST-TOR]" not in gesamt, gesamt
    assert "Ticket-Lauf ohne Landung" not in gesamt, gesamt
    assert not final.get("teil_ende_vor"), final.get("teil_ende_vor")
    for knoten in _NICHT_GEBAUT:
        assert knoten not in spur.knoten, spur.knoten
    for etikett in ("bau", "pytest", "audit", "landen"):
        assert not spur.von(etikett), spur.etiketten()


# --------------------------------------------------------------------------- #
# Beispiel 2 — Teil gegencheck..gegencheck, begruendetes Einzel-NO-GO
# --------------------------------------------------------------------------- #

def test_beispiel_2_teil_gegencheck_nogo_nennt_einwand(
        lauf, tmp_path, monkeypatch, spur, capsys):
    def plan_gc(etikett, namen):
        if etikett != "plan-gc":
            return None
        return FakeCompletedProcess(2, _wb3_gc_stdout(
            [_wb3_finding("m1", "NO-GO", blockers=["1. Blocker X"]),
             _wb3_finding("m2", "GO")], exit_verdict="NO-GO"))

    rig = _rig(tmp_path, monkeypatch, spur, antwort=plan_gc)
    code = gp.main(_argv(rig, "--von", "gegencheck", "--bis", "gegencheck"))
    cap = capsys.readouterr()
    gesamt = cap.out + cap.err
    final = rig.final[-1]
    grund = final.get("vorfeld_block_grund")
    assert grund and "1. Blocker X" in grund, grund
    assert code == 1, gesamt
    zeilen = [z for z in cap.out.splitlines() if z.startswith(_VORFELD)]
    assert zeilen and any("1. Blocker X" in z for z in zeilen), \
        "keine Zeile '[VORFELD] ⛔ …' mit dem Einwand; Ausgabe: " + gesamt
    assert "[TEST-TOR]" not in gesamt, gesamt
    assert not final.get("teil_ende_vor"), final.get("teil_ende_vor")
    assert "build_node" not in spur.knoten, spur.knoten
    assert not spur.von("bau"), spur.etiketten()


# --------------------------------------------------------------------------- #
# Beispiel 3 — Voll-Lauf, Ziel-Karte fehlt
# --------------------------------------------------------------------------- #

def test_beispiel_3_voll_lauf_vorfeld_halt_nennt_grund(
        lauf, tmp_path, monkeypatch, spur, capsys):
    rig = _rig(tmp_path, monkeypatch, spur, plan_text=_OHNE_KARTE)
    code = gp.main(_argv(rig, "--konzept-doc", "keins",
                         "--hauptplan-doc", PLAN_DOC))
    cap = capsys.readouterr()
    gesamt = cap.out + cap.err
    grund = rig.final[-1].get("vorfeld_block_grund")
    assert grund and grund.startswith(_KARTE_FEHLT), grund
    assert code == 1, gesamt
    assert _zeile_vorfeld(grund) in cap.out, \
        "stiller Exit 1: Zeile '[VORFELD] ⛔ …' fehlt; Ausgabe: " + gesamt
    assert "[VORFELD-TREUE] " + grund in cap.err     # Fehlerkanal-Zeile bleibt
    assert "build_node" not in spur.knoten and not spur.von("bau")


# --------------------------------------------------------------------------- #
# Beispiel 4 — mehrzeiliger Grund bleibt ungekuerzt
# --------------------------------------------------------------------------- #

def test_beispiel_4_mehrzeiliger_grund_ungekuerzt(
        lauf, tmp_path, monkeypatch, spur, capsys):
    def treue(etikett, namen):
        if etikett != "treue":
            return None
        return FakeCompletedProcess(
            1, "WERKZEUG-AUSGABE-ZEILE-A\nWERKZEUG-AUSGABE-ZEILE-B",
            "FEHLER: Werkzeug kaputt\nFEHLERKANAL-ZEILE-ZWEI")

    rig = _rig(tmp_path, monkeypatch, spur, antwort=treue)
    konzept = rig.ticket / "KONZEPT_T3818.md"
    konzept.write_text("# KONZEPT — X\n", encoding="utf-8")
    code = gp.main(_argv(rig, "--von", "treue", "--bis", "treue",
                         "--konzept-doc", str(konzept),
                         "--hauptplan-doc", PLAN_DOC))
    cap = capsys.readouterr()
    gesamt = cap.out + cap.err
    grund = rig.final[-1].get("vorfeld_block_grund")
    assert grund and "\n" in grund, grund       # Lage ist wirklich mehrzeilig
    assert "WERKZEUG-AUSGABE-ZEILE-B" in grund and "FEHLERKANAL-ZEILE-ZWEI" in grund
    assert code == 1, gesamt
    assert grund in cap.out, \
        "Grund fehlt oder ist gekuerzt in der Ausgabe; Ausgabe: " + gesamt


# --------------------------------------------------------------------------- #
# Beispiel 5 — Gegenprobe Teil-Ende (beide GO)
# --------------------------------------------------------------------------- #

def test_beispiel_5_teil_ende_bleibt_gruen_ohne_vorfeld_zeile(
        lauf, tmp_path, monkeypatch, spur, capsys):
    def plan_gc(etikett, namen):
        if etikett != "plan-gc":
            return None
        return FakeCompletedProcess(0, _e2_go_stdout())

    rig = _rig(tmp_path, monkeypatch, spur, antwort=plan_gc)
    code = gp.main(_argv(rig, "--von", "gegencheck", "--bis", "gegencheck"))
    cap = capsys.readouterr()
    gesamt = cap.out + cap.err
    assert code == 0, gesamt
    assert rig.final[-1]["teil_ende_vor"] == "build_node"
    assert "[VORFELD]" not in gesamt, gesamt
    assert "build_node" not in spur.knoten


# --------------------------------------------------------------------------- #
# Beispiel 6 — Gegenprobe Freigabe verweigert
# --------------------------------------------------------------------------- #

def test_beispiel_6_freigabe_verweigert_bleibt_freigabe_zeile(
        lauf, tmp_path, monkeypatch, spur, capsys):
    def plan_gc(etikett, namen):
        if etikett != "plan-gc":
            return None
        return FakeCompletedProcess(1, _wb3_gc_stdout(
            [_wb3_finding("m1", "GO"),
             _wb3_finding("m2", None, sauber=False)]))

    rig = _rig(tmp_path, monkeypatch, spur, antwort=plan_gc)
    code = gp.main(_argv(rig, "--von", "gegencheck"))
    cap = capsys.readouterr()
    gesamt = cap.out + cap.err
    assert code == 1, gesamt
    assert "[FREIGABE] ⛔ Lauf vor dem Bau beendet" in cap.out, gesamt
    assert rig.final[-1].get("vorfeld_block_grund") is None
    assert "[VORFELD]" not in gesamt, gesamt


# --------------------------------------------------------------------------- #
# Beispiel 7 — Gegenprobe Halt vor dem Bau
# --------------------------------------------------------------------------- #

def test_beispiel_7_halt_bleibt_exit_2(
        lauf, tmp_path, monkeypatch, spur, capsys):
    rig = _rig(tmp_path, monkeypatch, spur)
    code = gp.main(_argv(rig, "--von", "bau", "--steuer-profil", "vor_bau"))
    cap = capsys.readouterr()
    gesamt = cap.out + cap.err
    assert code == 2, gesamt
    assert "[VORFELD]" not in gesamt, gesamt
    assert "build_node" not in spur.knoten
    assert spur.etiketten() == [], spur.etiketten()


# --------------------------------------------------------------------------- #
# Beispiel 8 — treue_node: sieben Rueckgaben schreiben ihren Grund
# --------------------------------------------------------------------------- #
# Die erwarteten Rueckgabewerte sind unabhaengig vom Ergebnis des Knotens aus
# dem Testaufbau festgelegt (byte-gleich zum Stand 3ebe5fb697), nie aus `out`.

_LAGEN = ["papier_fehlt", "hauptplan_nicht_aufloesbar", "mehrere_wellenplaene",
          "hauptplan_widerspricht_kopf", "hauptplan_nicht_lesbar",
          "werkzeug_startet_nicht", "berichte_nicht_ablegbar"]


def _treue_state_t3818(**over):
    st = {
        "welle_id": "TEST-vorfeld-t3818",
        "set_id": "ticket-9001",
        "native": "claude",
        "vorfeld_tor_scharf": True,
        "vorfeld_block_grund": None,
        "plan_docs": [],
        "bau_go_tor_scharf": True,
    }
    st.update(over)
    return st


@pytest.mark.parametrize("lage", _LAGEN)
def test_beispiel_8_treue_rueckgaben_schreiben_ihren_grund(
        lage, tmp_path, monkeypatch, capsys):
    import kontra

    konzept = tmp_path / "KONZEPT_X.md"
    haupt = tmp_path / "BAUPLAN_X.md"
    konzept.write_text("# KONZEPT — X\n", encoding="utf-8")
    haupt.write_text("# BAUPLAN — X\n", encoding="utf-8")
    state = _treue_state_t3818(konzept_doc=str(konzept), hauptplan_doc=str(haupt))
    aufrufe = []

    def run_nie(cmd, *a, **k):
        aufrufe.append(cmd)
        raise AssertionError("Werkzeug darf in dieser Lage nicht laufen: %r" % (cmd,))

    if lage == "papier_fehlt":
        state["konzept_doc"] = None
        erwartet = {"vorfeld_block_grund":
                    "Treue-Start: Papier-Angaben fehlen: konzept_doc; kein Konzept = keins."}
        monkeypatch.setattr(gp.subprocess, "run", run_nie)
    elif lage == "hauptplan_nicht_aufloesbar":
        plan = tmp_path / "WELLE_PLAN.md"
        state["plan_docs"] = [str(plan)]
        erwartet = {"vorfeld_block_grund": "GRUND-NICHT-AUFLOESBAR-T3818"}
        monkeypatch.setattr(kontra, "loese_hauptplan_auf", lambda papier: (
            "nicht_aufloesbar", None, None, "GRUND-NICHT-AUFLOESBAR-T3818"))
        monkeypatch.setattr(gp.subprocess, "run", run_nie)
    elif lage == "mehrere_wellenplaene":
        a, b = tmp_path / "WELLE_A.md", tmp_path / "WELLE_B.md"
        state["plan_docs"] = [str(a), str(b)]
        erwartet = {"vorfeld_block_grund":
                    "mehrere Wellen-Pläne in plan_docs: %s, %s" % (a, b)}
        monkeypatch.setattr(kontra, "loese_hauptplan_auf", lambda papier: (
            "aufgeloest", haupt, "", ""))
        monkeypatch.setattr(gp.subprocess, "run", run_nie)
    elif lage == "hauptplan_widerspricht_kopf":
        welle = tmp_path / "WELLE_PLAN.md"
        anderer = tmp_path / "ANDERER_HAUPTPLAN.md"
        anderer.write_text("# BAUPLAN — anders\n", encoding="utf-8")
        state["plan_docs"] = [str(welle)]
        erwartet = {"vorfeld_block_grund":
                    "Hauptplan-Angabe widerspricht dem Kopf des Wellen-Plans %s: %s statt %s"
                    % (welle, haupt, anderer)}
        monkeypatch.setattr(kontra, "loese_hauptplan_auf", lambda papier: (
            "aufgeloest", anderer, "", ""))
        monkeypatch.setattr(gp.subprocess, "run", run_nie)
    elif lage == "hauptplan_nicht_lesbar":
        fehlt = tmp_path / "GIBT_ES_NICHT.md"
        state["konzept_doc"] = "keins"
        state["hauptplan_doc"] = str(fehlt)
        try:
            fehlt.read_text(encoding="utf-8")
        except OSError as exc:
            os_text = str(exc)
        else:       # pragma: no cover
            raise AssertionError("Fixture-Datei darf nicht existieren")
        erwartet = {"vorfeld_block_grund":
                    "Treue-Start: Hauptplan nicht lesbar: " + os_text}
        monkeypatch.setattr(gp.subprocess, "run", run_nie)
    elif lage == "werkzeug_startet_nicht":
        erwartet = {"vorfeld_block_grund":
                    "Treue-Werkzeug konnte nicht starten: START-KAPUTT-T3818"}

        def run_oserror(cmd, *a, **k):
            raise OSError("START-KAPUTT-T3818")

        monkeypatch.setattr(gp.subprocess, "run", run_oserror)
    else:
        assert lage == "berichte_nicht_ablegbar"
        erwartet = {"vorfeld_block_grund":
                    "Treue-Berichte nicht vollständig ablegbar: PLATTE-VOLL-T3818",
                    "treue_returncode": 0}
        monkeypatch.setattr(
            gp.subprocess, "run",
            lambda cmd, *a, **k: FakeCompletedProcess(0, _zwei_von_zwei(), ""))

        def ablegen_kaputt(*a, **k):
            raise OSError("PLATTE-VOLL-T3818")

        monkeypatch.setattr(gp, "_treue_bericht_ablegen", ablegen_kaputt)

    out = gp.treue_node(state)
    err = capsys.readouterr().err
    assert out == erwartet, out                       # Rueckgabe byte-gleich zu heute
    grund = erwartet["vorfeld_block_grund"]
    assert "[VORFELD-TREUE] " + grund in err, \
        "Fehlerkanal enthaelt die Grund-Zeile nicht: %r" % err
    assert aufrufe == []
