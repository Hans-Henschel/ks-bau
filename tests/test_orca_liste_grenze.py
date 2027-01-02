"""Orca list boundary: real adapters, only the process call is replaced."""
import json
from types import SimpleNamespace

import pytest

from scripts import ks_abgleich_rechner as kar
from scripts import orca_ticket as ot
from scripts import ks_struktur_migration as migration


def _liste(**werte):
    return {"worktrees": [{}] * 200, "truncated": False,
            "hostScope": {"omittedHostIds": []}, **werte}


def _naht(monkeypatch, antworten):
    naht = ot.Naht()
    aufrufe = []
    antworten = iter(antworten)

    def prozess(argv, cwd, **kwargs):
        aufrufe.append(argv)
        return SimpleNamespace(stdout=json.dumps({"ok": True, "result": next(antworten)}))

    monkeypatch.setattr(naht, "prozess", prozess)
    return naht, aufrufe


@pytest.mark.parametrize("selektor", [(), ("--environment", "test-peer")])
def test_worktree_list_traegt_grenze(monkeypatch, selektor):
    # Nearest: test_naht_sitzungen_im_ruft_orca_agent_list_mit_path_selektor.
    # Only this test catches missing/duplicate worktree limits at the real process boundary.
    naht, aufrufe = _naht(monkeypatch, [_liste()])
    assert naht.orca("worktree", "list", *selektor) == _liste()
    assert aufrufe == [[*ot.ORCA_BEFEHL, "worktree", "list", *selektor,
                        "--limit", "100000", "--json"]]
    assert migration.ORCA_LISTE.endswith("--limit " + str(ot.ORCA_LISTEN_GRENZE))


@pytest.mark.parametrize("args", [
    ("worktree", "list", "--limit", "7"),
    ("worktree", "list", "--environment", "test-peer", "--limit=7"),
    ("terminal", "list"), ("agent", "list"), ("repo", "list"),
    ("worktree", "show", "test-id"),
])
def test_eigenes_limit_und_andere_befehle_bleiben(monkeypatch, args):
    # Nearest: test_naht_sitzungen_im_ruft_orca_agent_list_mit_path_selektor.
    # Only this test catches overriding an explicit limit or adding it to unrelated commands.
    naht, aufrufe = _naht(monkeypatch, [{}])
    assert naht.orca(*args) == {}
    assert aufrufe == [[*ot.ORCA_BEFEHL, *args, "--json"]]


@pytest.mark.parametrize("weg", ["orca_liste", "lage_lokal", "lage_fern", "nur_hosts"])
@pytest.mark.parametrize("total,erwartet", [(202, "202"), (None, "unbekannt"),
                                           ("202", "unbekannt"), (True, "unbekannt")])
def test_gekuerzte_liste_bricht_mit_zahlen_ab(monkeypatch, weg, total, erwartet):
    # Nearest: test_lage_gekuerzte_nachlade_liste_bricht_laut_ab / test_truncated_ist_blocker.
    # Those check the abort, not delivered/total counts or unchanged host-only messages.
    daten = _liste(truncated=True)
    if total is not None:
        daten["totalCount"] = total
    antworten = [daten]
    if weg in ("lage_fern", "nur_hosts"):
        lokal = _liste(worktrees=[], hostScope={"omittedHostIds": ["test-host"],
                        "omittedHostSelectors": [{"hostId": "test-host",
                                                  "selector": "--environment test-peer"}]})
        antworten = [lokal, daten]
    naht, aufrufe = _naht(monkeypatch, antworten)
    funktion = ot.orca_liste if weg in ("orca_liste", "nur_hosts") else ot.lage_eintraege
    with pytest.raises(ot.Abbruch) as exc:
        funktion(naht, "Liste unvollstaendig")
    text = str(exc.value)
    if weg == "nur_hosts":
        assert text == "Liste unvollstaendig"
    else:
        assert text.startswith("Liste unvollstaendig")
        assert text.endswith(f" (200 von {erwartet} Ordnern geliefert)")
    assert len(aufrufe) == (2 if weg == "lage_fern" else 1)


@pytest.mark.parametrize("args", [("worktree", "list"),
    ("worktree", "list", "--environment", "test-peer"),
    ("worktree", "list", "--limit", "7"), ("worktree", "list", "--limit=7"),
    ("terminal", "list"), ("agent", "list"), ("repo", "list")])
def test_fern_naht_des_abgleichs_traegt_grenze(monkeypatch, args):
    # Nearest: test_fern_klon_nicht_bestimmbar; it replaces the Orca adapter.
    # Only this test catches the real FernNaht omitting/duplicating worktree limits.
    aufrufe = []

    def kind(argv, *a, **kw):
        aufrufe.append(argv)
        return 0, json.dumps({"ok": True, "result": _liste()})

    monkeypatch.setattr(kar, "_kind", kind)
    assert kar._FernNaht(("test-orca",)).orca(*args) == _liste()
    zusatz = ["--limit", "100000"] if args[:2] == ("worktree", "list") and len(args) in (2, 4) and "--limit" not in args and not any(a.startswith("--limit=") for a in args) else []
    assert aufrufe == [["test-orca", *args, *zusatz, "--json"]]
