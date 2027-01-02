"""W13 (SYS-WACKLER-01, #2670): ``Buch.schreiben()`` wiederholt das abschliessende Ersetzen bei Freigabe-Konflikt.

Beispiele 1-5 aus docs/vorhaben/bau-system/2670-sys-wackler-01/BAUPLAN_SYS-WACKLER-01.md (W13, Ebene A).
Testgrenzen: ``os.replace`` (nur fuer den Buch-Zielpfad), Pause und monotone Uhr sind Attrappen
(deterministisch, keine echte 10-s-Wartezeit); die Buchdateien sind echt unter tmp_path.
Die Attrappen bilden keine echte Windows-Sperre ab (kein FILE_SHARE-Verhalten, keine echte Sperrdauer).
Der Aufrufer ``gegencheck.main`` laeuft im Prozess (Attrappen-Welt aus test_w_haerte_b_pruef_runden:
Wegwerf-Git-Repo, Attrappen fuer Pruefer-Adapter und Paarung, keine echten Pruefer-CLIs).
Produkt-Namen der Pause/Frist und der Meldungstexte sind offen: die Uhr wird deshalb am Modul ``time``
UND an jedem Namen von ``pruef_runden`` ersetzt, der die echte Funktion gebunden hat; Meldungen werden
feldweise geprueft (Zielpfad, Versuchszahl, Fehlertext, Dauer; Wortlaut selbst nicht).
"""
import json
import os
import re
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import pruef_runden as pr  # noqa: E402
import test_w_haerte_b_pruef_runden as _wb  # noqa: E402

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Der Integrationstest faehrt gegencheck.main() in der Welt-Fixture aus test_w_haerte_b_pruef_runden (echtes Wegwerf-Git-Repo, git init und git commit als Kindprozesse); ein Mock wuerde genau diese Welt ersetzen",
    zustaendig="Ticket-Sitzung #2670",
)

welt = _wb.welt  # Fixture der Attrappen-Welt (gc.main im Prozess, Wegwerf-Git-Repo)

KAPPE_S = 10.0  # Bauplan W13: Kappe 10,0 s
PAUSE_S = 0.02  # Bauplan W13: Pause 0,02 s
TOL = 1e-6


class _Uhr:
    """Steuerbare monotone Uhr: Zeit vergeht nur durch Schlafen."""

    def __init__(self):
        self.t = 1000.0
        self.schlaf = []

    def monotonic(self):
        return self.t

    def sleep(self, sekunden):
        self.schlaf.append(sekunden)
        self.t += sekunden


def _uhr_einsetzen(monkeypatch):
    uhr = _Uhr()
    echt_mono, echt_schlaf = time.monotonic, time.sleep
    for name, wert in list(vars(pr).items()):
        if wert is echt_mono:
            monkeypatch.setattr(pr, name, uhr.monotonic)
        elif wert is echt_schlaf:
            monkeypatch.setattr(pr, name, uhr.sleep)
    monkeypatch.setattr(time, "monotonic", uhr.monotonic)
    monkeypatch.setattr(time, "sleep", uhr.sleep)
    return uhr


def _verweigert(winerror=5):
    return PermissionError(13, "Zugriff verweigert", None, winerror)


class _Ersetzen:
    """Attrappe fuer ``os.replace``: Fehlerfolge nur fuer den Buch-Zielpfad, sonst echtes Ersetzen."""

    def __init__(self, monkeypatch, ziel, fehler=(), danach_fehler=None):
        self.ziel = ziel if callable(ziel) else Path(ziel)
        self.fehler = list(fehler)
        self.danach_fehler = danach_fehler
        self.aufrufe = []
        self.geworfen = []
        self.echt = os.replace
        monkeypatch.setattr(os, "replace", self)

    def __call__(self, quelle, ziel):
        trifft = self.ziel(Path(ziel)) if callable(self.ziel) else Path(ziel) == self.ziel
        if not trifft:
            return self.echt(quelle, ziel)
        self.aufrufe.append(time.monotonic())
        if len(self.aufrufe) > 100000:
            raise AssertionError("Ersetz-Schleife endet nicht")
        if self.fehler:
            exc = self.fehler.pop(0)
        elif self.danach_fehler is not None:
            exc = self.danach_fehler(len(self.aufrufe))
            if exc is None:  # Folge fuer diesen Versuch: echtes Ersetzen
                return self.echt(quelle, ziel)
        else:
            return self.echt(quelle, ziel)
        self.geworfen.append(exc)
        raise exc


