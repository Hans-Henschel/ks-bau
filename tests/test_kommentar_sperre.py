"""Skript `scripts/kommentar_sperre.py`: die gh-Grenze (`subprocess.run`) ist ersetzt, kein Netz."""

# Rückverfolgung: test_andere_sperrart_wird_nur_gemeldet | Plan, FS-6 | „Dasselbe gilt für eine andere Sperr-Art als `collaborators_only`, egal wie lange sie noch gilt: Exit 1, nichts überschreiben.“
# Rückverfolgung: test_genug_rest_schreibt_nichts | Plan, FS-6 | „gilt die Sperre noch **150 Tage** oder länger, nichts tun“
# Rückverfolgung: test_wenig_rest_erneuert_und_liest_nach | Plan, Beispiel 15 | „dann gilt sie danach wieder rund sechs Monate“
# Rückverfolgung: test_fehlende_sperre_wird_nur_gemeldet | Plan, FS-6 | „Fehlt die Sperre ganz: **nicht** selbst setzen, sondern Exit 1“
# Rückverfolgung: test_fehler_sind_exit_1_mit_grund | Plan, FS-6 | „Jeder Fehler: Exit 1 mit Grund.“
# Rückverfolgung: test_trockenlauf_schreibt_nie | Plan, FS-6 Tests | „Trockenlauf schreibt nie“

import json
import subprocess
from datetime import UTC, datetime, timedelta

import pytest

from scripts import kommentar_sperre as ks

JETZT = datetime(2027, 1, 10, 12, 0, tzinfo=UTC)
PFAD = "repos/Hans-Henschel/ks-bau/interaction-limits"


