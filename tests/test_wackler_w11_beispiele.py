# -*- coding: utf-8 -*-
"""Beispiel-Tests Welle W11 (SYS-WACKLER-01, #2670): W10 nachbessern, Beispiele 1 bis 8.

Bauplan: BAUPLAN_SYS-WACKLER-01.md, Ebene A "### W11" (Beispiele) und Ebene B "### W11".
Geschrieben VOR dem Code-Bau von einem Test-Schreiber, der nicht der Bauer ist.

Beispiele 1/2/3/6/7 (Fremd-Urteil ueber Runden in `_stoppe_baum_windows()`): die Windows-Attrappe
`_Welt10` und die psutil-Attrappe `_FalschPsutil` samt `_lauf()` aus tests/test_wackler_w10_beispiele.py
(unveraendert importiert). Eine kleine Unterklasse legt nur fest, wie das Beenden-Oeffnen des Kandidaten
von Runde zu Runde ausfaellt und ob ein Mitglied haengt. Kein echter Systemprozess wird geoeffnet oder
beendet.

Beispiele 4/5/8 (Aufraeumen der Fixture `dummy` in tests/test_graph_stopp.py): das Teardown steht im
`finally` der Fixture. Der Test ruft die Fixture-Funktion selbst als Generator auf (ohne `starten()`, also
ohne Kindprozess), hinterlegt Attrappen-Handles in `dummy.handles` und laesst das echte Teardown gegen
eine kernel32-Attrappe laufen. Es gibt keine Rennen und keine echte Wartezeit.

Bewusste Luecken (siehe Bericht): das echte Windows-Verhalten (A4, echter Konsumentenpfad) ist hier nicht
abgebildet; der Wortlaut der Fehlermeldungen ist nur auf Prozessnummer, Fehlercode und Ursachentext der
Attrappen-Ausnahmen festgelegt; ein Schliessfehler wird als Ausnahme aus `CloseHandle` nachgestellt.
"""
import ctypes
import sys
import types
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO / "scripts"))
sys.path.insert(0, str(_REPO / "tests"))

import test_graph_stopp as graph  # noqa: E402
import test_wackler_w10_beispiele as w10  # noqa: E402
from test_graph_stopp import dummy, module, quittung  # noqa: E402,F401

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="nutzt die Fixture dummy und die Windows-Attrappen aus tests/test_graph_stopp.py und tests/test_wackler_w10_beispiele.py; die Beispiele 4/5/8 fahren deren echtes Teardown",
    zustaendig="Ticket-Sitzung #2670",
)

_GRUND_VERWORFEN = w10._GRUND_VERWORFEN
_TOD = "Tod nicht nachweisbar"


# --------------------------------------------------------------------------- Attrappen Stopp


def _welt_klasse(plan=None, haengt=()):
    """W10-Attrappe mit Runden-Plan fuer das Beenden-Oeffnen: {pid: [Fehlercode | None, ...]} je
    Versuch der Reihe nach (letzter Wert bleibt; None = Oeffnen gelingt); `haengt`: Mitglieder,
    die ein Beenden nicht ueberleben koennen sollen (Beenden wirkt nicht)."""
    basis = w10._Welt10

    class Welt11(basis):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.plan = dict(plan or {})
            self.versuche = {}
            self.haengt.update(haengt)

        def oeffnen(self, pid, rechte):
            if rechte & self.pk._PROCESS_TERMINATE and pid in self.plan:
                n = self.versuche.get(pid, 0)
                self.versuche[pid] = n + 1
                code = self.plan[pid][min(n, len(self.plan[pid]) - 1)]
                if code is None:
                    self.oeffnen_fehler.pop(pid, None)
                else:
                    self.oeffnen_fehler[pid] = code
            return super().oeffnen(pid, rechte)

    return Welt11


def _daten(spezial=None, eltern_weg_ab=2, alter=5.0):
    """psutil-Daten: Kandidat 700 ist `alter` s aelter als der Elternprozess 600; ab Runde
    `eltern_weg_ab` ist der Elternprozess beendet (NoSuchProcess). `spezial` ueberschreibt je
    (runde|None, pid) -> {"create_time": ..., "ppid": ...}."""

    def bauen(ep):
        daten = {(None, 700): {"create_time": ep - alter, "ppid": 600},
                 (None, 600): {"create_time": ep}}
        for runde in range(eltern_weg_ab, 8):
            daten[(runde, 600)] = {"create_time": w10._Fehler("NoSuchProcess", "Eltern beendet")}
        for schluessel, wert in (spezial or {}).items():
            daten[schluessel] = {feld: (inhalt(ep) if callable(inhalt) else inhalt)
                                 for feld, inhalt in wert.items()}
        return daten

    return bauen


