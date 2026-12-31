"""Umschalten, wo neue Ticket-Ordner entstehen, mit Rueckweg (`scripts/ks_struktur_migration.py`).

Testgrenze: faengt halbes Umstellen, falsche Pfade und Wirkung ohne Freigabe; faengt nicht die
installierte Orca-Fassung (dafuer das Probe-Ticket) und andere Rechner. Alles in tmp_path mit gesetztem
KS_SYSTEM_ORT und einer nachgebauten Orca, die Aufrufe mitschreibt und ihren Zustand haelt.
"""
import json
import os

import pytest

import ks_struktur_migration as sm
from tests import test_umzug_zwei_orte as zwei_orte
from tests.test_umzug_zwei_orte import gleich, ordner, schalter

welt = zwei_orte.welt          # Fixture: `tmp_path` als <Ort> mit gesetztem KS_SYSTEM_ORT


class Orca:
    """Nachgebaute Orca: nur die drei benutzten Befehle, Antwort-Form wie gemessen."""

    def __init__(self, welt):
        klon = ordner(welt.ablage, "ks-bau", "_haupt")
        self.welt = welt
        self.aufrufe = []
        self.stand_beim_setzen = []
        self.schluckt = False                       # meldet Erfolg, setzt aber nichts
        self.setups = [
            {"id": "fern", "projectId": "p", "hostId": "anderer", "path": str(klon), "setupState": "ready"},
            {"id": "s-bau", "projectId": "p", "hostId": "local", "path": str(klon), "setupState": "ready"},
            {"id": "s-papier", "projectId": "q", "hostId": "local", "path": str(welt.ort / "Bau_System"),
             "setupState": "ready"},
        ]
        self.ordner = [str(klon), str(welt.dach / "7")]

    def orca(self, *args):
        self.aufrufe.append(args)
        if args == ("project", "setups"):
            return {"setups": [dict(e) for e in self.setups]}
        if args == ("worktree", "list"):
            return {"worktrees": [{"id": "w%d" % i, "path": p, "hostId": "local"}
                                  for i, p in enumerate(self.ordner)],
                    "truncated": False, "hostScope": {"omittedHostIds": []}}
        assert args[:3] == ("project", "setup-update", "--setup") and args[4] == "--worktree-base-path", args
        self.stand_beim_setzen.append(eintrag(self.welt, "ks-bau"))
        if not self.schluckt:
            next(e for e in self.setups if e["id"] == args[3])["worktreeBasePath"] = args[5]
        return {"setup": {}}

    def basis(self, kennung="s-bau"):
        return next(e for e in self.setups if e["id"] == kennung).get("worktreeBasePath")

    def setzungen(self):
        return [a for a in self.aufrufe if a[:2] == ("project", "setup-update")]


def datei(welt, projekt):
    return welt.ort / "_betrieb" / "umzug" / (projekt + ".json")


def eintrag(welt, projekt):
    pfad = datei(welt, projekt)
    return pfad.read_text(encoding="utf-8") if pfad.exists() else None


def wert(welt, projekt):
    return json.loads(eintrag(welt, projekt))


def soll(projekt, neue_ordner):
    return {"version": 1, "projekt": projekt, "neue_ordner": neue_ordner}


def lauf(orca, *argv):
    return sm.main(list(argv), naht=orca)


def text(capsys):
    erfasst = capsys.readouterr()
    return (erfasst.out + erfasst.err).replace("\\", "/")


def test_umstellen_setzt_basis_und_eintrag(welt):
    orca = Orca(welt)
    assert lauf(orca, "pruefen") == 0
    assert lauf(orca, "umstellen", "--projekt", "ks-bau", "--ja-echt") == 0
    (aufruf,) = orca.setzungen()
    assert aufruf[3] == "s-bau" and gleich(aufruf[5], welt.ort / "ks-bau")
    assert gleich(orca.basis(), welt.ort / "ks-bau")
    assert orca.basis("s-papier") is None and orca.basis("fern") is None
    assert wert(welt, "ks-bau") == soll("ks-bau", "neu")
    assert os.listdir(datei(welt, "ks-bau").parent) == ["ks-bau.json"]       # kein Temp-Rest, kein Papier
    assert lauf(orca, "pruefen") == 0
    assert lauf(orca, "umstellen", "--projekt", "ks-bau", "--ja-echt") == 0  # schon neu: keine Wirkung
    assert len(orca.setzungen()) == 1