def _sperre(tage, limit="collaborators_only"):
    bis = (JETZT + timedelta(days=tage)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return json.dumps({"limit": limit, "origin": "repository", "expires_at": bis})


class Gh:
    """Attrappe an der Prozess-Grenze: liefert die Antworten der Reihe nach und merkt sich jeden Aufruf."""

    def __init__(self, *antworten):
        self.antworten = list(antworten)
        self.aufrufe = []

    def __call__(self, argv, **kwargs):
        self.aufrufe.append(list(argv))
        a = self.antworten.pop(0)
        if isinstance(a, BaseException):
            raise a
        if isinstance(a, str):
            a = (0, a, "")
        return subprocess.CompletedProcess(argv, *a)

    @property
    def schreiben(self):
        return [a for a in self.aufrufe if "PUT" in a]


def _lauf(monkeypatch, capsys, antworten, *args):
    gh = Gh(*antworten)
    monkeypatch.setattr(ks.subprocess, "run", gh)
    rc = ks.main(["--json", *args], jetzt=JETZT)
    ausgabe = capsys.readouterr()
    return rc, json.loads(ausgabe.out), ausgabe.err, gh


@pytest.mark.parametrize("tage", [151, 150])
def test_genug_rest_schreibt_nichts(monkeypatch, capsys, tage):
    # Fehler: falsche Schwelle, es wird trotz genug Rest geschrieben.
    rc, teil, _, gh = _lauf(monkeypatch, capsys, [_sperre(tage)], "--ausfuehren")
    assert rc == 0 and teil["ergebnis"] == "reicht"
    assert gh.aufrufe == [["gh", "api", PFAD]]


def test_wenig_rest_erneuert_und_liest_nach(monkeypatch, capsys):
    # Fehler: unter der Schwelle bleibt die Sperre alt, die Werte sind falsch oder niemand liest nach.
    rc, teil, _, gh = _lauf(monkeypatch, capsys, [_sperre(149), _sperre(183), _sperre(183)], "--ausfuehren")
    assert rc == 0 and teil["ergebnis"] == "erneuert"
    assert teil["gueltig_bis"] == json.loads(_sperre(183))["expires_at"]
    assert gh.aufrufe == [["gh", "api", PFAD],
                          ["gh", "api", "--method", "PUT", PFAD,
                           "-f", "limit=collaborators_only", "-f", "expiry=six_months"],
                          ["gh", "api", PFAD]]


@pytest.mark.parametrize("antwort", ["{}", _sperre(-1)])
def test_fehlende_sperre_wird_nur_gemeldet(monkeypatch, capsys, antwort):
    # Fehler: eine fehlende oder abgelaufene Sperre wird selbst gesetzt oder gilt als Erfolg.
    rc, teil, err, gh = _lauf(monkeypatch, capsys, [antwort], "--ausfuehren")
    assert rc == 1 and teil["ergebnis"] == "fehler"
    assert "Hans" in teil["text"] and "Hans" in err
    assert len(gh.aufrufe) == 1 and gh.schreiben == []


@pytest.mark.parametrize("args", [("--ausfuehren",), ()])
@pytest.mark.parametrize("tage", [170, 149])
def test_andere_sperrart_wird_nur_gemeldet(monkeypatch, capsys, tage, args):
    # Fehler: eine andere Sperr-Art gilt als ausreichend oder wird ueberschrieben.
    rc, teil, err, gh = _lauf(monkeypatch, capsys, [_sperre(tage, "contributors_only")], *args)
    assert rc == 1 and teil["ergebnis"] == "fehler"
    for wort in ("contributors_only", "zuerst Hans fragen"):
        assert wort in teil["text"] and wort in err
    assert gh.aufrufe == [["gh", "api", PFAD]]


@pytest.mark.parametrize("antworten,grund", [
    ([(1, "", "HTTP 403 verweigert")], "HTTP 403 verweigert"),
    ([FileNotFoundError("gh fehlt")], "gh fehlt"),
    ([subprocess.TimeoutExpired("gh", 30)], "30"),
    (["kein json"], "JSON"),
    (["[1]"], "Objekt"),
    (['{"limit": "collaborators_only"}'], "expires_at"),
    (['{"limit": "collaborators_only", "expires_at": "2027-06-28T10:00:00"}'], "expires_at"),
    (['{"limit": "collaborators_only", "expires_at": null}'], "expires_at"),
    (['{"limit": "collaborators_only", "expires_at": 1814176000}'], "expires_at"),
    (['{"expires_at": "2027-06-28T10:00:00Z"}'], "limit"),
    (['{"limit": null, "expires_at": "2027-06-28T10:00:00Z"}'], "limit"),
    (['{"limit": 1, "expires_at": "2027-06-28T10:00:00Z"}'], "limit"),
    ([_sperre(149), _sperre(183), '{"limit": "collaborators_only", "expires_at": null}'], "Nachlesen"),
    ([_sperre(149), _sperre(183), '{"limit": "collaborators_only", "expires_at": 1814176000}'], "Nachlesen"),
    ([_sperre(149), _sperre(183), '{"expires_at": "2027-06-28T10:00:00Z"}'], "Nachlesen"),
    ([_sperre(149), (1, "", "Schreiben verweigert")], "Schreiben verweigert"),
    ([_sperre(149), _sperre(183), _sperre(149)], "Nachlesen"),
    ([_sperre(149), _sperre(183), _sperre(183, "contributors_only")], "Nachlesen"),
    ([_sperre(149), _sperre(183), "{}"], "Nachlesen"),
    (['{"limit": "collaborators_only", "expires_at": "0001-01-01T00:00:00+14:00"}'], "expires_at"),
    (['{"limit": "collaborators_only", "expires_at": "9999-12-31T23:59:59-14:00"}'], "expires_at"),
    # Eigene ids: die Antworten selbst sind zu lang fuer den Testnamen.
    pytest.param(['{"limit": %s}' % ("1" * 5000)], "JSON", id="riesenzahl"),
    pytest.param(["[" * 100000], "JSON", id="tief-verschachtelt"),
    ([_sperre(183, "\ud800")], "zuerst Hans fragen"),
])
def test_fehler_sind_exit_1_mit_grund(monkeypatch, capsys, antworten, grund):
    # Fehler: ein gescheiterter Aufruf oder ein unbrauchbares Nachlesen endet still oder mit Exit 0.
    rc, teil, err, _ = _lauf(monkeypatch, capsys, antworten, "--ausfuehren")
    assert rc == 1 and teil["ergebnis"] == "fehler"
    assert grund in teil["text"] and grund in err


@pytest.mark.parametrize("antwort,rc_soll,ergebnis", [
    (_sperre(149), 0, "wuerde-erneuern"),
    (_sperre(151), 0, "reicht"),
    ("{}", 1, "fehler"),
])
def test_trockenlauf_schreibt_nie(monkeypatch, capsys, antwort, rc_soll, ergebnis):
    # Fehler: ohne --ausfuehren geht ein schreibender Aufruf hinaus.
    rc, teil, _, gh = _lauf(monkeypatch, capsys, [antwort])
    assert rc == rc_soll and teil["ergebnis"] == ergebnis and teil["ausfuehren"] is False
    assert len(gh.aufrufe) == 1 and gh.schreiben == []
