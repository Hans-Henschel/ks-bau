"""T3056: echte Freigabe-Messung und Sitzungs-Abnahme, ohne Netz."""
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import gate_vorflug
import graph_prototype_w_graph2 as gp
import halte_tafel as ht
import ticket_sitzung as ts


def test_messung_abnahme_nach_plan_gc(tmp_path, monkeypatch):
    plan = tmp_path / "plan.md"
    plan.write_text("# Probe\n\n## Beispiele\nProbe\n", encoding="utf-8")
    monkeypatch.setattr(gp, "arbeits_wurzel", lambda state: str(tmp_path))
    fp, grund, _ = gp._plan_pruefwert(tmp_path, ["plan.md"])
    assert fp is not None, grund
    state = {"plan_docs": ["plan.md"], "freigegebener_plan_fp": fp}
    assert gp.pruefe_bau_freigabe(state) == (True, "")
    with plan.open("a", encoding="utf-8") as f:
        f.write("\n**Abnahme:** Sitzung 2026-11-28 · Halte-Tafel beispiele=aus · Zeile 123 · Prüfziffer abc\n")
    ok, grund = gp.pruefe_bau_freigabe(state)
    assert not ok
    assert gp.PLAN_GEAENDERT_TEXT in grund


@pytest.mark.parametrize("stellung", ["an", "semi", "aus"])
def test_abnahme_vorlage(stellung):
    state = {"halte_beispiele": stellung, "welle_id": "ticket-3056",
             "beispiel_abnahme_ziffer": "abc123"}
    frage = gp._beispiel_halt_frage(state)
    vorlage = frage["abnahme_zeile_vorlage"]
    if stellung == "an":
        assert vorlage == '**Abnahme:** Hans <JJJJ-MM-TT> · „<Wortlaut>" · Prüfziffer abc123'
    else:
        zeile = vorlage.replace("<JJJJ-MM-TT>", "2026-11-28").replace("<Kommentar-Nr>", "123")
        assert gate_vorflug._BEISPIEL_ABNAHME_SITZUNG_RE.search(zeile)
        assert zeile.endswith(" · vorläufig") == (stellung == "semi")
        assert "Die Sitzung nimmt ab" in frage["frage"]
        assert "--ticket 3056 --schluessel beispiele --stellung " + stellung in frage["frage"]
        assert "Hans" not in frage["frage"]


@pytest.mark.parametrize("stellung", ["an", "semi", "aus"])
def test_echter_main_spur_leser(monkeypatch, tmp_path, capsys, stellung):
    task = tmp_path / "t.md"
    task.write_text("Probe", encoding="utf-8")
    final = {"welle_id": "ticket-3056", "halte_beispiele": stellung,
             "beispiel_abnahme_ziffer": "abc123"}
    final["__interrupt__"] = [SimpleNamespace(value=gp._beispiel_halt_frage(final))]
    monkeypatch.setattr(gp, "run", lambda *a, **k: final)
    monkeypatch.setattr(gp, "bau_go_wartet", lambda s: True)
    monkeypatch.setattr(gp, "_require_test_welle", lambda *a: None)
    monkeypatch.setattr(gp, "_checkpoint_db_pfad", lambda pfad: str(pfad))
    monkeypatch.setattr(gp, "ticket_nr_aus_ordner", lambda w: ("3056", None))
    kommentare = []
    def gh(*args):
        if args[:2] == ("issue", "view"):
            return '{"body":"# Ticket"}'
        assert args[:2] == ("issue", "comment")
        text = Path(args[args.index("--body-file") + 1]).read_text(encoding="utf-8")
        kommentare.append({"createdAt": "2026-11-28T10:00:00Z", "body": text})
        return ""
    monkeypatch.setattr(ts, "_gh", gh)
    assert gp.main(["--welle-id", "ticket-3056", "--set-id", "ticket-3056",
                    "--build-cli", "opencode", "--build-model", "m",
                    "--build-task-file", str(task), "--build-out-dir", str(tmp_path),
                    "--test-path", str(tmp_path), "--native", "claude",
                    "--prompt-file", str(task), "--workspace-root", str(tmp_path),
                    "--checkpoint-db", str(tmp_path / "cp.sqlite"), "--fortsetzen", "go"]) == 2
    halte = ht._halte_in(kommentare, "2026-11-01")
    if stellung == "an":
        assert len(halte) == 1
        assert "beispiele" in halte[0][1]
    else:
        assert halte == [] and kommentare == []
    assert "[LAUF-ZUSATZ] halt=" in capsys.readouterr().err