def _lauf11(quittung, monkeypatch, *, plan=None, haengt=(), **kwargs):
    monkeypatch.setattr(w10, "_Welt10", _welt_klasse(plan, haengt))
    return w10._lauf(quittung, monkeypatch, **kwargs)


# Runde 2 findet zusaetzlich das eigene Mitglied 800, damit es eine Runde 3 gibt.
_LISTEN_DREI_RUNDEN = [{700: 600}, {700: 600},
                       {700: 600, 800: 600}, {700: 600, 800: 600},
                       {700: 600}, {700: 600}, {700: 600}, {700: 600}]


def _klammer_in_runde(r, runde, pid=700):
    """Die Aufrufspur belegt in `runde` mindestens zwei create_time-Lesungen auf verschiedenen,
    in dieser Runde frisch gebauten psutil.Process-Objekten mit gleichem Wert."""
    gebaut = {nr for rd, p, nr in r.fake.konstruktionen if p == pid and rd == runde}
    gelesen = [nr for rd, m, p, nr in r.fake.aufrufe
               if p == pid and rd == runde and m == "create_time"]
    assert len(set(gelesen)) >= 2, f"Runde {runde}: keine zwei frischen Lesungen: {r.fake.aufrufe}"
    assert set(gelesen) <= gebaut, f"Runde {runde}: Lesung auf nicht frischem Objekt"


# --------------------------------------------------------------------------- Beispiele 1 bis 3, 6, 7


def test_beispiel_1_fremd_urteil_gilt_in_runde_2_und_3_bei_gleicher_identitaet(quittung, monkeypatch):
    """Runde 1 fremd, Eltern danach NoSuchProcess, dieselbe Startzeit in Runde 2 und 3: bleibt
    verworfen, kein Beenden, kein Ueberlebender, Exit 0; frische stabile Klammer je Runde."""
    r = _lauf11(quittung, monkeypatch, daten=_daten(), listen=_LISTEN_DREI_RUNDEN)
    assert r.befund["runden"] == 3
    _klammer_in_runde(r, 1)
    _klammer_in_runde(r, 2)
    _klammer_in_runde(r, 3)
    assert r.befund["ueberlebt"] == [], r.befund["ueberlebt"]
    assert r.befund["verworfen"] == [{"pid": 700, "grund": _GRUND_VERWORFEN}]
    assert 700 not in r.welt.kills
    assert r.welt.kills == [600, 800]
    assert r.rc == 0
    assert r.befund["ergebnis"] == "gestoppt"
    assert not r.welt.offen
    assert "stopp" in r.quittung


def test_beispiel_2_andere_startzeit_ohne_nachweis_bleibt_ueberlebt(quittung, monkeypatch, capsys):
    """Runde 2: dieselbe PID, aber andere stabile Startzeit, Eltern beendet: neuer Kandidat ohne
    sicheren Nachweis, das alte Urteil wird nicht uebernommen: ueberlebt, Exit 3."""
    r = _lauf11(quittung, monkeypatch,
                daten=_daten({(2, 700): {"create_time": lambda ep: ep - 7.0, "ppid": 600}}))
    w10._unsicher(r, capsys)
    assert r.befund["runden"] == 2
    assert w10._hinweis(r)


def test_beispiel_2_andere_startzeit_wird_normal_geprueft_und_kann_neu_verworfen_werden(
        quittung, monkeypatch):
    """Gegenstueck: bei anderer Startzeit und lebendem, gebundenem Elternprozess entscheidet der
    normale Nachweis der Runde (hier fremd, weil mehr als 1 s aelter), nicht das alte Urteil."""
    daten = _daten({(2, 700): {"create_time": lambda ep: ep - 7.0, "ppid": 600},
                    (2, 600): {"create_time": lambda ep: ep}})
    r = _lauf11(quittung, monkeypatch, daten=daten)
    w10._verworfen(r)
    assert r.befund["runden"] == 2