def _zeiten():
    zaehler = iter(range(1, 10000))
    return lambda: "2026-12-10T00:%05d" % next(zaehler)


def _buch(tmp_path, pruefung_id="lauf-1", art="plan", stufe="leicht"):
    plan = tmp_path / "B.md"
    if not plan.exists():
        plan.write_text("# Plan\n", encoding="utf-8")
    ordner = tmp_path / "buch"
    return pr.Buch(art, [plan], plan, pruefung_id, "", orte=(tmp_path, ordner),
                   uhr=_zeiten(), stufe=stufe), plan, ordner


def _go(modell="a"):
    return {"adapter_exit": 0, "returncode": 0, "verdict": "GO", "model": modell,
            "raw_output": "", "alle_go": True}


def _json(pfad):
    return json.loads(Path(pfad).read_text(encoding="utf-8"))


def _meldungen(err, buch):
    """stderr-Zeilen, die den Buch-Zielpfad nennen (Konflikt-, Kappen-, Erfolgsmeldungen)."""
    return [z for z in err.splitlines() if str(buch.pfad) in z]


def _dauern(zeile):
    """Alle Zahlen der Form '<zahl> s' in der Zeile."""
    return [float(m) for m in re.findall(r"(\d+(?:\.\d+)?)\s*s\b", zeile)]


def _hat_zahl(zeile, n, *ohne):
    """Zahl ``n`` steht eigenstaendig in der Zeile; Zielpfad und Fehlertext (``ohne``) zaehlen nicht mit.

    Ziffern im Pfad (z. B. ``pytest-3``) oder im Fehlertext (``WinError 5``) sind keine Versuchszahl (Audit H1).
    """
    for text in sorted((str(o) for o in ohne), key=len, reverse=True):
        zeile = zeile.replace(text, " ")
    return re.search(r"(?<![\d.])%d(?![\d.])" % n, zeile) is not None


def _konfliktzeile_pruefen(zeile, buch, versuch, fehler, dauer):
    """Eine Konfliktmeldung nennt Zielpfad, Versuchszahl, den Fehler und die verstrichene Dauer."""
    assert str(buch.pfad) in zeile
    assert _hat_zahl(zeile, versuch, buch.pfad, fehler), zeile
    assert str(fehler) in zeile, zeile
    assert any(abs(d - dauer) <= 0.011 for d in _dauern(zeile)), zeile


