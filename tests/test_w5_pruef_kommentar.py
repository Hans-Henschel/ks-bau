"""W5: Die gepruefte Planfassung bleibt unveraendert; Urteile stehen am Ticket."""

import json
import subprocess
import sys

import pytest

import graph_prototype_w_graph2 as gp
from test_graph_prototype_w_graph2 import FakeCompletedProcess, _wb2_state
from start_hilfe import verborgen_kwargs
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402
VORHABEN = _ort_wurzeln.REL_VORHABEN

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Echte Ticket-Zweig-Erkennung braucht Git; der Versandweg braucht eine gh-Attrappe als Kindprozess.",
    zustaendig="Ticket 3187 / W5",
)

# conftest sperrt ticket_sitzung._gh nur fuer Module namens test_graph_*;
# dieses Modul faellt nicht darunter. KS_GH_BIN lenkt den echten _gh-Weg auf
# die lokale Attrappe, statt die Sperre zu umgehen oder echtes gh aufzurufen.
FAKE_GH = r'''import json, os, sys
from pathlib import Path
p = Path(os.environ["W5_KOMMENTARE"])
kommentare = json.loads(p.read_text(encoding="utf-8"))
a = sys.argv[1:]
if a[:2] == ["issue", "view"]:
    print(json.dumps({"comments": kommentare}))
elif a[:2] == ["issue", "comment"]:
    text = Path(a[a.index("--body-file") + 1]).read_text(encoding="utf-8")
    kommentare.append({"id": str(len(kommentare) + 1), "body": text})
    p.write_text(json.dumps(kommentare, ensure_ascii=False), encoding="utf-8")
    print("https://example.invalid/comment/" + str(len(kommentare)))
elif a and a[0] == "api" and "--method" not in a and "-X" not in a:
    print(json.dumps(kommentare))
else:
    raise SystemExit("Unerwarteter gh-Aufruf: " + repr(a))
'''


@pytest.fixture
def gepruefter_plan(tmp_path, monkeypatch):
    wurzel = tmp_path / "3187"
    wurzel.mkdir()
    # H6: Git ohne Eingabe, mit Zeitgrenze; die echte Ticket-Zweig-Erkennung bleibt aktiv.
    for args in (["init", "-q"], ["checkout", "-q", "-b", "ticket/3187-w5"]):
        subprocess.run(["git", "-C", str(wurzel), *args], check=True,
                       stdin=subprocess.DEVNULL, capture_output=True, timeout=30,
                       **verborgen_kwargs())
    plan_rel = f"{VORHABEN}/bauplaene/BAUPLAN_WB2.md"
    plan = wurzel / plan_rel
    plan.parent.mkdir(parents=True)
    plan.write_text("# Bauplan\n\nGepruefter Inhalt.\n", encoding="utf-8")
    # Ein unbebornes HEAD laesst rev-parse --abbrev-ref HEAD scheitern.
    for args in (["add", plan_rel], ["-c", "user.name=W5 Test", "-c",
                                     "user.email=w5@example.invalid", "commit", "-qm", "Testplan"]):
        subprocess.run(["git", "-C", str(wurzel), *args], check=True,
                       stdin=subprocess.DEVNULL, capture_output=True, timeout=30,
                       **verborgen_kwargs())
    kommentare = tmp_path / "kommentare.json"
    kommentare.write_text("[]", encoding="utf-8")
    fake = tmp_path / "fake_gh.py"
    fake.write_text(FAKE_GH, encoding="utf-8")
    monkeypatch.setenv("KS_GH_BIN", json.dumps([sys.executable, str(fake)]))
    monkeypatch.setenv("W5_KOMMENTARE", str(kommentare))
    state = _wb2_state(str(wurzel), welle_id="ticket-3187")
    state.update({"set_id": "ticket-3187", "treue_geprueft_von": "2 von 2",
                  "treue_ausfall_vermerk": None, "treue_vermerk": None})
    findings = [{"cli": cli, "model": model, "adapter_exit": 0, "returncode": 0,
                 "verdict": "GO", "blockers": [], "pruefung_id": kennung}
                for cli, model, kennung in [("opencode", "m1", "pruefung1"),
                                            ("claude", "m2", "pruefung2")]]
    from subprocess import run as echt_run

    def pruefer_attrappe(cmd, *args, **kwargs):
        if str(gp.GEGENCHECK_SCRIPT) in [str(teil) for teil in cmd]:
            return FakeCompletedProcess(0, json.dumps({"findings": findings, "exit_verdict": "GO"}))
        # Jeder andere Kindprozess bleibt echt; gh ist durch KS_GH_BIN lokal.
        kwargs.setdefault("stdin", subprocess.DEVNULL)
        kwargs.setdefault("timeout", 30)
        zusatz = kwargs.pop("creationflags", 0)
        return echt_run(cmd, *args, **kwargs, **verborgen_kwargs(zusatz))

    monkeypatch.setattr(subprocess, "run", pruefer_attrappe)
    assert gp.ticket_nr_aus_ordner(str(wurzel)) == ("3187", "")
    vorher = plan.read_bytes()
    fingerabdruck, grund, _ = gp._plan_pruefwert(str(wurzel), [plan_rel])
    assert fingerabdruck, grund
    ausgabe = gp.gegencheck_node(state)
    return plan, vorher, fingerabdruck, state, ausgabe, kommentare


def test_beispiel_1_urteil_ohne_planaenderung(gepruefter_plan):
    """Beispiel 1: Gegeben ein unveränderter geprüfter Plan, wenn das Urteil gespeichert wird, dann bleibt sein Inhalt unverändert und das Urteil bleibt auffindbar."""
    plan, vorher, fingerprint, state, ausgabe, kommentare = gepruefter_plan
    assert not ausgabe.get("freigabe_block_grund"), ausgabe
    assert plan.read_bytes() == vorher
    assert ausgabe["freigegebener_plan_fp"] == fingerprint
    texte = [k["body"] for k in json.loads(kommentare.read_text(encoding="utf-8"))]
    assert any(t.splitlines()[0].startswith("KS-PRUEFUNG v1 · station=plan-gc · pruefung=")
               and t.splitlines()[0].endswith(" · fassung=" + fingerprint[:12])
               and "Fingerabdruck: " + fingerprint in t.splitlines()
               and any("Urteil: GO" in zeile for zeile in t.splitlines()) for t in texte)
    assert gp.pruefe_bau_freigabe({**state, **ausgabe}) == (True, "")


def test_beispiel_2_geaenderter_plan_ohne_freigabe(gepruefter_plan):
    """Beispiel 2: Gegeben der Plan wird nach dem Urteil inhaltlich geändert, wenn gebaut werden soll, dann gilt die alte Prüfung nicht für diese neue Fassung."""
    plan, vorher, fingerprint, state, ausgabe, kommentare = gepruefter_plan
    assert not ausgabe.get("freigabe_block_grund"), ausgabe
    freigegeben = {**state, **ausgabe}
    assert gp.pruefe_bau_freigabe(freigegeben) == (True, "")
    plan.write_bytes(plan.read_bytes() + b"\nInhaltlich geaendert.\n")
    ok, grund = gp.pruefe_bau_freigabe(freigegeben)
    assert ok is False
    assert "Plan seit der Prüfung geändert" in grund
    assert ausgabe["freigegebener_plan_fp"] == fingerprint
    assert any("Fingerabdruck: " + fingerprint in k["body"].splitlines()
               for k in json.loads(kommentare.read_text(encoding="utf-8")))
