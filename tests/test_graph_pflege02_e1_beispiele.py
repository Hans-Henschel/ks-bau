"""E1: unlesbares Audit, echte Funde, UTF-8 und verlorene Bau-Quittung."""

import ast
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import eskalation as es  # noqa: E402
import graph_prototype_w_graph2 as gp  # noqa: E402


def _state(**kw):
    state = dict(
        welle_id="TEST-pflege02-e1", set_id="ticket-1036", native="claude",
        build_cli="opencode", build_model="gescheitert",
        build_task_file="task.md", build_out_dir="out",
        build_returncode=0, test_returncode=0, test_gate_ok=True,
        test_commit_sha="abc", test_path="tests", prompt_file="audit.md",
        eskalation_aktiv=True,
    )
    state.update(kw)
    return state


_PAAR = [
    {"verdict": None, "cli": "opencode", "model": "openai/gpt-5.6-sol"},
    {"verdict": None, "cli": "opencode", "model": "zai-coding-plan/glm-5.2"},
]


@pytest.mark.parametrize("report,achse", [
    # Echte Lage aus Eintrag 34: unlesbares JSON belegt kein gelaufenes Paar.
    ({"exit_code": 2, "parse_fehler": "JSON unlesbar", "findings": []}, "keine"),
    ({"exit_code": 2}, "keine"),
    ({"exit_code": 2, "findings": []}, "keine"),
    ({"exit_code": 2, "parse_fehler": "kaputt", "findings": [{"verdict": "NO-GO"}]},
     "keine"),
    # Belegtes Paar: Denkstufe hoch am Pruefer (Zielwert der Tabelle).
    ({"exit_code": 2, "parse_fehler": "kaputt", "findings": _PAAR}, "effort"),
])
def test_beispiel_1_unlesbares_audit_wiederholt_nur_pruefung(
        monkeypatch, capsys, report, achse):
    state = _state(pruefen_report=report, letzte_quelle="pruefung")
    assert es.classify(state, report) is es.Situation.PRUEF_UNPARSBAR
    decision = es.entscheide(state, report)
    assert (decision.ziel, decision.achse, decision.slot) == ("pruefen", achse, "pruefer")
    assert not decision.abbruch
    monkeypatch.setattr(gp, "_check_test_gate", lambda state: (True, "ok"))
    updates = gp.eskalation_node(state)
    assert updates["naechstes_ziel"] == "pruefen"
    if achse == "keine":
        # Wiederholung ohne Denkstufe ist laut, nie still.
        assert "Denkstufe nicht anwendbar" in capsys.readouterr().err
    assert "build_returncode" not in updates
    assert "bau_wechsel_ausschluss" not in updates
    assert "modell_wechsel" not in updates
    # Der bestehende Inhalts-Zaehler bleibt erhalten; er ist kein Bau-Start.
    assert updates["versuche_inhalt"] == 1
    assert es.REAKTIONEN[es.Situation.PRUEF_UNPARSBAR][1].ziel == "pruefen"
    assert es.REAKTIONEN[es.Situation.PRUEF_UNPARSBAR][1].slot == "pruefer"


def test_beispiel_2_lesbare_funde_bleiben_inhaltliches_no_go():
    report = {"exit_code": 2, "findings": [
        {"verdict": "NO-GO", "blockers": ["Zeile 12 verliert den Rueckgabewert"]},
    ]}
    decision = es.entscheide(_state(), report)
    assert decision.situation is es.Situation.PRUEF_NO_GO
    assert (decision.ziel, decision.zaehler) == ("bauen", "inhalt")


def test_beispiel_3_drei_graph_aufrufe_lesen_utf8_mit_ersatz(monkeypatch):
    real_run = subprocess.run
    calls = []

    def child(cmd, **kwargs):
        assert kwargs["encoding"] == "utf-8"
        assert kwargs["errors"] == "replace"
        # Echte Pipe-Dekodierung, inklusive ungueltigem UTF-8-Byte.
        result = real_run(
            [sys.executable, "-c",
             "import sys; sys.stdout.buffer.write(bytes.fromhex('e6bca2f09f9880ff'))"],
            **kwargs,
        )
        assert result.stdout == "漢😀\ufffd"
        calls.append(cmd)
        return result

    monkeypatch.setattr(gp.subprocess, "run", child)
    monkeypatch.setattr(gp, "_current_head_sha", lambda *args: "abc")
    state = _state()
    gp.build_node(state)
    gp.pruefen_node(state)
    gp.test_node(state)
    assert len(calls) == 3
    # A4: auch die Zuordnung zu genau diesen drei cmd-Aufrufen festhalten.
    tree = ast.parse(Path(gp.__file__).read_text(encoding="utf-8"))
    names = {"build_node", "pruefen_node", "test_node"}
    found = [
        (function.name, {k.arg: ast.literal_eval(k.value) for k in call.keywords
                         if k.arg in ("encoding", "errors")})
        for function in tree.body
        if isinstance(function, ast.FunctionDef) and function.name in names
        for call in ast.walk(function)
        if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute)
        and isinstance(call.func.value, ast.Name) and call.func.value.id == "subprocess"
        and call.func.attr == "run" and call.args
        and isinstance(call.args[0], ast.Name) and call.args[0].id == "cmd"
    ]
    assert len(found) == 3 and {name for name, _ in found} == names
    assert all(kw == {"encoding": "utf-8", "errors": "replace"} for _, kw in found)


def test_beispiel_4_exit3_wechselt_modell_mit_ausschluss_und_ursache(monkeypatch, capsys):
    monkeypatch.setattr(gp, "_check_test_gate", lambda state: (True, "ok"))
    state = _state(build_returncode=3, letzte_quelle="bau")
    for wechsel in range(2):
        updates = gp.eskalation_node(state)
        assert updates["naechstes_ziel"] == "bauen"
        assert updates["bau_wechsel_ausschluss"] == {
            "art": "modell", "cli": "opencode", "model": "gescheitert",
        }
        # E11: der Zaehler steigt erst in build_node nach der Wahl.
        assert "modell_wechsel" not in updates
        assert updates["versuche_infra"] == wechsel + 1
        assert "versuche_inhalt" not in updates
        line = capsys.readouterr().err
        assert "Modell-Wechsel" in line and "keine verwertbare Quittung" in line
        state.update(updates)

    seen = []

    def build_run(cmd, **kwargs):
        seen.append(cmd)
        return subprocess.CompletedProcess(cmd, 3, "", "")

    monkeypatch.setattr(gp.subprocess, "run", build_run)
    monkeypatch.setattr(gp, "_lies_wahl_bericht", lambda *args, **kw: (None, None))
    gp.build_node(state)
    assert seen[0][seen[0].index("--modellwahl") + 1] == "bauer"
    assert seen[0][seen[0].index("--bau-ausschluss") + 1] == "modell=opencode:gescheitert"


@pytest.mark.parametrize("code,expected", [
    (0, es.Situation.GRUEN), (1, es.Situation.BAU_FEHLER),
    (2, es.Situation.BAU_FEHLER), (4, es.Situation.BAU_SECRET),
    (5, es.Situation.BAU_FEHLER), (6, es.Situation.BAU_FEHLER),
    (7, es.Situation.BAU_KONTINGENT), (99, es.Situation.BAU_FEHLER),
])
def test_reissleine_andere_bau_exits_bleiben_unveraendert(code, expected):
    for quelle in ("bau", "test"):
        assert es.classify(_state(build_returncode=code), quelle=quelle) is expected