def test_beispiel_1_buch_ersetzen_gelingt_nach_konflikten(tmp_path, monkeypatch, capsys):
    # Stufe "mittel": ein GO-Platz von zwei erwarteten loest keinen Freigabe-Reset aus (stand(),
    # PRUEFER_ZAHL), die Fassung bleibt gezaehlt. Bei "leicht" setzt schon ein GO die Runde zurueck
    # und die Zaehlung waere unabhaengig vom Ersetzen leer (falsch-rot, Audit W13).
    buch, plan, ordner = _buch(tmp_path, stufe="mittel")
    buch.schreiben()  # Start-Eintrag: Ziel frei, kein Konflikt
    assert _json(buch.pfad)["ende"] == ""
    capsys.readouterr()
    uhr = _uhr_einsetzen(monkeypatch)
    ers = _Ersetzen(monkeypatch, buch.pfad, [_verweigert(5), _verweigert(32)])
    schreibaufrufe = []
    echt_schreiben = pr.atomic_write_json

    def zaehlend(pfad, *a, **k):
        schreibaufrufe.append(str(pfad))
        return echt_schreiben(pfad, *a, **k)

    monkeypatch.setattr(pr, "atomic_write_json", zaehlend)
    buch.beenden(0, [_go()])
    err = capsys.readouterr().err
    monkeypatch.undo()
    # dritter Versuch gelingt: drei Ersetzversuche, zwei Pausen, Eintrag nur einmal vorbereitet
    assert len(ers.aufrufe) == 3
    assert len(uhr.schlaf) == 2 and all(0 < s <= KAPPE_S for s in uhr.schlaf)
    assert len(schreibaufrufe) == 1
    # vollstaendiger fertiger Eintrag liegt vor
    fertig = _json(buch.pfad)
    assert fertig["ende"] != "" and fertig["exit"] == 0
    assert fertig["plaetze"] == [{"slot": "0", "model": "a"}]
    assert fertig["alle_go"] is True
    assert sorted(p.name for p in ordner.iterdir()) == [buch.pfad.name]
    # naechste Pruefung oeffnet das Buch und zaehlt die Fassung genau einmal
    neu = pr.Buch("plan", [plan], plan, "lauf-2", "", orte=(tmp_path, ordner),
                  uhr=lambda: "9", stufe="mittel")
    assert neu.zustand["hashes"] == {buch.hash}
    assert len(neu.zustand["laeufe"]) == 1
    # beide Konflikte und der spaetere Erfolg sind auf stderr sichtbar, je Meldung mit ihren Feldern
    zeilen = _meldungen(err, buch)
    assert len(zeilen) == 3, zeilen  # zwei Konflikte + eine Erfolgsmeldung
    _konfliktzeile_pruefen(zeilen[0], buch, 1, ers.geworfen[0], 0.0)
    _konfliktzeile_pruefen(zeilen[1], buch, 2, ers.geworfen[1], PAUSE_S)
    erfolg = zeilen[2]
    assert _hat_zahl(erfolg, 3, buch.pfad), erfolg  # Versuchszahl des Erfolgs
    assert any(abs(d - 2 * PAUSE_S) <= 0.011 for d in _dauern(erfolg)), erfolg  # verstrichene Dauer
    assert str(ers.geworfen[0]) not in erfolg and str(ers.geworfen[1]) not in erfolg


def _ausfall_ergebnis():
    return {"adapter_exit": 1, "returncode": 1, "verdict": "", "model": "x", "raw_output": "", "alle_go": False}


def test_beispiel_1_plaetze_zweier_laeufe_geben_den_freigabe_reset(tmp_path, monkeypatch, capsys):
    """Gegenprobe zur Zaehl-/Freigabe-Semantik (A1): GO-Plaetze zweier Versuche (Laeufe) derselben Fassung.

    Stufe mittel braucht zwei verschiedene Slots je Fassung. Lauf 1: Slot 0 GO, Slot 1 Ausfall (kein Platz);
    Lauf 2: Slot 0 Ausfall, Slot 1 GO. Das Ersetzen des Lauf-1-Abschlusses wird zweimal verweigert. Die Plaetze
    beider Laeufe zusammen ergeben weiterhin den Freigabe-Reset. Auf dem Altstand rot (Ersetzen scheitert sofort).
    """
    plan = tmp_path / "B.md"
    plan.write_text("# Plan\n", encoding="utf-8")
    ordner = tmp_path / "buch"
    _uhr_einsetzen(monkeypatch)
    buch1 = pr.Buch("plan", [plan], plan, "lauf-1", "", orte=(tmp_path, ordner), uhr=_zeiten(), stufe="mittel")
    buch1.schreiben()
    ers = _Ersetzen(monkeypatch, buch1.pfad, [_verweigert(5), _verweigert(32)])
    buch1.beenden(0, [_go("a"), _ausfall_ergebnis()])
    assert len(ers.aufrufe) == 3
    assert _json(buch1.pfad)["plaetze"] == [{"slot": "0", "model": "a"}]
    buch2 = pr.Buch("plan", [plan], plan, "lauf-2", "", orte=(tmp_path, ordner),
                    uhr=lambda: "2026-12-10T01:00001", stufe="mittel")
    buch2.schreiben()
    buch2.beenden(0, [_ausfall_ergebnis(), _go("b")])
    capsys.readouterr()
    monkeypatch.undo()
    assert _json(buch2.pfad)["plaetze"] == [{"slot": "1", "model": "b"}]
    neu = pr.Buch("plan", [plan], plan, "lauf-3", "", orte=(tmp_path, ordner),
                  uhr=lambda: "9", stufe="mittel")
    assert neu.zustand["hashes"] == set()  # Slots 0 und 1 aus zwei Laeufen = Freigabe, Kette beendet


