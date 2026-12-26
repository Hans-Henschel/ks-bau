#!/usr/bin/env python3
"""Tests fuer W-FREMDKOPIE-3 (SYS-ZIELBILD-01): scripts/projekt_einrichten.py.

Nie das echte `gh`: subprocess.run im Modul wird durch eine Attrappe ersetzt, das Schlafen ebenso.
"""
import subprocess
import sys
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO / "scripts"))

import projekt_einrichten as pe  # noqa: E402

FEHLT = "GraphQL: Could not resolve to a Repository with the name 'x'. (repository)"


def _p(rc=0, out="", err=""):
    return subprocess.CompletedProcess([], rc, out, err)


class Attrappe:
    """Beantwortet gh-Aufrufe nach Muster; protokolliert jeden Aufruf."""

    def __init__(self, view=None, datei=None, create=None, label=None, edit=None):
        self.aufrufe = []
        self.view = view or _p(1, err=FEHLT)
        self.datei = list(datei if datei is not None else [_p(0, "{}")])
        self.create = create or _p(0)
        self.label = label or _p(0)
        self.edit = edit or _p(0)

    def __call__(self, cmd, **kw):
        assert cmd[0] == "gh"
        self.aufrufe.append(cmd[1:])
        a = cmd[1:]
        if a[:2] == ["repo", "view"]:
            return self.view
        if a[:2] == ["repo", "create"]:
            return self.create
        if a[0] == "api":
            return self.datei.pop(0) if len(self.datei) > 1 else self.datei[0]
        if a[:2] == ["label", "create"]:
            return self.label
        if a[:2] == ["issue", "edit"]:
            return self.edit
        raise AssertionError("unerwarteter gh-Aufruf %r" % (a,))


@pytest.fixture
def lauf(monkeypatch):
    schlaf = []
    monkeypatch.setattr(pe, "schlafen", schlaf.append)

    def los(att, *argumente):
        monkeypatch.setattr(pe.subprocess, "run", att)
        return pe.main(list(argumente) or ["neu-projekt"]), schlaf
    return los


@pytest.mark.parametrize("ticket", [False, True])
def test_kein_wartet_hinweis_und_keine_wartet_marke(lauf, capsys, ticket):
    att = Attrappe()
    argumente = ["neu", "--ticket", "5"] if ticket else ["neu"]
    lauf(att, *argumente)
    ausgabe = capsys.readouterr()
    for verboten in ("WARTET AUF HANS", "wartet-auf-hans", "grund:aktivierung"):
        assert verboten not in ausgabe.out + ausgabe.err
        assert not any(verboten in a for a in att.aufrufe)
    assert "Mergify ist fuer neue Repos automatisch aktiv" in ausgabe.out
    assert "die erste Landung belegt die Warteschlange" in ausgabe.out


@pytest.mark.parametrize("ticket", [False, True])
def test_exit_0_bei_erfolg(lauf, ticket):
    argumente = ["neu", "--ticket", "5"] if ticket else ["neu"]
    rc, _ = lauf(Attrappe(), *argumente)
    assert rc == 0


def test_ticket_setzt_nur_projekt_marke(lauf):
    att = Attrappe()
    lauf(att, "neu", "--ticket", "5")
    assert [a for a in att.aufrufe if a[:2] == ["label", "create"]] == [
        ["label", "create", "projekt:neu", "--force", "-R", "Hans-Henschel/kalter-stern"]
    ]
    assert [a for a in att.aufrufe if a[:2] == ["issue", "edit"]] == [
        ["issue", "edit", "5", "--add-label", "projekt:neu", "-R", "Hans-Henschel/kalter-stern"]
    ]


def test_neuer_name(lauf, capsys):
    att = Attrappe()
    rc, _ = lauf(att)
    out = capsys.readouterr().out
    assert rc == 0
    assert [a[:2] for a in att.aufrufe] == [["repo", "view"], ["repo", "create"], ["api", "repos/Hans-Henschel/neu-projekt/contents/ks-projekt.json"], ["label", "create"]]
    assert att.aufrufe[1] == ["repo", "create", "Hans-Henschel/neu-projekt", "--private",
                              "--template", "Hans-Henschel/ks-fremd-vorlage"]
    assert att.aufrufe[3] == ["label", "create", "projekt:neu-projekt", "--force", "-R",
                              "Hans-Henschel/kalter-stern"]
    assert "https://dashboard.mergify.com/orgs/Hans-Henschel/repos/neu-projekt/queues/status" in out
    assert "WARTET AUF HANS" not in out


def test_vorhandenes_repo(lauf, capsys):
    att = Attrappe(view=_p(0, '{"name":"x"}'))
    rc, _ = lauf(att)
    assert rc == 0
    assert not any(a[:2] == ["repo", "create"] for a in att.aufrufe)
    assert any(a[:2] == ["label", "create"] for a in att.aufrufe)
    assert "uebersprungen" in capsys.readouterr().out


def test_zweiter_lauf_nach_abbruch_setzt_fort(lauf):
    att = Attrappe(datei=[_p(1, err="HTTP 404")])
    rc, _ = lauf(att)
    assert rc == 1
    att2 = Attrappe(view=_p(0, "{}"))
    rc, _ = lauf(att2)
    assert rc == 0


def test_datei_beim_dritten_versuch(lauf):
    att = Attrappe(datei=[_p(1, err="HTTP 404"), _p(1, err="HTTP 404"), _p(0, "{}")])
    rc, schlaf = lauf(att)
    assert rc == 0
    assert sum(1 for a in att.aufrufe if a[0] == "api") == 3
    assert schlaf == [5, 5]


