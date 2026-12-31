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
    """Nachgebaute Orca: nur die drei benutzten Befehle, Antwort-Form wie gemessen. Jeder Aufruf muss
    auf den eigenen Rechner zielen (`--environment local`), das Setzen zusaetzlich `--host local`."""

    def __init__(self, welt):
        klon = ordner(welt.ablage, "ks-bau", "_haupt")
        self.welt = welt
        self.aufrufe = []
        self.stand_beim_setzen = []
        self.schluckt = False                       # meldet Erfolg, setzt aber nichts
        self.aus = None                             # "stumm" (keine Antwort) | "unbrauchbar"
        self.setups = [                             # dieselbe Setup-Id auf zwei Rechnern
            {"id": "s-bau", "projectId": "p", "hostId": "anderer", "path": str(klon), "setupState": "ready"},
            {"id": "s-bau", "projectId": "p", "hostId": "local", "path": str(klon), "setupState": "ready"},
            {"id": "s-papier", "projectId": "q", "hostId": "local", "path": str(welt.ort / "Bau_System"),
             "setupState": "ready"},
        ]
        self.ordner = [str(klon), str(welt.dach / "7")]

    def orca(self, *args):
        assert args[-2:] == ("--environment", "local"), args
        args = args[:-2]
        self.aufrufe.append(args)
        if self.aus == "stumm":
            raise sm.ot.OrcaAusfall("antwortet nicht")
        if self.aus == "unbrauchbar":
            return {"setups": "?"}
        if args == ("project", "setups"):
            return {"setups": [dict(e) if isinstance(e, dict) else e for e in self.setups]}
        if args == ("worktree", "list"):
            return {"worktrees": [{"id": "w%d" % i, "path": p, "hostId": "local"}
                                  for i, p in enumerate(self.ordner)],
                    "truncated": False, "hostScope": {"omittedHostIds": []}}
        assert args[:3] == ("project", "setup-update", "--setup") and args[4] == "--worktree-base-path", args
        assert args[6:] == ("--host", "local"), args
        self.stand_beim_setzen.append(eintrag(self.welt, "ks-bau"))
        if not self.schluckt:
            self.setup(args[3])["worktreeBasePath"] = args[5]
        return {"setup": {}}

    def setup(self, kennung="s-bau", host="local"):
        return next(e for e in self.setups if e["id"] == kennung and e["hostId"] == host)

    def basis(self, kennung="s-bau", host="local"):
        return self.setup(kennung, host).get("worktreeBasePath")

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
    assert orca.basis("s-papier") is None and orca.basis(host="anderer") is None
    assert wert(welt, "ks-bau") == soll("ks-bau", "neu")
    assert os.listdir(datei(welt, "ks-bau").parent) == ["ks-bau.json"]       # kein Temp-Rest, kein Papier
    assert lauf(orca, "pruefen") == 0
    assert lauf(orca, "umstellen", "--projekt", "ks-bau", "--ja-echt") == 0  # schon neu: keine Wirkung
    assert len(orca.setzungen()) == 1


def test_halb_gesetzt_wird_erkannt_und_zu_ende_gefuehrt(welt, monkeypatch, capsys):
    orca = Orca(welt)
    neu = str(welt.ort / "ks-bau")

    # Eintrag ohne Basis
    schalter(welt, "ks-bau")
    assert lauf(orca, "pruefen", "--projekt", "ks-bau") == 1
    assert lauf(orca, "umstellen", "--projekt", "ks-bau", "--ja-echt") == 0
    assert len(orca.setzungen()) == 1 and gleich(orca.basis(), neu)
    assert wert(welt, "ks-bau") == soll("ks-bau", "neu")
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

    # Basis steht schon auf neu: es fehlt nur der Eintrag, das Orts-Muster wird nicht mehr gemessen
    orca.schluckt = False
    orca.setup()["worktreeBasePath"] = neu
    orca.ordner = [str(welt.dach / "Bau_System" / "9")]
    zahl = len(orca.setzungen())
    assert lauf(orca, "plan", "--projekt", "ks-bau") == 0
    assert lauf(orca, "umstellen", "--projekt", "ks-bau", "--ja-echt") == 0
    assert len(orca.setzungen()) == zahl and wert(welt, "ks-bau") == soll("ks-bau", "neu")