def test_beispiel_2_dauerhafter_konflikt_endet_nach_kappe(tmp_path, monkeypatch, capsys):
    buch, plan, ordner = _buch(tmp_path)
    buch.schreiben()
    vorher = buch.pfad.read_bytes()
    capsys.readouterr()
    uhr = _uhr_einsetzen(monkeypatch)
    start = uhr.t
    ers = _Ersetzen(monkeypatch, buch.pfad,
                    danach_fehler=lambda n: _verweigert(32 if n % 2 else 5))
    with pytest.raises(PermissionError) as info:
        buch.beenden(0, [_go()])
    err = capsys.readouterr().err
    monkeypatch.undo()
    assert info.value is ers.geworfen[-1]  # ursprünglicher Fehler, nicht verpackt
    assert len(ers.aufrufe) >= 2
    assert max(ers.aufrufe) <= start + KAPPE_S + TOL  # kein Versuch nach der Kappe
    assert sum(uhr.schlaf) <= KAPPE_S + TOL  # Pause hoechstens bis zur Restfrist
    verstrichen = 0.0
    for i, pause in enumerate(uhr.schlaf):  # je Pause min(0,02 s, Rest) (Plan W13-A2)
        rest = KAPPE_S - verstrichen
        assert abs(pause - min(PAUSE_S, rest)) <= TOL, (i, pause, rest)
        verstrichen += pause
    assert uhr.t - start >= KAPPE_S - PAUSE_S - TOL  # Frist wurde ausgeschoepft
    # alte Datei unveraendert, kein vorgetäuschter Abschluss
    assert buch.pfad.read_bytes() == vorher
    assert _json(buch.pfad)["ende"] == ""
    # Konflikte und Grenze sind sichtbar: je Versuch eine Konfliktmeldung, dann die Kappen-Meldung
    zeilen = _meldungen(err, buch)
    n = len(ers.aufrufe)
    assert len(zeilen) == n + 1, zeilen
    for i, zeile in enumerate(zeilen[:-1]):
        assert _hat_zahl(zeile, i + 1, buch.pfad, ers.geworfen[i]) and str(ers.geworfen[i]) in zeile, zeile
        assert _dauern(zeile), zeile
    kappe = zeilen[-1]
    assert _hat_zahl(kappe, n, buch.pfad, info.value), kappe  # Versuchszahl bei Erreichen der Kappe
    assert str(info.value) in kappe, kappe  # derselbe zuletzt gefangene Fehler
    assert any(abs(d - KAPPE_S) <= 0.011 for d in _dauern(kappe)), kappe  # Kappe/Dauer genannt
    assert zeilen[-2] != kappe
    # Zaehlung: der verlorene Abschluss zaehlt nicht als gespeicherte Fassung
    neu = pr.Buch("plan", [plan], plan, "lauf-2", "", orte=(tmp_path, ordner),
                  uhr=lambda: "9", stufe="leicht")
    assert neu.zustand["hashes"] == set()


