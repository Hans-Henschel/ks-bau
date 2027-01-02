"""Melder F6 über GitHub (W-ABBAU-6): aktive Papiere geschlossener Tickets.

Ersetzt tests/test_docarchiv_nachhut.py (F6 las dort die eingefrorene Ticket-Tabelle).
Im Prozess über die Nähte `gh_fn` und `docs` von `papier_check.check_f6`; der echte
Prozess-Weg steht in tests/test_beispiele_w_abbau_6.py (Beispiel 2).
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import papier_check as rdc  # noqa: E402


def _papier(tmp_path, name, kopf):
    p = tmp_path / name
    p.write_text("# BAUPLAN — T\n\n" + kopf + "\n\n## Ziel\n\nx\n\n**Ticket:** #999\n",
                 encoding="utf-8")
    return str(p)


@pytest.fixture
def papiere(tmp_path):
    return {
        "zu": _papier(tmp_path, "BAUPLAN_ZU.md", "**Ticket:** #1"),
        "offen": _papier(tmp_path, "BAUPLAN_OFFEN.md", "**Ticket:** #2"),
        "gemischt": _papier(tmp_path, "BAUPLAN_GEMISCHT.md", "**Ticket:** #1, #2"),
        "nav": _papier(tmp_path, "BAUPLAN_NAV.md", "> 🧭 **Hauptplan:** x · **Ticket:** #3"),
        "ohne": _papier(tmp_path, "BAUPLAN_OHNE.md", ""),
        "kein_issue": _papier(tmp_path, "MEMO_PR.md", "**Ticket:** #77"),
    }


ANTWORT = [{"number": 1, "state": "CLOSED"}, {"number": 2, "state": "OPEN"},
           {"number": 3, "state": "CLOSED"}]


def test_geschlossen_nennt_papier_offen_und_gemischt_nicht(papiere):
    st, msg, bef = rdc.check_f6(gh_fn=lambda: ANTWORT, docs=list(papiere.values()))
    assert st == "warn", msg
    f6 = {b["datei"].replace("\\", "/").rsplit("/", 1)[-1] for b in bef if b["check"] == "F6"}
    # Kopf-Feld auch in einer `>`-Navigationszeile; Feld nach der ersten `## ` zählt nicht.
    assert f6 == {"BAUPLAN_ZU.md", "BAUPLAN_NAV.md"}
    hinweis = [b for b in bef if b["check"] == "F6-hinweis"]
    assert len(hinweis) == 1 and "#77" in hinweis[0]["detail"]
    assert "5 Papiere mit Ticket-Feld, 1 ohne" in msg


def test_alles_offen_ist_ok(papiere):
    offen = [{"number": n, "state": "OPEN"} for n in (1, 2, 3, 77)]
    st, msg, bef = rdc.check_f6(gh_fn=lambda: offen, docs=list(papiere.values()))
    assert (st, bef) == ("ok", []), msg


@pytest.mark.parametrize("fehler", [RuntimeError("nicht angemeldet"), OSError("kein Netz"),
                                    ValueError("kein JSON")])
def test_jeder_abruffehler_ist_skip_mit_grund(papiere, fehler):
    def gh():
        raise fehler
    st, msg, bef = rdc.check_f6(gh_fn=gh, docs=list(papiere.values()))
    assert st == "skip" and str(fehler) in msg and "übersprungen" in msg and bef == []


@pytest.mark.parametrize("antwort", [{"number": 1}, [{"number": "1", "state": "OPEN"}], [1, 2]])
def test_unerwartete_antwortform_ist_skip(papiere, antwort):
    st, msg, _bef = rdc.check_f6(gh_fn=lambda: antwort, docs=list(papiere.values()))
    assert st == "skip" and "Form" in msg


def test_antwort_am_limit_ist_skip(papiere):
    voll = [{"number": n, "state": "OPEN"} for n in range(1, rdc.F6_GH_LIMIT + 1)]
    st, msg, bef = rdc.check_f6(gh_fn=lambda: voll, docs=list(papiere.values()))
    assert st == "skip" and str(rdc.F6_GH_LIMIT) in msg and bef == []


def test_ohne_ticket_feld_fragt_gh_nicht(papiere):
    def gh():
        raise AssertionError("gh darf ohne Ticket-Feld nicht gefragt werden")
    st, msg, bef = rdc.check_f6(gh_fn=gh, docs=[papiere["ohne"]])
    assert (st, bef) == ("ok", []) and "0 Papiere mit Ticket-Feld, 1 ohne" in msg


def test_archiv_papier_zaehlt_nicht(tmp_path):
    archiv = tmp_path / "_archive"
    archiv.mkdir()
    p = archiv / "BAUPLAN_ALT.md"
    p.write_text("# BAUPLAN — alt\n\n**Ticket:** #1\n\n## Ziel\n", encoding="utf-8")
    st, msg, bef = rdc.check_f6(gh_fn=lambda: ANTWORT, docs=[str(p)])
    assert (st, bef) == ("ok", []), msg


def test_echter_abruf_ohne_gh_im_pfad_ist_skip(papiere, monkeypatch):
    monkeypatch.setenv("PATH", "")
    st, msg, bef = rdc.check_f6(docs=[papiere["zu"]])
    assert st == "skip" and "gh" in msg and bef == []


def test_unlesbares_papier_ist_hinweis_kein_abbruch(papiere, tmp_path):
    kaputt = tmp_path / "BAUPLAN_KAPUTT.md"
    kaputt.write_bytes(b"# BAUPLAN \xff\xfe kaputt\n")
    st, msg, bef = rdc.check_f6(gh_fn=lambda: ANTWORT, docs=[papiere["offen"], str(kaputt)])
    assert st == "warn" and "nicht lesbar" in msg, msg
    assert [b["check"] for b in bef] == ["F6-hinweis"] and "BAUPLAN_KAPUTT.md" in bef[0]["datei"]


def test_json_traegt_f6_status_und_grund(monkeypatch, capsys):
    monkeypatch.setattr(rdc, "run", lambda files=None, *, gate=False: (["x.md"], [], [], []))
    monkeypatch.setattr(rdc, "check_f6", lambda **k: ("skip", "übersprungen — gh fehlt", []))
    assert rdc.main(["--gate", "--json"]) == 0
    import json
    eintraege = json.loads(capsys.readouterr().out)
    status = [e for e in eintraege if e["check"] == "F6-status"]
    assert status == [{"check": "F6-status", "datei": None, "zeile": None,
                       "detail": "übersprungen — gh fehlt", "status": "skip"}]


def test_text_traegt_f6_status_und_grund(monkeypatch, capsys):
    monkeypatch.setattr(rdc, "run", lambda files=None, *, gate=False: (["x.md"], [], [], []))
    monkeypatch.setattr(rdc, "check_f6", lambda **k: ("skip", "übersprungen — gh fehlt", []))
    assert rdc.main(["--gate"]) == 0
    aus = capsys.readouterr().out
    assert "Check F6" in aus and "skip" in aus and "übersprungen — gh fehlt" in aus
