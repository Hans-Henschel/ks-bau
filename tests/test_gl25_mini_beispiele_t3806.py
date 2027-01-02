"""GL25-E1: Fernweg gegen Ersatz-Orca, nicht gegen einen echten Rechner.

Vorab gefangener Fehler: mini verwendet den Razer-Festpfad und SSH statt
Orcas eindeutigen Klon zu bestimmen und einen lokalen Ersatzweg zu nennen.
"""

import importlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.start_hilfe import verborgen_kwargs

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Die Beispiel-Tests prüfen den echten Orca-Aufruf an der Prozessgrenze über ein Fake-Orca-Programm in einem frischen Interpreter, wie die Fern-Tests in tests/test_orca_ticket.py.",
    zustaendig="ticket-3806 / GL25-E1",
)


@pytest.fixture
def fern(tmp_path, monkeypatch):
    # Auch aus dem Bau-Ausgabeverzeichnis lauffaehig; beim Landen liegt die Datei in tests/.
    root = Path.cwd()
    monkeypatch.syspath_prepend(str(root / "scripts"))
    monkeypatch.syspath_prepend(str(root / "tests"))
    alt = importlib.import_module("test_orca_ticket")
    ot = alt.ot
    welt = alt.FakeAuf(tmp_path, monkeypatch)
    spur = tmp_path / "spur.jsonl"
    antwort = tmp_path / "repos.json"
    # #6080: Auch bei bekanntem Dach liest die Code-Wahl beide Ziel-Repos.
    antwort.write_text(json.dumps({"repos": [
        {"id": "alt", "path": "D:/listen-klon",
         "gitRemoteIdentity": {"canonicalKey": ot.KS_KENNUNG}},
        {"id": "bau", "path": "D:/test-klon",
         "gitRemoteIdentity": {"canonicalKey": ot.KS_BAU_KENNUNG}}]}), encoding="utf-8")
    programm = tmp_path / "orca.py"
    # Die bestehenden Fern-Antworten bleiben unveraendert; nur repo list und
    # der simulierte Vorpruefungsfehler werden an der Orca-Prozessgrenze ergaenzt.
    kopf = '''\nimport json, os, sys\nfrom pathlib import Path\na = sys.argv[1:]\nif a[:2] == ["repo", "list"]:\n    with Path(os.environ["FERN_SPUR"]).open("a", encoding="utf-8") as f:\n        f.write(json.dumps(a) + "\\n")\n    print(json.dumps({"ok": True, "result": json.loads(Path(os.environ["REPOS"]).read_text(encoding="utf-8"))}))\n    sys.exit(0)\nif a[:2] == ["terminal", "create"] and os.environ.get("KAPUTT"):\n    with Path(os.environ["FERN_SPUR"]).open("a", encoding="utf-8") as f:\n        f.write(json.dumps(a) + "\\n")\n    sys.exit("worktree list kaputt")\n'''
    ende = '''\nif os.environ.get("ENDE_TEST"):\n    with Path(os.environ["FERN_SPUR"]).open("a", encoding="utf-8") as f:\n        f.write(json.dumps(a) + "\\n")\n    if a[:2] == ["worktree", "list"]:\n        result = {"worktrees": [], "truncated": False, "hostScope": {"omittedHostIds": []}}\n    elif a[:2] == ["agent", "list"]:\n        result = {"agents": [], "truncated": False, "hostScope": {"omittedHostIds": []}}\n    elif a[:2] == ["terminal", "create"]:\n        result = {"terminal": {"handle": "ende"}}\n    elif a[:2] == ["terminal", "read"]:\n        result = {"terminal": {"tail": ['KS_ENDE_RESULT "fertig"', "KS_ENDE_EXIT 0"], "nextCursor": "1", "status": "running"}}\n    elif a[:2] == ["terminal", "close"]:\n        result = {}\n    else:\n        sys.exit("Unerwartet: " + repr(a))\n    print(json.dumps({"ok": True, "result": result}))\n    sys.exit(0)\n'''
    programm.write_text(kopf + ende + alt.FERN_ORCA_3202, encoding="utf-8")
    monkeypatch.setenv("FERN_SPUR", str(spur))
    monkeypatch.setenv("FERN_ZAEHLER", str(tmp_path / "zaehler"))
    monkeypatch.setenv("FERN_MODUS", "ok")
    monkeypatch.setenv("REPOS", str(antwort))
    monkeypatch.delenv("KAPUTT", raising=False)
    monkeypatch.delenv("ENDE_TEST", raising=False)
    monkeypatch.setattr(ot, "ORCA_BEFEHL", (sys.executable, str(programm)))

    def prozess(argv, cwd, erlaubt=(0,), **kw):
        p = subprocess.run(argv, cwd=tmp_path, capture_output=True, text=True, encoding="utf-8",
                           check=False, stdin=subprocess.DEVNULL, timeout=30, **verborgen_kwargs())
        if p.returncode not in erlaubt:
            raise ot.Abbruch(p.stderr + p.stdout)
        return p

    monkeypatch.setattr(welt, "prozess", prozess, raising=False)
    monkeypatch.setattr(welt, "orca", ot.Naht.orca.__get__(welt))
    monkeypatch.setattr(ot.time, "sleep", lambda _: None)

    def repos(*pfade):
        antwort.write_text(json.dumps({"repos": [
            {"id": str(i), "path": p, "kind": "git", "gitRemoteIdentity": {
                "canonicalKey": "github.com/Hans-Henschel/kalter-stern"}}
            for i, p in enumerate(pfade)]}), encoding="utf-8")

    def calls():
        return [json.loads(z) for z in spur.read_text(encoding="utf-8").splitlines()] if spur.exists() else []

    return ot, welt, repos, calls