@pytest.mark.parametrize("fall", ["unlesbar", "instabil"])
def test_beispiel_3_unlesbare_oder_instabile_identitaet_gilt_nicht_nur_per_pid(
        quittung, monkeypatch, capsys, fall):
    """Runde 2, weiter Fehler 5: Startzeit nicht lesbar oder zwischen den beiden frischen
    Abfragen geaendert: die PID allein genuegt nicht, ueberlebt, Exit 3, Hinweis nennt die Identitaet."""
    if fall == "unlesbar":
        runde2 = {"create_time": w10._Fehler("AccessDenied", "kein Zugriff"), "ppid": 600}
    else:
        runde2 = {"create_time": lambda ep: [ep - 5.0, ep - 9.0], "ppid": 600}
    r = _lauf11(quittung, monkeypatch, daten=_daten({(2, 700): runde2}),
                lese_ticks={700: 123456789})
    w10._unsicher(r, capsys)
    hinweis = w10._hinweis(r).lower()
    if fall == "instabil":
        assert "instabil" in hinweis, hinweis
    else:
        assert ("nicht lesbar" in hinweis or "unlesbar" in hinweis or "fehlt" in hinweis), hinweis
        assert any(wort in hinweis for wort in ("identit", "t1", "klammer")), hinweis


def test_beispiel_3_gegenfall_kandidat_in_runde_2_beendet_fehler_87_bestandszweig(
        quittung, monkeypatch):
    """Runde 2 liefert Oeffnen-Fehler 87: der Bestandszweig entscheidet (schon beendet), ohne altes
    Urteil und ohne neue Kandidatenklammer; sonst bestaetigter Tod: Exit 0."""
    r = _lauf11(quittung, monkeypatch, daten=_daten(), plan={700: [5, 87]})
    assert r.befund["runden"] == 2
    assert r.befund["schon_beendet"] == [700]
    assert r.befund["ueberlebt"] == []
    assert 700 not in r.welt.kills and r.welt.kills == [600]
    assert {rd for rd, p, _nr in r.fake.konstruktionen if p == 700} == {1}, "Klammer ausserhalb von Runde 1"
    assert len(r.welt.lese_oeffnungen) == 1
    assert r.rc == 0
    assert r.befund["ergebnis"] == "gestoppt"
    assert not r.welt.offen


def test_beispiel_6_anderer_ueberlebender_bleibt_neben_dem_fremden_programm(quittung, monkeypatch):
    """Fremdes 700 bleibt ausgeschlossen; das eigene Mitglied 800 ohne Todesnachweis bleibt
    ueberlebt; Exit 3."""
    r = _lauf11(quittung, monkeypatch, daten=_daten(), listen=_LISTEN_DREI_RUNDEN, haengt={800})
    assert r.befund["ueberlebt"] == [{"pid": 800, "grund": _TOD}], r.befund["ueberlebt"]
    assert r.befund["verworfen"] == [{"pid": 700, "grund": _GRUND_VERWORFEN}]
    assert 700 not in r.welt.kills
    assert 800 in r.welt.kills and 600 in r.welt.kills
    assert r.rc == 3
    assert r.befund["ergebnis"] == "tod_nicht_nachweisbar"
    assert "stopp" not in r.quittung
    assert not r.welt.offen


def _container_stand(pk):
    return {name: repr(wert) for name, wert in vars(pk).items()
            if not name.startswith("__") and isinstance(wert, (dict, set, list))}


def test_beispiel_7_urteil_aus_frueherem_stopp_wirkt_nicht_im_neuen_stopp(quittung, monkeypatch, capsys):
    """Stopp 1 faellt das Fremd-Urteil fuer 700; Stopp 2 sieht dieselbe PID mit derselben Startzeit,
    aber ohne eigenen Nachweis (Eltern beendet): ueberlebt, Exit 3. Keine neue Datei, kein
    veraenderter globaler Speicher in prozess_kennung."""
    pk = quittung[1]
    ordner = quittung[3].parent
    stand_vorher = _container_stand(pk)
    r1 = _lauf11(quittung, monkeypatch, daten=_daten(), listen=_LISTEN_DREI_RUNDEN)
    assert r1.befund["runden"] >= 2
    assert any(p == 700 for _rd, p, _nr in r1.fake.konstruktionen)
    dateien = sorted(p.name for p in ordner.iterdir())
    assert _container_stand(pk) == stand_vorher, "globaler Speicher in prozess_kennung veraendert"
    capsys.readouterr()
    r2 = _lauf11(quittung, monkeypatch, daten=_daten(eltern_weg_ab=1))
    w10._unsicher(r2, capsys)
    assert r2.befund["verworfen"] == []
    assert sorted(p.name for p in ordner.iterdir()) == dateien, "neue Datei entstanden"
    assert _container_stand(pk) == stand_vorher


# --------------------------------------------------------------------------- Attrappe Aufraeumen