def test_halb_gesetzt_wird_erkannt_und_zu_ende_gefuehrt(welt, monkeypatch, capsys):
    orca = Orca(welt)
    neu = str(welt.ort / "ks-bau")

    # Eintrag ohne Basis
    vorher = schalter(welt, "ks-bau").read_text(encoding="utf-8")
    assert lauf(orca, "pruefen", "--projekt", "ks-bau") == 1
    assert lauf(orca, "umstellen", "--projekt", "ks-bau", "--ja-echt") == 0
    assert len(orca.setzungen()) == 1 and gleich(orca.basis(), neu)
    assert eintrag(welt, "ks-bau") == vorher
    assert lauf(orca, "pruefen", "--projekt", "ks-bau") == 0

    # Basis ohne Eintrag: der Eintrag laesst sich beim ersten Anlauf nicht schreiben
    datei(welt, "ks-bau").rename(welt.ort / "weggelegt.json")
    orca.setups[1].pop("worktreeBasePath")
    capsys.readouterr()

    def gesperrt(*a, **k):
        raise PermissionError(13, "verweigert")

    with monkeypatch.context() as mp:
        mp.setattr(os, "replace", gesperrt)
        assert lauf(orca, "umstellen", "--projekt", "ks-bau", "--ja-echt") == 1
    ausgabe = text(capsys)
    assert "umstellen --projekt ks-bau --ja-echt" in ausgabe and "zurueck --projekt ks-bau --ja-echt" in ausgabe
    assert gleich(orca.basis(), neu) and eintrag(welt, "ks-bau") is None
    assert lauf(orca, "pruefen", "--projekt", "ks-bau") == 1
    zahl = len(orca.setzungen())
    assert lauf(orca, "umstellen", "--projekt", "ks-bau", "--ja-echt") == 0
    assert len(orca.setzungen()) == zahl and wert(welt, "ks-bau") == soll("ks-bau", "neu")

    # Orca meldet Erfolg, der gelesene Wert weicht ab: Eintrag bleibt ungeschrieben
    datei(welt, "ks-bau").rename(welt.ort / "weggelegt2.json")
    orca.setups[1].pop("worktreeBasePath")
    orca.schluckt = True
    assert lauf(orca, "umstellen", "--projekt", "ks-bau", "--ja-echt") == 1
    assert eintrag(welt, "ks-bau") is None


def test_zurueck_stellt_alten_ort_her(welt, capsys):
    orca = Orca(welt)
    assert lauf(orca, "zurueck", "--projekt", "ks-bau", "--ja-echt") == 0    # nie umgestellt
    assert orca.setzungen() == [] and eintrag(welt, "ks-bau") is None

    assert lauf(orca, "umstellen", "--projekt", "ks-bau", "--ja-echt") == 0
    neuer_ordner = ordner(welt.ort, "ks-bau", "8")
    assert lauf(orca, "zurueck", "--projekt", "ks-bau", "--ja-echt") == 0
    assert gleich(orca.basis(), welt.dach)
    assert wert(welt, "ks-bau") == soll("ks-bau", "alt")
    assert json.loads(orca.stand_beim_setzen[-1]) == soll("ks-bau", "alt")    # erst Eintrag, dann Basis
    assert neuer_ordner.is_dir()
    assert lauf(orca, "pruefen", "--projekt", "ks-bau") == 0

    # unbrauchbarer Eintrag, dritter Pfad und verschachtelte Ordner sperren den Rueckweg nicht
    schalter(welt, "ks-bau", "kaputter-inhalt")
    orca.setups[1]["worktreeBasePath"] = str(welt.ort / "woanders")
    orca.ordner = [str(welt.dach / "Bau_System" / "7")]
    capsys.readouterr()
    assert lauf(orca, "zurueck", "--projekt", "ks-bau", "--ja-echt") == 0
    assert "kaputter-inhalt" in text(capsys)
    assert gleich(orca.basis(), welt.dach) and wert(welt, "ks-bau") == soll("ks-bau", "alt")