def test_beispiel_1_razer_unveraendert(fern, capsys, monkeypatch, tmp_path):
    import ticket_sitzung as ts

    ot, welt, _, calls = fern
    # #6080: Lokale Klon-Aufloesung ersetzen; die echte Fern-Code-Wahl bleibt geprueft.
    monkeypatch.setattr(ts, "ks_bau_klon", lambda: Path("D:/caller/ks-bau"))
    monkeypatch.setenv("KS_TICKET_WEG", "ks-bau")
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=welt) == 0
    create = next(c for c in calls() if c[:2] == ["terminal", "create"])
    assert create[create.index("--worktree") + 1] == "path:D:/test-klon"
    assert "Set-Location -LiteralPath 'D:/test-klon'" in create[create.index("--command") + 1]
    monkeypatch.setenv("ENDE_TEST", "1")
    assert ot.main(["ende", "--ticket", "2700", "--rechner", "razer"], naht=welt) == 0
    creates = [c for c in calls() if c[:2] == ["terminal", "create"]]
    assert len(creates) == 2
    assert creates[-1][creates[-1].index("--worktree") + 1] == "path:D:/test-klon"
    assert "Set-Location -LiteralPath 'D:/test-klon'" in creates[-1][creates[-1].index("--command") + 1]
    # #6080: repo list ist zur Code-Wahl noetig; Alt-Start behaelt den konfigurierten klon.
    monkeypatch.setenv("KS_TICKET_WEG", "alt")
    monkeypatch.delenv("ENDE_TEST")
    # Die zweite Terminal-Anlage beginnt mit eigenem Cursor bei null.
    monkeypatch.setenv("FERN_ZAEHLER", str(tmp_path / "alt-zaehler"))
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=welt) == 0
    creates = [c for c in calls() if c[:2] == ["terminal", "create"]]
    assert len(creates) == 3
    assert creates[-1][creates[-1].index("--worktree") + 1] == "path:" + importlib.import_module("test_orca_ticket").RAZER_KLON_DATEN
    command = creates[-1][creates[-1].index("--command") + 1]
    assert "Set-Location -LiteralPath '%s'" % importlib.import_module("test_orca_ticket").RAZER_KLON_DATEN in command
    assert "D:/listen-klon" not in command
    capsys.readouterr()


@pytest.mark.parametrize("pfade", [("D:/ks/Bau_System", "E:/ks/Bau_System"), ()], ids=["mehrdeutig", "null"])
def test_beispiel_2_abbruch_vor_wirkung(fern, capsys, pfade):
    ot, welt, repos, calls = fern
    repos(*pfade)
    assert ot.main(["auf", "2700", "--rechner", "mini"], naht=welt) != 0
    text = capsys.readouterr().err
    assert all(p in text for p in pfade)
    # E0-Vertrag: Anmeldung berichtigen, keinen ungueltigen Orca-Befehl empfehlen.
    assert "Orca-Anmeldung berichtigen (Rechner mini)" in text
    assert "orca repo add/remove" not in text
    assert not any(c[:2] == ["terminal", "create"] for c in calls())
    assert not welt.effects and not welt.ziele


def test_beispiel_3_worktree_repo_ausgeschlossen(fern):
    ot, welt, repos, calls = fern
    repos("D:/ks/Bau_System", "D:/ks/Bau_System.worktrees/867")
    assert ot.main(["auf", "2700", "--rechner", "mini"], naht=welt) == 0
    create = next(c for c in calls() if c[:2] == ["terminal", "create"])
    assert create[create.index("--worktree") + 1] == "path:D:/ks/Bau_System"
    assert "Set-Location -LiteralPath 'D:/ks/Bau_System'" in create[create.index("--command") + 1]
    assert any(c[:2] == ["repo", "list"] and "mini" in c for c in calls())


def test_beispiel_3_vorpruefung_ersatz_lokal(fern, monkeypatch, capsys):
    ot, welt, repos, _ = fern
    repos("D:/ks/Bau_System", "D:/ks/Bau_System.worktrees/867")
    monkeypatch.setenv("FERN_MODUS", "orca-fehlt")
    assert ot.main(["auf", "2700", "--rechner", "mini"], naht=welt) != 0
    text = capsys.readouterr().err
    assert "mini" in text.lower() and "python scripts/orca_ticket.py" in text
    assert "ssh" not in text.lower()


@pytest.mark.parametrize("rechner", ["mini", "razer"])
def test_beispiel_4_orca_fehler_ersatz(fern, monkeypatch, capsys, rechner):
    ot, welt, repos, _ = fern
    repos("D:/ks/Bau_System")
    monkeypatch.setenv("KAPUTT", "1")
    assert ot.main(["auf", "2700", "--rechner", rechner], naht=welt) != 0
    text = capsys.readouterr().err
    assert "worktree list kaputt" in text
    assert "python scripts/orca_ticket.py" in text
    if rechner == "razer":
        assert 'Ersatz: ssh hansh@razer "set KS_TICKET_WEG=%s&& cd %s && python scripts/orca_ticket.py auf 2700 --starter orca_session_id:sess-mini-1 --ohne-start" und danach `orca agent launch --environment razer --surface chat ...` von Hand' % (ot.fern_weg_wert(), importlib.import_module("test_orca_ticket").RAZER_KLON_DATEN) in text
    else:
        assert "mini" in text.lower() and "ssh" not in text.lower()


def test_beispiel_4_keine_klon_option(fern):
    ot, welt, _, _ = fern
    with pytest.raises(SystemExit) as exc:
        ot.main(["auf", "2700", "--rechner", "mini", "--klon", "D:/ks/Bau_System"], naht=welt)
    assert exc.value.code == 2