def test_datei_erscheint_nie(lauf, capsys):
    att = Attrappe(datei=[_p(1, err="gh: Not Found (HTTP 404)")])
    rc, schlaf = lauf(att)
    assert rc == 1
    assert sum(1 for a in att.aufrufe if a[0] == "api") == 12
    assert len(schlaf) == 11
    assert not any(a[:2] == ["label", "create"] for a in att.aufrufe)
    assert "zweiter Aufruf" in capsys.readouterr().err


def test_api_anderer_fehler_bricht_sofort(lauf):
    att = Attrappe(datei=[_p(1, err="HTTP 500")])
    rc, schlaf = lauf(att)
    assert rc == 1
    assert sum(1 for a in att.aufrufe if a[0] == "api") == 1
    assert schlaf == []


def test_view_unbekannter_fehler(lauf, capsys):
    att = Attrappe(view=_p(1, err="HTTP 502 bad gateway"))
    rc, _ = lauf(att)
    assert rc == 1
    assert [a[:2] for a in att.aufrufe] == [["repo", "view"]]
    assert "502" in capsys.readouterr().err


def test_create_scheitert(lauf):
    att = Attrappe(create=_p(1, err="boom"))
    rc, _ = lauf(att)
    assert rc == 1
    assert not any(a[0] == "api" for a in att.aufrufe)


def test_label_scheitert(lauf):
    rc, _ = lauf(Attrappe(label=_p(1, err="boom")))
    assert rc == 1


def test_gh_fehlt(lauf, capsys):
    def weg(cmd, **kw):
        raise FileNotFoundError
    rc, _ = lauf(weg)
    assert rc == 1
    assert "nicht gefunden" in capsys.readouterr().err


def test_zeitlimit(lauf, capsys):
    def lang(cmd, **kw):
        raise subprocess.TimeoutExpired(cmd, 60)
    rc, _ = lauf(lang)
    assert rc == 1
    assert "60 s" in capsys.readouterr().err


@pytest.mark.parametrize("name", ["", ".x", "-x", "a b", "a/b", "a;b", "ä"])
def test_ungueltiger_name(lauf, name):
    att = Attrappe()
    rc, _ = lauf(att, name)
    assert rc == 2
    assert att.aufrufe == []


def test_zu_viele_argumente(monkeypatch):
    monkeypatch.setattr(pe.subprocess, "run", lambda *a, **k: pytest.fail("gh gestartet"))
    assert pe.main(["a", "b"]) == 2


def test_ticket_setzt_projekt_marke(lauf):
    # Neuer Vertrag: nur die Projekt-Marke, kein Aktivierungs-Handgriff (#3546).
    att = Attrappe()
    rc, _ = lauf(att, "neu", "--ticket", "5")
    assert rc == 0
    assert ["label", "create", "projekt:neu", "--force", "-R",
            "Hans-Henschel/kalter-stern"] in att.aufrufe
    edits = [a for a in att.aufrufe if a[:2] == ["issue", "edit"]]
    assert edits == [["issue", "edit", "5", "--add-label", "projekt:neu",
                      "-R", "Hans-Henschel/kalter-stern"]]


def test_ohne_ticket_kein_edit_und_befehl_in_der_ausgabe(lauf, capsys):
    att = Attrappe()
    rc, _ = lauf(att, "neu")
    assert rc == 0
    assert not [a for a in att.aufrufe if a[:2] == ["issue", "edit"]]
    assert "projekt_einrichten.py neu --ticket" in capsys.readouterr().out


@pytest.mark.parametrize("argv", [
    ["neu", "--ticket", "abc"],
    ["neu", "--ticket"],
    ["neu", "--ticket", "0"],
    ["neu", "--ticket", "-3"],
    ["neu", "--ticket", "007"],
    ["neu", "--ticket", "5\n"],
    ["neu", "--ticket", ""],
    ["neu", "--ticket", "５"],
    ["neu", "--ticket", "1", "--ticket", "2"],
    ["neu", "--unbekannt"],
])
def test_ungueltiges_ticket_argument_ohne_gh(monkeypatch, argv):
    monkeypatch.setattr(pe.subprocess, "run", lambda *a, **k: pytest.fail("gh gestartet"))
    assert pe.main(argv) == 2


def test_issue_edit_scheitert_exit_1(lauf, capsys):
    att = Attrappe(edit=_p(1, err="boom"))
    rc, _ = lauf(att, "neu", "--ticket", "5")
    assert rc == 1
    assert "boom" in capsys.readouterr().err


def test_projektmarke_scheitert_exit_1_ohne_ticket_edit(lauf, capsys):
    # Der Aktivierungsmarken-Aufruf entfaellt; der verbleibende Markenfehler muss weiter abbrechen.
    att = Attrappe(label=_p(1, err="Projektmarke fehlgeschlagen"))
    rc, _ = lauf(att, "neu", "--ticket", "5")
    assert rc == 1
    assert "Projektmarke fehlgeschlagen" in capsys.readouterr().err
    assert not any(a[:2] == ["issue", "edit"] for a in att.aufrufe)


def test_schreibt_keine_datei(lauf, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    rc, _ = lauf(Attrappe())
    assert rc == 0
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("ticket", [False, True])
def test_spiele_hinweis_genau_einmal(lauf, capsys, ticket):
    lauf(Attrappe(), *(["neu", "--ticket", "5"] if ticket else ["neu"]))
    zeile = ('Spiele-Projekt? In ks-projekt.json "spiel": true eintragen. Wissens-Sammlung: '
             "https://github.com/Hans-Henschel/kalter-stern/blob/main/docs/referenz/REFERENZ_Spiele-Wissen.md")
    assert capsys.readouterr().out.splitlines().count(zeile) == 1