def test_zurueck_stellt_alten_ort_her(welt, capsys):
    orca = Orca(welt)
    assert lauf(orca, "zurueck", "--projekt", "ks-bau", "--ja-echt") == 0    # nie umgestellt
    assert orca.setzungen() == [] and eintrag(welt, "ks-bau") is None

    assert lauf(orca, "umstellen", "--projekt", "ks-bau", "--ja-echt") == 0
    neuer_ordner = ordner(welt.ort, "ks-bau", "8")
    assert lauf(orca, "zurueck", "--projekt", "ks-bau", "--ja-echt") == 0
    assert gleich(orca.basis(), welt.dach)
    assert wert(welt, "ks-bau") == soll("ks-bau", "alt")
    # erst Eintrag, dann Basis - noetig, damit der Eintrag auch ohne Orca zurueckgesetzt werden kann
    assert json.loads(orca.stand_beim_setzen[-1]) == soll("ks-bau", "alt")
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

    orca.aus = "stumm"                          # Rueckweg ohne Orca: ohne --ja-echt ebenfalls nur Vorschau
    assert lauf(orca, "zurueck", "--projekt", "ks-bau") == 0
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
        yield "ohne Zustand und Pfad", lambda o: o.setups.append({"id": "x", "hostId": "local"})
        yield "Eintrag ist kein Objekt", lambda o: o.setups.append(None)
        yield "Basis unlesbar",lambda o: o.setups[1].update(worktreeBasePath=7)
        yield "Liste unlesbar", lambda o: o.ordner.append(None)

    for fall, stoeren in faelle():
        orca = Orca(welt)
        stoeren(orca)
        if fall == "kein lokaler Eintrag":
            assert lauf(orca, "umstellen", "--projekt", "ks-bau", "--ja-echt") == 2
            assert orca.setzungen() == [] and eintrag(welt, "ks-bau") is None
        else:
            ohne_wirkung(orca, fall)

    # unvollstaendige Eintraege, die nicht zaehlen: anderer Rechner; lokal, aber nicht bereit
    for fremd in ({"hostId": "anderer"}, {"hostId": "local", "setupState": "not-set-up"}):
        orca = Orca(welt)
        orca.setups.append(fremd)
        assert lauf(orca, "plan", "--projekt", "ks-bau") == 0, fremd

    with monkeypatch.context() as mp:
        mp.setenv("KS_TICKET_WORKTREES", str(ordner(welt.ort, "eigene-basis")))
        ohne_wirkung(Orca(welt), "Basis weicht vom Dach ab")
    with monkeypatch.context() as mp:
        mp.delenv("KS_SYSTEM_ORT")
        ohne_wirkung(Orca(welt), "keine Orts-Einstellung")

    schalter(welt, "ks-bau", "kaputt")
    ohne_wirkung(Orca(welt), "Eintrag unbrauchbar")
    assert lauf(Orca(welt), "pruefen") == 2


def test_papier_projekt_laesst_orca_unberuehrt(welt, capsys):
    orca = Orca(welt)
    ks_bau_zuerst = "umstellen --projekt ks-bau --ja-echt"
    assert lauf(orca, "umstellen", "--projekt", "kalter-stern", "--ja-echt") == 0
    assert ks_bau_zuerst in text(capsys)                  # Hinweis, kein Abbruch
    assert wert(welt, "kalter-stern") == soll("kalter-stern", "neu")
    assert eintrag(welt, "ks-bau") is None
    assert lauf(orca, "pruefen", "--projekt", "kalter-stern") == 0
    assert lauf(orca, "zurueck", "--projekt", "kalter-stern", "--ja-echt") == 0
    assert wert(welt, "kalter-stern") == soll("kalter-stern", "alt")
    assert orca.setzungen() == []
    assert not (welt.ort / "kalter-stern").exists()

    schalter(welt, "ks-bau")                              # ks-bau ist umgestellt: kein Hinweis
    capsys.readouterr()
    assert lauf(orca, "umstellen", "--projekt", "kalter-stern", "--ja-echt") == 0
    assert ks_bau_zuerst not in text(capsys)


def test_abweichendes_dach_ist_nicht_messbar(welt, monkeypatch):
    orca = Orca(welt)
    for projekt in ("ks-bau", "kalter-stern"):
        assert lauf(orca, "umstellen", "--projekt", projekt, "--ja-echt") == 0
    for projekt, variable in (("ks-bau", "KS_TICKET_WORKTREES"), ("kalter-stern", "KS_FREMD_ABLAGE")):
        stand = (eintrag(welt, projekt), orca.basis(), len(orca.setzungen()))
        with monkeypatch.context() as mp:
            fremd = ordner(welt.ort, "eigene-" + projekt)
            ordner(fremd, "ks-bau", "_haupt")
            mp.setenv(variable, str(fremd))
            for argv in (["pruefen"], ["plan"], ["umstellen", "--ja-echt"], ["zurueck", "--ja-echt"]):
                assert lauf(orca, *argv, "--projekt", projekt) == 2, (projekt, argv)
        assert (eintrag(welt, projekt), orca.basis(), len(orca.setzungen())) == stand, projekt


def test_zurueck_ohne_orca_schreibt_den_eintrag(welt, capsys):
    orca = Orca(welt)
    neu = str(welt.ort / "ks-bau")
    wiederholen = "zurueck --projekt ks-bau --ja-echt"
    assert lauf(orca, "umstellen", "--projekt", "ks-bau", "--ja-echt") == 0

    for lage in ("stumm", "unbrauchbar"):
        orca.aus = lage
        schalter(welt, "ks-bau", "neu")
        capsys.readouterr()
        assert lauf(orca, "umstellen", "--projekt", "ks-bau", "--ja-echt") == 2, lage
        assert wert(welt, "ks-bau") == soll("ks-bau", "neu"), lage
        for _ in range(2):                                # zweiter Lauf: Eintrag steht schon auf alt
            assert lauf(orca, "zurueck", "--projekt", "ks-bau", "--ja-echt") == 1, lage
            assert wert(welt, "ks-bau") == soll("ks-bau", "alt"), lage
            assert wiederholen in text(capsys), lage

    datei(welt, "ks-bau").rename(welt.ort / "weggelegt.json")   # fehlender Eintrag bleibt ungeschrieben
    assert lauf(orca, "zurueck", "--projekt", "ks-bau", "--ja-echt") == 1
    assert eintrag(welt, "ks-bau") is None
    assert len(orca.setzungen()) == 1 and gleich(orca.basis(), neu)

    orca.aus = None
    assert lauf(orca, "zurueck", "--projekt", "ks-bau", "--ja-echt") == 0
    assert gleich(orca.basis(), welt.dach)


@pytest.fixture(autouse=True)
def _ohne_echte_orca(monkeypatch):
    """Ein Lauf ohne uebergebene Naht waere ein echter Orca-Aufruf."""
    monkeypatch.setattr(sm.ot, "ORCA_BEFEHL", ("orca-im-test-gesperrt",))