def test_ohne_ja_echt_keine_wirkung(welt, capsys):
    orca = Orca(welt)
    neu = (welt.ort / "ks-bau").as_posix()
    for befehl in (["plan"], ["umstellen", "--projekt", "ks-bau"], ["umstellen", "--projekt", "kalter-stern"]):
        assert lauf(orca, *befehl) == 0
    assert neu in text(capsys)
    assert orca.setzungen() == [] and not (welt.ort / "_betrieb").exists()

    assert lauf(orca, "umstellen", "--projekt", "ks-bau", "--ja-echt") == 0
    stand = (eintrag(welt, "ks-bau"), orca.basis(), len(orca.setzungen()))
    capsys.readouterr()
    assert lauf(orca, "zurueck", "--projekt", "ks-bau") == 0
    assert welt.dach.as_posix() in text(capsys)
    assert (eintrag(welt, "ks-bau"), orca.basis(), len(orca.setzungen())) == stand


def test_vorbedingung_fehlt_bricht_vor_wirkung_ab(welt, monkeypatch):
    def ohne_wirkung(orca, fall):
        vorher = (eintrag(welt, "ks-bau"), orca.basis())
        for argv in (["umstellen", "--projekt", "ks-bau", "--ja-echt"], ["plan", "--projekt", "ks-bau"]):
            assert lauf(orca, *argv) == 2, fall
        assert orca.setzungen() == [] and (eintrag(welt, "ks-bau"), orca.basis()) == vorher, fall

    def faelle():
        yield "verschachtelt", lambda o: o.ordner.append(str(welt.dach / "Bau_System" / "9"))
        yield "kein flacher Ordner", lambda o: o.ordner.remove(str(welt.dach / "7"))
        yield "dritter Pfad", lambda o: o.setups[1].update(worktreeBasePath=str(welt.ort / "woanders"))
        yield "kein lokaler Eintrag", lambda o: o.setups.pop(1)
        yield "zwei lokale Eintraege", lambda o: o.setups.append(dict(o.setups[1], id="zweit"))
        yield "Setups unlesbar", lambda o: o.setups[1].pop("path")
        yield "Basis unlesbar", lambda o: o.setups[1].update(worktreeBasePath=7)
        yield "Liste unlesbar", lambda o: o.ordner.append(None)

    for fall, stoeren in faelle():
        orca = Orca(welt)
        stoeren(orca)
        if fall == "kein lokaler Eintrag":
            assert lauf(orca, "umstellen", "--projekt", "ks-bau", "--ja-echt") == 2
            assert orca.setzungen() == [] and eintrag(welt, "ks-bau") is None
        else:
            ohne_wirkung(orca, fall)

    with monkeypatch.context() as mp:
        mp.setenv("KS_TICKET_WORKTREES", str(ordner(welt.ort, "eigene-basis")))
        ohne_wirkung(Orca(welt), "Basis weicht vom Dach ab")
    with monkeypatch.context() as mp:
        mp.delenv("KS_SYSTEM_ORT")
        ohne_wirkung(Orca(welt), "keine Orts-Einstellung")

    schalter(welt, "ks-bau", "kaputt")
    ohne_wirkung(Orca(welt), "Eintrag unbrauchbar")
    assert lauf(Orca(welt), "pruefen") == 2


def test_papier_projekt_laesst_orca_unberuehrt(welt):
    orca = Orca(welt)
    assert lauf(orca, "umstellen", "--projekt", "kalter-stern", "--ja-echt") == 0
    assert wert(welt, "kalter-stern") == soll("kalter-stern", "neu")
    assert eintrag(welt, "ks-bau") is None
    assert lauf(orca, "pruefen", "--projekt", "kalter-stern") == 0
    assert lauf(orca, "zurueck", "--projekt", "kalter-stern", "--ja-echt") == 0
    assert wert(welt, "kalter-stern") == soll("kalter-stern", "alt")
    assert orca.aufrufe == []
    assert not (welt.ort / "kalter-stern").exists()


@pytest.fixture(autouse=True)
def _ohne_echte_orca(monkeypatch):
    """Ein Lauf ohne uebergebene Naht waere ein echter Orca-Aufruf."""
    monkeypatch.setattr(sm.ot, "ORCA_BEFEHL", ("orca-im-test-gesperrt",))
