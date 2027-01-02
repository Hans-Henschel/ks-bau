"""Werkzeuge finden die Grundkopien am alten und am neuen Ort (W-KSBAU-6 P-B'8-6 Teil 2).

Testgrenze: faengt die falsche Ableitung in den genannten Stellen; faengt nicht fest eingetragene
Pfade ausserhalb des Repos (Aufgaben, Codex-Datei, Freigabelisten). Alles in tmp_path.
"""
import importlib
import json
from pathlib import Path

import pytest

from tests import test_umzug_zwei_orte as zwei

welt, gleich, ordner = zwei.welt, zwei.gleich, zwei.ordner

REPO = Path(__file__).resolve().parents[1]

import cockpit_eingabe  # noqa: E402
import ks_abgleich_rechner as kar  # noqa: E402
import ks_aussen_bindungen  # noqa: E402
import ks_ort_abgleich  # noqa: E402
import messdaten_raeumen as mr  # noqa: E402
import orca_ticket as ot  # noqa: E402
import worker_automationen  # noqa: E402
import worker_tafel  # noqa: E402
import wurzeln as w  # noqa: E402


@pytest.fixture
def adapter(monkeypatch):
    monkeypatch.syspath_prepend(str(REPO / "scripts"))
    monkeypatch.syspath_prepend(str(REPO / "scripts" / "hooks"))
    return importlib.import_module("absender_marke_adapter")


def klon(pfad):
    ordner(pfad, ".git")
    return Path(pfad)


def _werkzeug_klon(welt, lage):
    return klon(welt.ort / "ks-bau" / "_haupt" if lage == "neu" else welt.ablage / "ks-bau" / "_haupt")


def _worker(welt, monkeypatch, lage):
    soll = _werkzeug_klon(welt, lage)
    monkeypatch.setattr(worker_tafel, "systemorte_gemeldet", w.systemorte)
    return worker_automationen._klon_pfad(), soll


def _symbol(welt, monkeypatch, lage):
    soll = _werkzeug_klon(welt, lage)
    monkeypatch.setenv("LOCALAPPDATA", str(welt.ort / "lokal"))
    return cockpit_eingabe.symbol_ziele()[1].parents[1], soll


def _abgleich(welt, monkeypatch, lage):
    soll = _werkzeug_klon(welt, lage)
    return ks_ort_abgleich.werkzeug_klon(w.systemorte(system_ort=str(welt.ort), env={})), soll


def _handgriff(welt, monkeypatch, lage):
    soll = _werkzeug_klon(welt, lage)
    zeilen = ks_ort_abgleich.handgriffe(str(welt.ort), "<ZIEL>", [], str(welt.ort / "Bau_System"))
    text = next(z["vorbereitet"] for z in zeilen if "codex_haken_einrichten" in z["befehl"])
    orte = (welt.ablage / "ks-bau" / "_haupt", welt.ort / "ks-bau" / "_haupt")
    treffer = [p for p in orte if ks_ort_abgleich.ort_win(str(p)) in text]
    assert len(treffer) == 1, text
    return treffer[0], soll


def _haken(welt, monkeypatch, lage):
    """Der Sammler liest die Haken-Datei der Werkzeug-Kopie: nur dort liegt eine."""
    soll = _werkzeug_klon(welt, lage)
    ordner(soll, ".claude")
    (soll / ".claude" / "settings.json").write_text(json.dumps({"hooks": {}}), encoding="utf-8")
    frage = {"id": "haken:probe", "ort": None, "basis": "klon", "benutzer": False, "klon": list(w.KLON_PAAR),
             "marken": ["scripts/hooks/probe.py"],
             "erwartet": [{"name": "probe.py", "ereignis": "PreToolUse", "skript": "probe.py"}]}
    fragen = {"programme": [], "befehle": [], "aufgaben": [], "pfade": [], "einstellungen": [],
              "ablage": False, "anmeldung": [], "haken": [frage]}
    zeile = kar.sammle(fragen, wurzel=str(REPO))[-1]
    # Ohne den Zusatz "(Datei fehlt)" wurde die Datei am richtigen Ort gelesen.
    return zeile["ist"], "fehlt: probe.py"


def _rts_br_umgebung(welt, monkeypatch, lage):
    """Die Fremd-Ablage bleibt am alten Namen, auch wenn die Papier-Grundkopie umbenannt ist."""
    haupt = welt.ort / "kalter-stern" / "_haupt" if lage == "neu" else welt.ort / "Bau_System"
    monkeypatch.setattr(ks_aussen_bindungen.wurzeln, "_BAU_SYSTEM_MAIN_ROOT", haupt.as_posix())
    return ks_aussen_bindungen._fremd_venv(None), welt.ablage / "RTS-BR" / "_jev_venv"


def _rts_br_mit_hauptordner(welt, monkeypatch, lage):
    """`--hauptordner` auf die umbenannte Grundkopie nennt dieselbe Ablage."""
    haupt = welt.ort / "kalter-stern" / "_haupt" if lage == "neu" else welt.ort / "Bau_System"
    return ks_aussen_bindungen._fremd_venv(str(haupt)), welt.ablage / "RTS-BR" / "_jev_venv"