def test_beispiel_2_gegencheck_main_meldet_unbekannte_runde_und_laeuft_weiter(welt, monkeypatch):
    """Integration (A2): ``gegencheck.main`` mit dauerhaft verweigertem Abschluss-Ersetzen des Buchs.

    Der Start-Eintrag gelingt, jedes Ersetzen danach scheitert mit PermissionError bis zur Kappe. Erwartet:
    Kappenmeldung, "Zaehlung nicht moeglich ... Runde unbekannt", Exit und Pruefer-Aufrufe wie ohne Buchfehler,
    kein gespeicherter Abschluss. Prueferlaeufe sind Attrappen (keine echten CLIs).
    """
    basis = welt.plan(fassung_text("a"), urteile=_wb.GO_GO)  # Referenz ohne Buchfehler
    assert basis.code == 0 and basis.gestartet
    assert "Zählung nicht möglich" not in basis.err
    vorher = set(welt.buch())

    def buchdatei(pfad):
        return pfad.parent.name == "ks_pruef_runden" and pfad.suffix == ".json"

    uhr = _uhr_einsetzen(monkeypatch)
    ers = _Ersetzen(monkeypatch, buchdatei,
                    danach_fehler=lambda n: _verweigert(5) if n >= 2 else None)
    r = welt.plan(fassung_text("b"), urteile=_wb.GO_GO)
    monkeypatch.undo()
    # Pruefung laeuft unveraendert weiter: gleicher Exit, gleiche Zahl Pruefer-Aufrufe
    assert r.code == basis.code
    assert len(r.aufrufe) == len(basis.aufrufe)
    # Buchfehler wird wie heute als unbekannte Runde gemeldet
    assert "Zählung nicht möglich" in r.err and "Runde unbekannt" in r.err, r.err
    # und vorher sichtbar bis zur Kappe wiederholt (nicht beim ersten Fehler abgebrochen)
    assert len(ers.aufrufe) >= 3 and sum(uhr.schlaf) >= KAPPE_S - PAUSE_S - TOL
    neue = [p for p in welt.buch() if p not in vorher]
    assert len(neue) == 1
    assert _json(neue[0])["ende"] == ""  # kein gespeicherter Abschluss vorgetaeuscht
    # die Fassung wird nicht als gezaehlte Fassung gefuehrt: Kette hat nur den Referenzlauf
    lauf_ids = {_json(p)["pruefung_id"] for p in welt.buch()}
    assert len(lauf_ids) == 2
    assert [z for z in r.err.splitlines() if "Kappe" in z or str(ers.geworfen[-1]) in z], r.err


def fassung_text(name):
    return _wb.fassung(name)


@pytest.mark.parametrize("fehler", [OSError(28, "kein Platz"), FileNotFoundError(2, "weg")])
def test_beispiel_3_anderer_fehler_ohne_wiederholung(tmp_path, monkeypatch, capsys, fehler):
    buch, plan, ordner = _buch(tmp_path)
    buch.schreiben()
    vorher = buch.pfad.read_bytes()
    capsys.readouterr()
    uhr = _uhr_einsetzen(monkeypatch)
    ers = _Ersetzen(monkeypatch, buch.pfad, [fehler])
    with pytest.raises(OSError) as info:
        buch.beenden(0, [_go()])
    err = capsys.readouterr().err
    monkeypatch.undo()
    assert info.value is fehler  # unveraendert zum bisherigen Meldeweg
    assert len(ers.aufrufe) == 1  # genau ein Ersetzversuch
    assert uhr.schlaf == []  # ohne Pause
    assert buch.pfad.read_bytes() == vorher
    assert buch.pfad.name not in err  # keine Konflikt-/Grenzmeldung fuer fremde Fehler


def test_beispiel_4_freies_ziel_ohne_pause(tmp_path, monkeypatch, capsys):
    buch, plan, ordner = _buch(tmp_path)
    uhr = _uhr_einsetzen(monkeypatch)
    ers = _Ersetzen(monkeypatch, buch.pfad)
    buch.schreiben()
    buch.beenden(0, [_go()])
    err = capsys.readouterr().err
    monkeypatch.undo()
    assert len(ers.aufrufe) == 2  # Start + Abschluss, je ein Versuch
    assert uhr.schlaf == []  # keine Pause
    assert str(buch.pfad) not in err and buch.pfad.name not in err  # keine zusaetzliche Meldung
    assert _meldungen(err, buch) == [] and "konflikt" not in err.lower()
    assert _json(buch.pfad)["ende"] != ""


@pytest.mark.parametrize("fehler", [PermissionError(13, "Zugriff verweigert", None, 5),
                                    OSError(28, "kein Platz")])