class _Aufraeumwelt:
    """kernel32-Attrappe fuer das Teardown der Fixture `dummy`. Je Handle ein Skript:
    ident: gelesene Startzeit (oder Ausnahme); vorab_tot; kill_ok (Rueckgabe); kill_wirkt (Handle
    signalisiert nach dem Aufruf); kill_fehler (GetLastError nach gescheitertem Aufruf);
    warte_beendet (Handle signalisiert erst waehrend der Wartezeit); wait_ergebnis (Ergebnis bei
    nicht signalisiertem Handle in der langen Wartezeit); close_fehler (CloseHandle wirft)."""

    def __init__(self):
        self.skript = {}
        self.tot = set()
        self.log = []
        self.letzter_fehler = 0

    def anlegen(self, handle, ticks, **skript):
        skript.setdefault("ident", ticks)
        skript.setdefault("vorab_tot", False)
        skript.setdefault("kill_ok", True)
        skript.setdefault("kill_wirkt", True)
        skript.setdefault("kill_fehler", 0)
        skript.setdefault("warte_beendet", False)
        skript.setdefault("wait_ergebnis", 258)
        skript.setdefault("close_fehler", None)
        self.skript[handle] = skript
        if skript["vorab_tot"]:
            self.tot.add(handle)

    def start(self, handle):
        wert = self.skript[handle]["ident"]
        if isinstance(wert, BaseException):
            raise wert
        return wert

    def get_last_error(self):
        return self.letzter_fehler

    def WaitForSingleObject(self, handle, ms):
        self.log.append(("wait", handle, ms))
        self.letzter_fehler = 0  # wie Windows: ein Aufruf ueberschreibt den letzten Fehler
        spez = self.skript[handle]
        if handle in self.tot:
            return 0
        if ms > 0 and spez["warte_beendet"]:
            self.tot.add(handle)
            return 0
        return spez["wait_ergebnis"] if ms > 0 else 258

    def TerminateProcess(self, handle, code):
        self.log.append(("kill", handle))
        spez = self.skript[handle]
        if spez["kill_ok"]:
            if spez["kill_wirkt"]:
                self.tot.add(handle)
            return True
        self.letzter_fehler = spez["kill_fehler"]
        return False

    def CloseHandle(self, handle):
        self.log.append(("close", handle))
        fehler = self.skript[handle]["close_fehler"]
        if fehler is not None:
            raise OSError(fehler)
        return True

    def zaehle(self, art, handle):
        return sum(1 for eintrag in self.log if eintrag[0] == art and eintrag[1] == handle)


def _abbau(module, tmp_path, monkeypatch, handles):
    """Startet die echte Fixture-Funktion `dummy` ohne Kindprozess, traegt Attrappen-Handles ein
    ({pid: (handle, ticks, skript)}) und laesst das echte Teardown laufen.
    Rueckgabe: (Welt, Fehler | None)."""
    _gs, pk = module
    welt = _Aufraeumwelt()
    monkeypatch.setattr(pk, "_win_api", lambda: {
        "k": welt, "c": types.SimpleNamespace(get_last_error=welt.get_last_error)})
    monkeypatch.setattr(pk, "_win_start_filetime", welt.start)
    monkeypatch.setattr(ctypes, "get_last_error", welt.get_last_error, raising=False)
    erzeuger = graph.dummy.__wrapped__(module, tmp_path, monkeypatch)
    umgebung = next(erzeuger)
    for pid, (handle, ticks, skript) in handles.items():
        welt.anlegen(handle, ticks, **skript)
        umgebung.handles[pid] = (handle, ticks)
    try:
        next(erzeuger)
    except StopIteration:
        return welt, None
    except (Exception, pytest.fail.Exception) as exc:
        return welt, exc
    pytest.fail("Fixture endete nicht nach dem Teardown")


def _text(fehler):
    return "" if fehler is None else f"{type(fehler).__name__}: {fehler}"


# --------------------------------------------------------------------------- Beispiele 4, 5, 8


def test_beispiel_4_selbstende_nach_gescheitertem_beenden_ist_kein_cleanup_fehler(
        module, tmp_path, monkeypatch):
    """Beenden scheitert, das Handle zeigt das Ende innerhalb der Wartezeit: kein ERROR, ein
    Beenden-Aufruf, Handle genau einmal geschlossen."""
    pk = module[1]
    welt, fehler = _abbau(module, tmp_path, monkeypatch, {
        41001: ("H41001", 1001, {"kill_ok": False, "kill_fehler": 5, "warte_beendet": True})})
    assert fehler is None, _text(fehler)
    assert welt.zaehle("kill", "H41001") == 1
    assert welt.zaehle("close", "H41001") == 1
    assert ("wait", "H41001", pk._STOPP_TOD_WARTE_MS) in welt.log
    assert welt.log.index(("wait", "H41001", 0)) < welt.log.index(("kill", "H41001")) \
        < welt.log.index(("wait", "H41001", pk._STOPP_TOD_WARTE_MS))