def _raeum_quelle(welt, monkeypatch, lage):
    """Der leere Rest des alten Projekt-Ordners haelt nicht an; Quelle ist die umbenannte Grundkopie."""
    soll = _werkzeug_klon(welt, lage)
    ordner(welt.ablage, "ks-bau")
    klon(welt.ablage / "RTS-BR" / "_haupt")

    def repo_name(pfad):
        if not Path(pfad, ".git").is_dir():
            raise mr.NichtPruefbar("Grundkopie fehlt")
        return "Hans-Henschel/" + Path(pfad).parent.name

    monkeypatch.setattr(mr, "_repo_name", repo_name)
    tickets, repos, *_ = mr.umgebung(gh=lambda _: [])
    _, alle = mr.zusatzquellen(tickets, repos)
    treffer = [p for p, name in alle if name == "Hans-Henschel/ks-bau"]
    assert len(treffer) == 1, alle
    return treffer[0], soll


def _eltern_ordner(welt, monkeypatch, lage):
    """Ein Orca-Rest ohne Ordner am anderen Ort zaehlt nicht gegen den lebenden."""
    orte = {"alt": welt.dach / "5", "neu": welt.ort / "ks-bau" / "5"}
    eintraege = [{"id": name, "path": str(pfad), "repoId": "r", "hostId": "local",
                  "branch": "refs/heads/ticket/5-x"} for name, pfad in orte.items()]
    ordner(orte[lage])
    return ot.github_eltern_ordner(5, eintraege, welt.dach), "id:" + lage


# `_eltern_ordner` am neuen Ort prueft `test_umzug_zwei_orte::test_eltern_ordner_an_beiden_orten`.
@pytest.mark.parametrize("werkzeug, lage", [
    (werkzeug, lage)
    for werkzeug in (_worker, _symbol, _abgleich, _handgriff, _haken, _rts_br_umgebung,
                     _rts_br_mit_hauptordner, _raeum_quelle, _eltern_ordner)
    for lage in ("alt", "neu") if (werkzeug, lage) != (_eltern_ordner, "neu")])
def test_werkzeuge_finden_die_umbenannte_werkzeug_kopie(welt, monkeypatch, werkzeug, lage):
    ist, soll = werkzeug(welt, monkeypatch, lage)
    if isinstance(soll, Path):
        assert gleich(ist, soll)
    else:
        assert ist == soll


def arbeitsbaum(grundkopie, ziel):
    """Arbeitsordner der Grundkopie, ohne git-Kindprozess."""
    ablage = ordner(grundkopie, ".git", "worktrees", ziel.name)
    (ablage / "commondir").write_text("../..", encoding="utf-8")
    ordner(ziel)
    (ziel / ".git").write_text("gitdir: %s\n" % ablage.as_posix(), encoding="utf-8")
    return ziel


@pytest.mark.parametrize("lage", ["alt", "neu"])
@pytest.mark.parametrize("projekt", ["ks-bau", "kalter-stern"])
def test_absender_marke_erkennt_umbenannte_grundkopien(welt, adapter, monkeypatch, projekt, lage):
    for name in ("KS_MAIN_ROOT", "MAIN_ROOT", "KS_FREMD_ABLAGE"):
        monkeypatch.delenv(name, raising=False)
    alt = welt.ablage / "ks-bau" / "_haupt" if projekt == "ks-bau" else welt.ort / "Bau_System"
    grund = klon(welt.ort / projekt / "_haupt" if lage == "neu" else alt)
    baum = arbeitsbaum(grund, welt.ort / "baum" / "7")
    fremd = arbeitsbaum(klon(welt.ort / "anderes" / "_haupt"), welt.ort / "baum" / "8")
    assert adapter._bau_system(baum) is True
    assert adapter._bau_system(fremd) is False


@pytest.mark.parametrize("lage", ["beide_neu", "nur_ks_bau_neu", "nur_kalter_stern_neu", "beide_alt"])
@pytest.mark.parametrize("aufruf", ["ks-bau", "kalter-stern"])
def test_absender_marke_ohne_ortsvariable(welt, adapter, monkeypatch, aufruf, lage):
    for name in ("KS_SYSTEM_ORT", "KS_MAIN_ROOT", "MAIN_ROOT", "KS_FREMD_ABLAGE"):
        monkeypatch.delenv(name, raising=False)
    orte = {"ks-bau": welt.ablage / "ks-bau" / "_haupt", "kalter-stern": welt.ort / "Bau_System"}
    umbenannt = {"beide_neu": ("ks-bau", "kalter-stern"), "nur_ks_bau_neu": ("ks-bau",),
                 "nur_kalter_stern_neu": ("kalter-stern",), "beide_alt": ()}
    for projekt in umbenannt[lage]:
        orte[projekt] = welt.ort / projekt / "_haupt"
    baeume = [arbeitsbaum(klon(pfad), welt.ort / "baum" / projekt) for projekt, pfad in orte.items()]
    fremd = arbeitsbaum(klon(welt.ort / "anderes" / "_haupt"), welt.ort / "baum" / "8")
    monkeypatch.setattr(adapter, "__file__", str(orte[aufruf] / "scripts" / "hooks" / "absender_marke_adapter.py"))
    for baum in baeume:
        assert adapter._bau_system(baum) is True, baum
    assert adapter._bau_system(fremd) is False


def test_belegter_rest_sperrt_weiter(welt, monkeypatch):
    _werkzeug_klon(welt, "neu")
    ordner(welt.ablage, "ks-bau", "inhalt")
    klon(welt.ablage / "RTS-BR" / "_haupt")

    def repo_name(pfad):
        if not Path(pfad, ".git").is_dir():
            raise mr.NichtPruefbar("Grundkopie fehlt")
        return "Hans-Henschel/" + Path(pfad).parent.name

    monkeypatch.setattr(mr, "_repo_name", repo_name)
    with pytest.raises(mr.NichtPruefbar):
        mr.umgebung(gh=lambda _: [])