def test_beispiel_4_vorbereitungsfehler_ohne_ersetzversuch(tmp_path, monkeypatch, capsys, fehler):
    buch, plan, ordner = _buch(tmp_path)
    uhr = _uhr_einsetzen(monkeypatch)
    ers = _Ersetzen(monkeypatch, buch.pfad)
    versuche = []

    def kaputt(pfad, *a, **k):
        versuche.append(str(pfad))
        raise fehler

    monkeypatch.setattr(pr, "atomic_write_json", kaputt)
    with pytest.raises(OSError) as info:
        buch.schreiben()
    monkeypatch.undo()
    assert info.value is fehler
    assert len(versuche) == 1  # kein erneutes Schreiben
    assert ers.aufrufe == []  # kein Ersetzversuch
    assert uhr.schlaf == []
    assert not buch.pfad.exists()


def test_beispiel_5_unlesbare_buchdatei_beim_start(tmp_path, monkeypatch, capsys):
    plan = tmp_path / "B.md"
    plan.write_text("# Plan\n", encoding="utf-8")
    ordner = tmp_path / "buch"
    ordner.mkdir()
    gut, _, _ = _buch(tmp_path, "gut")  # legt nichts an; nur Konstruktion
    gut.schreiben()
    kaputt = ordner / "kaputt.json"
    kaputt.write_text("kein JSON", encoding="utf-8")
    uhr = _uhr_einsetzen(monkeypatch)
    lesungen = []
    echt_lesen = Path.read_text

    def zaehlend(self, *a, **k):
        if self.name == kaputt.name:
            lesungen.append(self)
        return echt_lesen(self, *a, **k)

    monkeypatch.setattr(Path, "read_text", zaehlend)
    with pytest.raises(ValueError) as info:  # JSONDecodeError ist ein ValueError
        pr.Buch("plan", [plan], plan, "neu", "", orte=(tmp_path, ordner), uhr=_zeiten())
    monkeypatch.undo()
    assert len(lesungen) == 1  # keine zweite Lese-Warteschleife
    assert uhr.schlaf == []
    # Aufrufer-Pfad wie heute: Zaehlung ausdruecklich unbekannt
    capsys.readouterr()
    pr.ausfall(info.value)
    err = capsys.readouterr().err
    assert "Zählung nicht möglich" in err and "Runde unbekannt" in err
    # keine Datei still uebersprungen: auch die gueltige Nachbardatei rettet den Start nicht
    with pytest.raises(ValueError):
        pr.Buch("plan", [plan], plan, "neu2", "", orte=(tmp_path, ordner), uhr=_zeiten())


def test_beispiel_5_schemawidrige_buchdatei_bleibt_sichtbarer_ausfall(tmp_path, monkeypatch):
    plan = tmp_path / "B.md"
    plan.write_text("# Plan\n", encoding="utf-8")
    ordner = tmp_path / "buch"
    ordner.mkdir()
    (ordner / "falsch.json").write_text(json.dumps({"pruefung_id": 1}), encoding="utf-8")
    uhr = _uhr_einsetzen(monkeypatch)
    with pytest.raises(ValueError):
        pr.Buch("plan", [plan], plan, "neu", "", orte=(tmp_path, ordner), uhr=_zeiten())
    assert uhr.schlaf == []


def test_beispiel_5_lese_verweigerung_wird_nicht_wiederholt(tmp_path, monkeypatch):
    plan = tmp_path / "B.md"
    plan.write_text("# Plan\n", encoding="utf-8")
    ordner = tmp_path / "buch"
    ordner.mkdir()
    gesperrt = ordner / "gesperrt.json"
    gesperrt.write_text("{}", encoding="utf-8")
    uhr = _uhr_einsetzen(monkeypatch)
    lesungen = []
    echt_lesen = Path.read_text

    def verweigert(self, *a, **k):
        if self.name == gesperrt.name:
            lesungen.append(self)
            raise _verweigert(32)
        return echt_lesen(self, *a, **k)

    monkeypatch.setattr(Path, "read_text", verweigert)
    with pytest.raises(PermissionError):
        pr.Buch("plan", [plan], plan, "neu", "", orte=(tmp_path, ordner), uhr=_zeiten())
    monkeypatch.undo()
    assert len(lesungen) == 1  # keine Lese-Wiederholung
    assert uhr.schlaf == []