def test_beispiel_5_haengendes_handle_wird_gesammelt_und_alle_weiteren_bearbeitet(
        module, tmp_path, monkeypatch):
    """Beenden scheitert, das Handle zeigt auch nach der Wartezeit kein Ende: Fehler mit PID und
    gesichertem Fehlercode wird erst nach der ganzen Schleife gemeldet; das zweite Handle wird
    bearbeitet; je Handle ein Schliessen, kein zweites Beenden."""
    pk = module[1]
    welt, fehler = _abbau(module, tmp_path, monkeypatch, {
        41001: ("H41001", 1001, {"kill_ok": False, "kill_fehler": 1117}),
        41002: ("H41002", 1002, {})})
    assert fehler is not None, "haengendes Handle ohne Fehlermeldung"
    text = _text(fehler)
    assert "41001" in text and "1117" in text, text
    assert welt.zaehle("kill", "H41001") == 1 and welt.zaehle("kill", "H41002") == 1
    assert ("wait", "H41001", pk._STOPP_TOD_WARTE_MS) in welt.log
    assert welt.log.index(("kill", "H41001")) < welt.log.index(("wait", "H41001", pk._STOPP_TOD_WARTE_MS))
    assert welt.zaehle("close", "H41001") == 1 and welt.zaehle("close", "H41002") == 1
    assert ("wait", "H41002", pk._STOPP_TOD_WARTE_MS) in welt.log


_ERSTER_FEHLER = {
    "identitaet-abweichend": dict(ident=999),
    "identitaet-ausnahme": dict(ident=OSError("ident-boom")),
    "beenden-scheitert-ohne-tod": dict(kill_ok=False, kill_fehler=1117),
    "beenden-ok-ohne-tod": dict(kill_ok=True, kill_wirkt=False),
    "warten-fehlgeschlagen": dict(kill_ok=True, kill_wirkt=False, wait_ergebnis=0xFFFFFFFF),
}


@pytest.mark.parametrize("fall", sorted(_ERSTER_FEHLER))
def test_beispiel_8_fehler_am_ersten_handle_ueberspringt_keine_spaeteren(
        module, tmp_path, monkeypatch, fall):
    """Erstes Handle scheitert (je nach Fall); danach ein bereits signalisiertes, zwei lebende und
    eines mit Schliessfehler: alle werden identitaetsgeprueft, bearbeitet und genau einmal
    geschlossen; erst am Ende melden sich alle Fehler mit PID und Ursache gemeinsam."""
    pk = module[1]
    handles = {
        41001: ("H41001", 1001, dict(_ERSTER_FEHLER[fall])),
        41002: ("H41002", 1002, {"vorab_tot": True}),
        41003: ("H41003", 1003, {}),
        41004: ("H41004", 1004, {"close_fehler": "close-boom-41004"}),
        41005: ("H41005", 1005, {}),
    }
    welt, fehler = _abbau(module, tmp_path, monkeypatch, handles)
    for nummer in range(41001, 41006):
        assert welt.zaehle("close", f"H{nummer}") == 1, f"H{nummer} nicht genau einmal geschlossen"
    assert fehler is not None, "Fehler wurden nicht gemeldet"
    text = _text(fehler)
    assert "41001" in text and "41004" in text, text
    assert "close-boom-41004" in text, text
    if fall == "identitaet-ausnahme":
        assert "ident-boom" in text, text
    if fall == "beenden-scheitert-ohne-tod":
        assert "1117" in text, text
    # Eine fehlgeschlagene Identitaetspruefung erlaubt keinen Kill.
    assert welt.zaehle("kill", "H41001") == (0 if fall.startswith("identitaet") else 1)
    # Bereits signalisiert: kein Beenden-Aufruf.
    assert welt.zaehle("kill", "H41002") == 0
    # Lebende spaetere Handles: genau ein Beenden und der Todesnachweis in der bestehenden Wartezeit.
    for nummer in (41003, 41004, 41005):
        handle = f"H{nummer}"
        assert welt.zaehle("kill", handle) == 1, handle
        assert welt.log.index(("kill", handle)) < welt.log.index(
            ("wait", handle, pk._STOPP_TOD_WARTE_MS)), handle
    if not fall.startswith("identitaet"):
        assert ("wait", "H41001", pk._STOPP_TOD_WARTE_MS) in welt.log
