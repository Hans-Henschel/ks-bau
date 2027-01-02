"""GL-23 E2b: scripts/set_phase_prom.py -- GitHub-Lese-Programm (gh ueber die Naht gh(*args))."""
import ast
import json
import sys
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[1]
for _p in (str(_REPO), str(_REPO / "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import set_phase_prom


def _lauf(ticket="ticket/3600-x", status="in_progress", workflow="ks-vortest", event="push"):
    return {"headBranch": ticket, "status": status, "workflowName": workflow, "event": event}


class _Gh:
    """Attrappe fuer `gh(*args)`: gibt je (Befehl, Unterbefehl) den vorbereiteten JSON-Text zurueck."""

    def __init__(self, tickets=(), laeufe=(), fehler=None):
        self.tickets = [{"number": n} for n in tickets]
        self.laeufe = list(laeufe)
        self.fehler = fehler
        self.aufrufe = []

    def __call__(self, *args):
        self.aufrufe.append(args)
        if self.fehler:
            raise SystemExit(self.fehler)
        if args[:2] == ("issue", "list"):
            return json.dumps(self.tickets)
        if args[:2] == ("run", "list"):
            return json.dumps(self.laeufe)
        raise AssertionError(f"unerwarteter gh-Aufruf {args}")


@pytest.fixture()
def ordner(tmp_path, monkeypatch):
    ziel = tmp_path / "textfile"
    ziel.mkdir()
    monkeypatch.setenv("KS_TOR_TEXTFILE_DIR", str(ziel))
    return ziel


def _text(ordner: Path) -> str:
    return (ordner / "ks_set_extern.prom").read_text(encoding="ascii")


def test_drei_tickets_mit_marke_drei_zeilen(ordner):
    gh = _Gh(tickets=(482, 483, 484))
    assert set_phase_prom.lauf(gh, trocken=False, jetzt=1796419000.9) == 0
    text = _text(ordner)
    for nr in (482, 483, 484):
        assert f'ks_set_wartet_auf_hans{{set="ticket-{nr}"}} 1' in text
    assert text.count('ks_set_wartet_auf_hans{') == 3
    assert "ks_set_extern_stand_zeitpunkt_sekunden 1796419000\n" in text
    assert "# TYPE ks_set_wartet_auf_hans gauge" in text
    assert text.endswith("\n") and "\r" not in text
    assert list(ordner.glob("*.tmp")) == []


def test_ci_zweige_und_ausschluesse(ordner, capsys):
    laeufe = [
        _lauf("ticket/3600-x", "in_progress", "ks-vortest", "push"),
        _lauf("ticket/3601-y", "queued", "ks-tests-pc", "pull_request"),
        _lauf("ticket/3602-y", "queued", "ks-papier", "pull_request"),
        _lauf("ticket/3603-y", "queued", "ks-gate-push", "pull_request"),
        _lauf("ticket/3604-z", "in_progress", "ks-tests-pc", "workflow_dispatch"),
        _lauf("mergify/merge-queue/abc", "in_progress", "ks-tests-pc", "merge_group"),
        _lauf("main", "in_progress", "ks-tests-pc", "push"),
        _lauf("ticket/3605-fertig", "completed", "ks-vortest", "push"),
    ]
    assert set_phase_prom.lauf(_Gh(laeufe=laeufe), trocken=False) == 0
    text = _text(ordner)
    assert 'ks_set_ci_laeuft{set="ticket-3600"} 1' in text
    assert 'ks_set_ci_laeuft{set="ticket-3604"} 1' in text  # Handlauf zaehlt
    assert text.count("ks_set_ci_laeuft{") == 2
    for nr in (3601, 3602, 3603, 3605):
        assert f"ticket-{nr}" not in text
    assert "mergify" not in text and "main" not in text
    log = capsys.readouterr().err
    assert "2 Laeufe auf anderen Zweigen" in log
    assert "3 ausgeschlossene Ticket-Laeufe" in log
    assert "ks-papier=1" in log


def test_gh_fehler_laesst_datei_unveraendert(ordner, capsys):
    ziel = ordner / "ks_set_extern.prom"
    ziel.write_text("alt\n", encoding="ascii")
    gh = _Gh(fehler="ABBRUCH: `gh issue list` ohne Antwort nach 60 s (Netz?).")
    assert set_phase_prom.lauf(gh, trocken=False) == 1
    assert ziel.read_text(encoding="ascii") == "alt\n"
    assert list(ordner.glob("*.tmp")) == []
    zeilen = [z for z in capsys.readouterr().err.splitlines() if z.strip()]
    assert len(zeilen) == 1 and "Abfrage fehlgeschlagen" in zeilen[0]


def test_zweiter_aufruf_scheitert_datei_unveraendert(ordner):
    """Alles oder nichts: scheitert erst `run list`, bleibt auch das Ticket-Ergebnis ungeschrieben."""
    class _Halb(_Gh):
        def __call__(self, *args):
            if args[:2] == ("run", "list"):
                raise SystemExit("ABBRUCH: `gh run list` fehlgeschlagen: x")
            return super().__call__(*args)
    assert set_phase_prom.lauf(_Halb(tickets=(1,)), trocken=False) == 1
    assert not (ordner / "ks_set_extern.prom").exists()


def test_ohne_messordner_exit_2(monkeypatch, capsys):
    monkeypatch.delenv("KS_TOR_TEXTFILE_DIR", raising=False)
    gh = _Gh(tickets=(1,))
    assert set_phase_prom.lauf(gh, trocken=False) == 2
    assert gh.aufrufe == []
    assert len([z for z in capsys.readouterr().err.splitlines() if z.strip()]) == 1


def test_ascii_zeilenende_und_escaping():
    text = set_phase_prom.inhalt_bauen([1], [2], 1.0)
    text.encode("ascii")
    assert "\r" not in text
    assert tor_label('a"b') == 'set="a\\"b"'


def tor_label(wert):
    import tor_metrik
    return tor_metrik._label_text([("set", wert)])


def test_genau_1000_tickets_bricht_laut_ab(ordner, capsys):
    gh = _Gh(tickets=range(1, 1001))
    assert set_phase_prom.lauf(gh, trocken=False) == 1
    assert not (ordner / "ks_set_extern.prom").exists()
    assert "LISTE_GRENZE" in capsys.readouterr().err


def test_trocken_schreibt_nichts(ordner, capsys):
    assert set_phase_prom.lauf(_Gh(tickets=(7,)), trocken=True) == 0
    assert 'ks_set_wartet_auf_hans{set="ticket-7"} 1' in capsys.readouterr().out
    assert not (ordner / "ks_set_extern.prom").exists()


def test_waechter_nur_lesende_gh_befehle():
    """Der Quelltext ruft `gh` nur mit `issue list` und `run list` auf (kein Schreib-Befehl)."""
    quelle = (_REPO / "scripts" / "set_phase_prom.py").read_text(encoding="utf-8")
    baum = ast.parse(quelle)
    befehle = set()
    for knoten in ast.walk(baum):
        if isinstance(knoten, ast.Call) and isinstance(knoten.func, ast.Name) and knoten.func.id == "_json_liste":
            texte = tuple(a.value for a in knoten.args[1:3] if isinstance(a, ast.Constant))
            befehle.add(texte)
    assert befehle == {("issue", "list"), ("run", "list")}
    for verboten in ("subprocess", "\"close\"", "\"edit\"", "\"create\"", "\"comment\"", "\"delete\"",
                     "\"api\"", "\"label\"", "--add-label", "--remove-label"):
        assert verboten not in quelle, verboten
