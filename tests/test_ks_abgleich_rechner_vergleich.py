"""RV-4-W2-4 (#4646): Vergleich, Urteil und Ausgabe des Befehls `abgleich`.

Gemessen wird nichts Echtes: `ist_lokal()` und `ist_fern()` sind durch Ersatz-Funktionen ersetzt (Ausnahme:
`test_vergleich_nicht_erreichbar_exit_drei` treibt den echten `ist_fern()` mit Ersatz-`subprocess.run`). Soll-Datei,
Abweichungs-Liste und `rechner.json` sind Kopien in tmp_path, `COMPUTERNAME` kommt ueber monkeypatch. Kein echtes
orca, winget, powershell oder gh wird gestartet; ein Test startet das Programm als eigenen Prozess, aber nur bis zum
Daten-Fehler (Exit 5), bevor irgendetwas gemessen wird.
"""
import copy
import io
import json
import os
from collections import Counter
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from scripts import ks_abgleich_rechner as kar
from scripts.start_hilfe import verborgen_kwargs

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Ein Test startet das Programm als eigenen Prozess (subprocess.run), um stdout als genau ein JSON-Objekt zu pruefen; die uebrigen laufen im Speicher mit Ersatz-Messungen",
    zustaendig="#4646",
)

WURZEL = Path(__file__).resolve().parents[1]
SKRIPT = WURZEL / "scripts" / "ks_abgleich_rechner.py"
GEHEIM = "GEHEIM-PLATZHALTER-4646"
ABGELEHNT = "remote_runtime_unavailable"
ENV = "ALPHA"


def _zeile(zid, soll="vorhanden", **mehr):
    return dict({"id": zid, "soll": soll, "quelle": "q"}, **mehr)


def _rechner_block():
    return {"ablage_ort": [_zeile("ablage:worktrees", "C:/ks/W")],
            "pfade": [{"id": "pfad:hauptklon", "art": "ordner", "soll": "C:/ks/B", "quelle": "q"}]}


SOLL = {
    "_zweck": "Test", "_schema": 1,
    "schichten": {
        "grund": {"programme": [_zeile("programm:Git.Git"), _zeile("programm:Zweit.Prog")], "pfade": []},
        "verbund": {"mcp": [_zeile("mcp:fal"), _zeile("mcp:blender")],
                    "einstellungen": [_zeile("einstellung:autoCompactWindow", 1000000, ort="%USERPROFILE%\\x.json")],
                    "anmeldungen": [_zeile("anmeldung:gh")]},
    },
    "rechner": {"alpha": _rechner_block(), "beta": _rechner_block(), "gamma": _rechner_block()},
}
FESTE = [{"fundstelle": "config/x", "art": "Daten", "grund": "g", "quelle": "q", "stand": "s"}]
ABW = {"_zweck": "Test", "_schema": 1, "rechner": {"alpha": [], "beta": [], "gamma": []}, "feste_stellen": FESTE}
RECHNER_JSON = {"_zweck": "Test", "rechner": {"gamma": {"runner_praefix": "ks-g", "klon": "C:\\ks\\Gamma", "runner_test": [],
                                                       "runner_vortest": [], "runner_gate": []}}}


class NM:
    """Wert fuer Welt.werte: die Zeile ist am Rechner nicht messbar."""

    def __init__(self, hinweis):
        self.hinweis = hinweis


class Welt:
    """Daten-Kopien, Ersatz-Messungen und Aufruf des Befehls."""

    def __init__(self, tmp_path, monkeypatch, capsys):
        self.soll = copy.deepcopy(SOLL)
        self.abw = copy.deepcopy(ABW)
        self.rechner_daten = copy.deepcopy(RECHNER_JSON)
        self.soll_pfad, self.abw_pfad, self.rechner_pfad = (tmp_path / n for n in ("soll.json", "abw.json", "rechner.json"))
        self.werte: dict = {}   # Rechner -> {id: Wert oder NM}
        self.fern: dict = {}    # Rechner -> "nicht_erreichbar" | "nicht_messbar" | Ausnahme | fertiges Ergebnis (dict)
        self.aufrufe: list = []
        self.capsys = capsys
        self.mp = monkeypatch
        self.echter_ist_fern = kar.ist_fern  # vor dem Ersatz gemerkt (test_vergleich_nicht_erreichbar_exit_drei)
        self.echter_ist_lokal = kar.ist_lokal  # ebenso (test_vergleich_daten_nur_einmal_gelesen)
        self.out = self.err = ""
        monkeypatch.setattr(kar, "RECHNER_DATEI", self.rechner_pfad)
        monkeypatch.setattr(kar, "ist_lokal", self._lokal)
        monkeypatch.setattr(kar, "ist_fern", self._fern)
        monkeypatch.setenv("COMPUTERNAME", ENV)

    # -- Ersatz-Messungen ------------------------------------------------------------------------------------------
    def ist(self, rechner, alle_nicht_messbar=None):
        zeilen = []
        for z in kar.soll_zeilen(self.soll, rechner):
            zid = z["id"]
            w = self.werte.get(rechner, {}).get(zid, self)
            if alle_nicht_messbar is not None:
                w = NM(alle_nicht_messbar)
            if isinstance(w, NM):
                zeilen.append({"id": zid, "ist": None, "lage": "nicht_messbar", "hinweis": w.hinweis})
                continue
            if w is self:  # Vorgabe: der Rechner ist wie das Soll
                w = "vorhanden" if z.get("soll") is None or zid.startswith("pfad:") else z["soll"]
            hinweis = kar.HINWEIS_GH_OFFEN if w == "Anmeldung offen" else None
            zeilen.append({"id": zid, "ist": w, "lage": "gemessen", "hinweis": hinweis})
        return zeilen

    def _lokal(self, soll, rechner, rechner_pfad=None, **kw):
        self.aufrufe.append(("lokal", rechner))
        v = self.fern.get(rechner)
        if isinstance(v, BaseException):
            raise v
        return self.ist(rechner)

    def ergebnis(self, rechner, zustand, hinweis=None, **felder):
        if zustand == "nicht_erreichbar":
            hinweis = "Orca meldet den Rechner als nicht erreichbar"
            ist = [{"id": z["id"], "ist": None, "lage": "nicht_erreichbar", "hinweis": hinweis}
                   for z in kar.soll_zeilen(self.soll, rechner)]
        elif zustand == "nicht_messbar":
            hinweis = "mcp list: orca nicht startbar"
            ist = self.ist(rechner, alle_nicht_messbar=kar.HINWEIS_NICHT_MESSBAR)
        else:
            ist = self.ist(rechner)
        return dict({"rechner": rechner, "zustand": zustand, "hinweis": hinweis, "ist": ist, "warnungen": [],
                     "befehl_laenge": None, "abgebrochen": False}, **felder)

    def _fern(self, soll, rechner, rechner_pfad=None, **kw):
        self.aufrufe.append(("fern", rechner))
        v = self.fern.get(rechner, "erhoben")
        if isinstance(v, BaseException):
            raise v
        if isinstance(v, dict):
            return v
        return self.ergebnis(rechner, v)

    # -- Daten -----------------------------------------------------------------------------------------------------
    def eintrag(self, rechner, zid, ist, grund="Grund-" + GEHEIM[:3], **mehr):
        self.abw["rechner"][rechner].append(dict({"id": zid, "ist": ist, "grund": grund, "quelle": "q", "bis": None}, **mehr))

    def zeile(self, zid, rechner=None):
        """Die Soll-Zeile `zid` (in einer Schicht oder bei `rechner`) in der Kopie."""
        suche = [b for s in self.soll["schichten"].values() for b in s.values()]
        if rechner is not None:
            suche += list(self.soll["rechner"][rechner].values())
        return next(z for liste in suche for z in liste if z["id"] == zid)

    def setze(self, rechner, urteil):
        if urteil == "begruendet":
            self.werte.setdefault(rechner, {})["mcp:blender"] = "fehlt"
            self.eintrag(rechner, "mcp:blender", "fehlt")
        elif urteil == "unbegruendet":
            self.werte.setdefault(rechner, {})["mcp:blender"] = "fehlt"
        elif urteil in ("nicht_messbar", "nicht_erreichbar"):
            self.fern[rechner] = urteil
        else:
            assert urteil == "gleich"

    # -- Aufruf ----------------------------------------------------------------------------------------------------
    def schreibe(self):
        for pfad, daten in ((self.soll_pfad, self.soll), (self.abw_pfad, self.abw), (self.rechner_pfad, self.rechner_daten)):
            pfad.write_text(json.dumps(daten), encoding="utf-8")

    def lauf(self, *argv):
        self.schreibe()
        code = kar.main(["abgleich", "--soll", str(self.soll_pfad), "--abweichungen", str(self.abw_pfad), *argv])
        gesehen = self.capsys.readouterr()
        self.out, self.err = gesehen.out, gesehen.err
        return code

    def json(self, *argv):
        code = self.lauf("--json", *argv)
        obj = json.loads(self.out)  # stdout ist genau ein JSON-Objekt (Fortschritt steht auf stderr)
        assert obj["exit"] == code
        return code, obj


@pytest.fixture
def welt(tmp_path, monkeypatch, capsys):
    w = Welt(tmp_path, monkeypatch, capsys)
    w.schreibe()
    assert kar.pruefe(w.soll_pfad, w.abw_pfad, w.rechner_pfad) == []  # die Test-Daten selbst sind gueltig
    return w


def rechner(obj, name):
    return next(r for r in obj["rechner"] if r["rechner"] == name)


def status(obj, name):
    return {z["id"]: z["status"] for z in rechner(obj, name)["zeilen"]}


def test_vergleich_gleich_exit_null(welt):
    # Faengt: alles wie Soll ergibt nicht 0 (oder ein Urteil ausser "gleich"); eine Zeile fehlt in der Ausgabe.
    code, obj = welt.json()
    assert code == 0
    assert [r["rechner"] for r in obj["rechner"]] == ["alpha", "beta", "gamma"]
    assert {r["urteil"] for r in obj["rechner"]} == {"gleich"}
    ids = {z["id"] for z in kar.soll_zeilen(welt.soll, "beta")}
    assert set(status(obj, "beta")) == ids and set(status(obj, "beta").values()) == {"gleich"}
    assert welt.lauf() == 0 and "Exit 0" in welt.out and "beta" in welt.out


def test_vergleich_begruendet_exit_null_mit_grund(welt):
    # Faengt: begruendete Abweichung bricht ab (Exit 1); der Grund fehlt in Text oder JSON.
    welt.werte["beta"] = {"mcp:blender": "fehlt"}
    welt.eintrag("beta", "mcp:blender", "fehlt", grund="GRUND-BLENDER-XYZ")
    code, obj = welt.json("--rechner", "beta")
    assert code == 0 and rechner(obj, "beta")["urteil"] == "begruendet"
    zeile = next(z for z in rechner(obj, "beta")["zeilen"] if z["id"] == "mcp:blender")
    assert zeile["status"] == "begruendet" and zeile["grund"] == "GRUND-BLENDER-XYZ"
    assert zeile["soll"] == "vorhanden" and zeile["ist"] == "fehlt"
    assert welt.lauf("--rechner", "beta") == 0
    assert "mcp:blender" in welt.out and "GRUND-BLENDER-XYZ" in welt.out and "begruendet" in welt.out


def test_vergleich_unbegruendet_exit_eins(welt):
    # Faengt: Abweichung ohne Eintrag gilt als gleich oder als begruendet.
    welt.werte["beta"] = {"mcp:blender": "fehlt"}
    code, obj = welt.json("--rechner", "beta")
    assert code == 1 and rechner(obj, "beta")["urteil"] == "unbegruendet"
    assert status(obj, "beta")["mcp:blender"] == "unbegruendet"
    assert rechner(obj, "beta")["hinweise"] == []
    assert welt.lauf("--rechner", "beta") == 1 and "unbegruendet" in welt.out and "Exit 1" in welt.out


def test_vergleich_eintrag_mit_anderem_ist_exit_eins(welt):
    # Faengt: jeder Eintrag zur id begruendet jede Abweichung (auch mit anderem `ist`); der Hinweis nennt id und `ist`.
    welt.werte["beta"] = {"mcp:blender": "fehlt"}
    welt.eintrag("beta", "mcp:blender", "ANDERES-IST")
    code, obj = welt.json("--rechner", "beta")
    assert code == 1 and status(obj, "beta")["mcp:blender"] == "unbegruendet"
    assert rechner(obj, "beta")["hinweise"] == ["Eintrag mit anderem ist: mcp:blender (Eintrag: ANDERES-IST)"]


def test_vergleich_eintrag_ist_gleich_soll_begruendet_nichts(welt):
    # Faengt (Gegenprobe): ein Eintrag, dessen `ist` dem Soll gleicht, begruendet eine Abweichung oder macht eine
    # gleiche Zeile zur Abweichung. Gemessen "fehlt", Eintrag sagt "vorhanden" (= Soll): unbegruendet.
    welt.werte["beta"] = {"mcp:blender": "fehlt"}
    welt.eintrag("beta", "mcp:blender", "vorhanden")
    code, obj = welt.json("--rechner", "beta")
    assert code == 1 and status(obj, "beta")["mcp:blender"] == "unbegruendet"
    # Gemessen "vorhanden" (gleich), Eintrag "vorhanden": bleibt gleich, nur der Hinweis "ohne Abweichung".
    welt.werte["beta"] = {}
    code, obj = welt.json("--rechner", "beta")
    assert code == 0 and status(obj, "beta")["mcp:blender"] == "gleich"
    assert rechner(obj, "beta")["hinweise"] == ["Eintrag ohne Abweichung: mcp:blender"]


def test_vergleich_eintrag_ohne_abweichung_ist_hinweis(welt):
    # Faengt: Eintrag ohne gemessene Abweichung wird Fehler (Exit 1) oder verschwindet still; Hinweis auch bei einer
    # nicht messbaren Zeile (nur bei Status gleich).
    welt.eintrag("beta", "ablage:worktrees", "scripts/raeum_orte.json:7 (O1) nennt fest D:/x")
    welt.eintrag("beta", "mcp:blender", "fehlt")
    code, obj = welt.json("--rechner", "beta")
    assert code == 0 and rechner(obj, "beta")["urteil"] == "gleich"
    assert rechner(obj, "beta")["hinweise"] == ["Eintrag ohne Abweichung: mcp:blender", "Eintrag ohne Abweichung: ablage:worktrees"]
    assert welt.lauf("--rechner", "beta") == 0 and "Hinweis: Eintrag ohne Abweichung: mcp:blender" in welt.out
    welt.werte["beta"] = {"mcp:blender": NM("fest")}
    code, obj = welt.json("--rechner", "beta")
    assert code == 4 and "Eintrag ohne Abweichung: mcp:blender" not in rechner(obj, "beta")["hinweise"]


def test_vergleich_normalform(welt):
    # Faengt: Schraegstrich, Schreibung oder Leerraum machen aus gleich eine Abweichung; `True` oder Text "1" gelten als 1.
    welt.werte["beta"] = {"ablage:worktrees": "c:\\KS\\W\\", "programm:Git.Git": "  VORHANDEN "}
    code, obj = welt.json("--rechner", "beta")
    assert code == 0 and status(obj, "beta")["ablage:worktrees"] == "gleich" and status(obj, "beta")["programm:Git.Git"] == "gleich"
    # Eintrag passt in Normalform: Leerraum und Schreibung (Text), Schraegstriche und Schluss-Strich (Ablage-Ort)
    welt.werte["beta"] = {"mcp:blender": "  FEHLT ", "ablage:worktrees": "D:\\Anders\\"}
    welt.eintrag("beta", "mcp:blender", "fehlt")
    welt.eintrag("beta", "ablage:worktrees", "d:/anders")
    code, obj = welt.json("--rechner", "beta")
    assert code == 0 and status(obj, "beta")["mcp:blender"] == "begruendet" and status(obj, "beta")["ablage:worktrees"] == "begruendet"
    # Einstellung: gleicher Typ und Wert
    welt.zeile("einstellung:autoCompactWindow")["soll"] = 1
    for ist, erwartet in ((1, "gleich"), (True, "unbegruendet"), ("1", "unbegruendet"), (2, "unbegruendet")):
        welt.werte["beta"] = {"einstellung:autoCompactWindow": ist}
        _, obj = welt.json("--rechner", "beta")
        assert status(obj, "beta")["einstellung:autoCompactWindow"] == erwartet, repr(ist)


def test_vergleich_pfad_zeile(welt):
    # Faengt: Pfad-Zeile vergleicht den Soll-Pfad mit dem Wort "vorhanden"; `soll_aus` steht unaufgeloest in der Ausgabe.
    welt.werte["beta"] = {"pfad:hauptklon": "vorhanden"}
    code, obj = welt.json("--rechner", "beta")
    z = next(z for z in rechner(obj, "beta")["zeilen"] if z["id"] == "pfad:hauptklon")
    assert code == 0 and z["status"] == "gleich" and z["soll"] == "C:/ks/B" and z["ist"] == "vorhanden"
    for ist in ("fehlt", "ist datei", "ist ordner"):
        welt.werte["beta"] = {"pfad:hauptklon": ist}
        code, obj = welt.json("--rechner", "beta")
        assert code == 1 and status(obj, "beta")["pfad:hauptklon"] == "unbegruendet", ist
    welt.eintrag("beta", "pfad:hauptklon", "ist datei")
    welt.werte["beta"] = {"pfad:hauptklon": "ist datei"}
    code, obj = welt.json("--rechner", "beta")
    assert code == 0 and status(obj, "beta")["pfad:hauptklon"] == "begruendet"
    # soll_aus: der Soll-Pfad kommt aus der rechner.json-Attrappe, nicht der Verweis selbst
    welt.soll["rechner"]["gamma"]["pfade"] = [{"id": "pfad:hauptklon", "art": "ordner", "soll_aus": kar.SOLL_AUS_KLON, "quelle": "q"}]
    code, obj = welt.json("--rechner", "gamma")
    z = next(z for z in rechner(obj, "gamma")["zeilen"] if z["id"] == "pfad:hauptklon")
    assert code == 0 and z["soll"] == "C:\\ks\\Gamma" and z["status"] == "gleich"
    assert welt.lauf("--rechner", "gamma") == 0
    assert kar.SOLL_AUS_KLON not in welt.out and "C:\\ks\\Gamma" in welt.out


@pytest.mark.parametrize("zid", ["programm:Git.Git", "mcp:fal", "anmeldung:gh", "einstellung:autoCompactWindow",
                                 "ablage:worktrees", "pfad:hauptklon"])
def test_vergleich_soll_null_nicht_messbar_exit_vier(welt, zid):
    # Faengt: gemessener Wert gegen `null` wird Abweichung (Exit 1) oder gleich; gilt fuer jede Soll-Art.
    z = welt.zeile(zid, "beta")
    z.pop("soll_aus", None)
    z["soll"] = None
    z["quelle"] = "ungemessen: kein Messweg"
    code, obj = welt.json("--rechner", "beta")
    assert code == 4 and rechner(obj, "beta")["urteil"] == "nicht_messbar"
    zeile = next(x for x in rechner(obj, "beta")["zeilen"] if x["id"] == zid)
    assert zeile["status"] == "nicht_messbar" and zeile["soll"] is None and zeile["grund"] == "Soll ungemessen"
    assert welt.lauf("--rechner", "beta") == 4 and "Soll ungemessen" in welt.out


def test_vergleich_messfehler_exit_vier(welt):
    # Faengt: nicht messbare Zeile wird gleich, "fehlt" oder verschwindet; Exit 0. Der ganze Teil (beide Programme) steht
    # auf nicht messbar, Zeilen anderer Teile bleiben gemessen.
    welt.werte["beta"] = {"programm:Git.Git": NM("winget Exit 7 unbekannt"), "programm:Zweit.Prog": NM("winget Exit 7 unbekannt")}
    code, obj = welt.json("--rechner", "beta")
    assert code == 4 and rechner(obj, "beta")["urteil"] == "nicht_messbar"
    st = status(obj, "beta")
    assert st["programm:Git.Git"] == st["programm:Zweit.Prog"] == "nicht_messbar" and st["mcp:fal"] == "gleich"
    zeile = next(z for z in rechner(obj, "beta")["zeilen"] if z["id"] == "programm:Git.Git")
    assert zeile["ist"] is None and zeile["grund"] == "winget Exit 7 unbekannt"
    # Ersatz-Messung ohne jede Zeile: nie "gleich"
    welt.werte = {}
    welt.mp.setattr(kar, "ist_lokal", lambda *a, **k: [])
    code, obj = welt.json("--nur-ich")
    assert code == 4 and set(status(obj, "alpha").values()) == {"nicht_messbar"}
    assert {z["grund"] for z in rechner(obj, "alpha")["zeilen"]} == {"Ist-Zeile fehlt"}
    # Fern-Zustand nicht messbar: der Hinweis des Rechners steht im Ergebnis, Exit 4
    welt.fern["beta"] = "nicht_messbar"
    code, obj = welt.json("--rechner", "beta")
    assert code == 4 and rechner(obj, "beta")["hinweis"] == "mcp list: orca nicht startbar"


def test_vergleich_anmeldung_offen_nie_exit_eins(welt):
    # Faengt: offene Anmeldung wird Fehler (Exit 1) oder fehlt in `anmeldungen_offen`; gh nicht startbar gilt als offen.
    welt.werte["beta"] = {"anmeldung:gh": "Anmeldung offen"}
    code, obj = welt.json("--rechner", "beta")
    assert code == 0 and rechner(obj, "beta")["urteil"] == "gleich"
    assert rechner(obj, "beta")["anmeldungen_offen"] == ["anmeldung:gh"] and status(obj, "beta")["anmeldung:gh"] == "anmeldung_offen"
    assert welt.lauf("--rechner", "beta") == 0 and "Anmeldung offen: anmeldung:gh" in welt.out
    # neben einer begruendeten Abweichung: Urteil begruendet, weiter Exit 0
    welt.setze("beta", "begruendet")
    code, obj = welt.json("--rechner", "beta")
    assert code == 0 and rechner(obj, "beta")["urteil"] == "begruendet" and rechner(obj, "beta")["anmeldungen_offen"] == ["anmeldung:gh"]
    # gh nicht startbar: nicht messbar (Exit 4), keine offene Anmeldung
    welt.werte["beta"] = {"anmeldung:gh": NM("gh nicht startbar")}
    code, obj = welt.json("--rechner", "beta")
    assert code == 4 and rechner(obj, "beta")["anmeldungen_offen"] == []


# --------------------------------------------------------------------------- #
# RV-6-W4 E1 (#4648): Schluss-Liste, feste Zeilen, rollen in --json, keine Ausgabe entkommt.
# --------------------------------------------------------------------------- #
def _ersatz_anmeldung(monkeypatch, antworten, pfade=None):
    """Ersetzt subprocess.Popen und shutil.which: antworten[programm](argv) -> (exit, stdout, stderr); stderr haengt
    nur an stdout, wenn der Aufruf stderr=subprocess.STDOUT verlangt. `pfade` wie in test_ks_abgleich_rechner.py."""
    aufrufe = []
    pfade = {} if pfade is None else pfade

    class Prozess:
        def __init__(self, argv, code, roh, kw):
            self.args = argv
            self.returncode = code
            self.stdout = io.BytesIO(roh) if kw.get("stdout") == subprocess.PIPE else None

        def wait(self, timeout=None):
            return self.returncode

        def poll(self):
            return self.returncode

        def kill(self):
            pass

    def which(name):
        return pfade.get(name, "C:/ersatz/%s.CMD" % name)

    def fake(argv, **kw):
        aufrufe.append((list(argv), kw))
        programm = Path(argv[0]).stem.lower()
        assert programm in antworten, "unerwarteter Programmaufruf: " + programm
        antwort = antworten[programm]
        if not callable(antwort):
            antwort = lambda *args, a=antwort: a
        code, aus, fehl = antwort(list(argv))
        text = "" if aus is None else aus
        if kw.get("stderr") is subprocess.STDOUT and fehl:
            text += fehl
        return Prozess(argv, code, text.encode("utf-8"), kw)

    monkeypatch.setattr(subprocess, "Popen", fake)
    monkeypatch.setattr(shutil, "which", which)
    return aufrufe


def test_vergleich_anmeldung_ausgabe_entkommt_nicht(welt):
    # Faengt: Ausgabe landet in ist, Hinweis, Schritt-Zeile oder Meldung.
    mail = "geheim-" + GEHEIM + "@example.test"
    token = "tok-" + GEHEIM
    welt.soll = {"_zweck": "Test", "_schema": 1,
                 "schichten": {"grund": {},
                               "verbund": {"anmeldungen": [_zeile("anmeldung:" + n) for n in kar.ANMELDE_PROGRAMME]}},
                 "rechner": {"alpha": {}}}
    welt.abw = {"_zweck": "Test", "_schema": 1, "rechner": {"alpha": []}, "feste_stellen": FESTE}
    welt.mp.setattr(kar, "ist_lokal", welt.echter_ist_lokal)
    geheim = mail + " " + token
    vorhanden = {
        "gh": (0, "Logged in " + geheim, ""),
        "claude": (0, json.dumps({"loggedIn": True, "user": mail, "token": token}), ""),
        "codex": (0, "Logged in " + mail, token),
        "opencode": (0, json.dumps([{"connections": [{"type": "credential", "mail": mail, "token": token}]}]), ""),
        "pi": (0, json.dumps({"status": "ready", "mail": mail, "token": token}), ""),
        "agy": (0, geheim, ""),
        "tailscale": (0, json.dumps({"BackendState": "Running", "mail": mail, "token": token}), ""),
    }
    offen = {
        "gh": (1, "", "You are not logged into any GitHub hosts. " + geheim + "\n"),
        "claude": (1, json.dumps({"loggedIn": False, "user": mail, "token": token}), geheim),
        "codex": (1, mail + " " + token, geheim + "\nNot logged in\n"),
        "opencode": (0, json.dumps([{"connections": [{"type": "env", "mail": mail, "token": token}]}]), geheim),
        "pi": (1, json.dumps({"status": "not_ready", "mail": mail, "token": token}), geheim),
        "agy": (1, "", "Error: not signed in; " + geheim + "\n"),
        "tailscale": (0, json.dumps({"BackendState": "NeedsLogin", "mail": mail, "token": token}), geheim),
    }
    unpassend = {n: (3, geheim, "fremd " + geheim) for n in kar.ANMELDE_PROGRAMME}
    for antworten, erwartet in ((vorhanden, 0), (offen, 0), (unpassend, 4)):
        aufrufe = _ersatz_anmeldung(welt.mp, antworten)
        assert welt.lauf("--nur-ich") == erwartet, welt.out + welt.err
        assert len(aufrufe) == 7
        assert mail not in welt.out + welt.err and token not in welt.out + welt.err
        code, obj = welt.json("--nur-ich")
        assert code == erwartet
        assert mail not in welt.out + welt.err and token not in welt.out + welt.err
        assert mail not in json.dumps(obj) and token not in json.dumps(obj)


def test_vergleich_schluss_liste_mit_rechnern(welt):
    # Faengt: Zeilen bleiben in den Bloecken oder ohne Rechner-Name.
    welt.soll["schichten"]["verbund"]["anmeldungen"].append(_zeile("anmeldung:claude"))
    welt.werte["alpha"] = {"anmeldung:gh": "Anmeldung offen"}
    welt.werte["beta"] = {"anmeldung:gh": "Anmeldung offen", "anmeldung:claude": NM("Antwort passt nicht")}
    welt.fern["gamma"] = "nicht_erreichbar"
    code = welt.lauf()
    assert code == 4 and code != 1
    zeilen = welt.out.splitlines()
    letzter_block = max(i for i, z in enumerate(zeilen) if z.startswith("Rechner "))
    exit_i = next(i for i, z in enumerate(zeilen) if z.startswith("Exit "))
    for erwartet in ("Anmeldung offen: anmeldung:gh (alpha)",
                     "Anmeldung offen: anmeldung:gh (beta)",
                     "Anmeldung nicht messbar: anmeldung:claude (beta)",
                     "Anmeldungen nicht erhoben: gamma (nicht erreichbar)"):
        treffer = [i for i, z in enumerate(zeilen) if z == erwartet]
        assert len(treffer) == 1, (erwartet, zeilen)
        assert letzter_block < treffer[0] < exit_i, erwartet
    assert not any(z.startswith("  Anmeldung offen:") for z in zeilen)
    assert kar.SATZ_VORHANDEN in zeilen and kar.ZEILE_NICHT_GEMESSEN in zeilen
    # ohne die nicht messbare Zeile: offene Anmeldung bleibt ohne Fehler-Exit (nie 1)
    welt.fern.pop("gamma", None)
    welt.werte["beta"] = {"anmeldung:gh": "Anmeldung offen"}
    code = welt.lauf()
    assert code == 0 and code != 1
    zeilen = welt.out.splitlines()
    assert len([z for z in zeilen if z == "Anmeldung offen: anmeldung:gh (alpha)"]) == 1
    assert len([z for z in zeilen if z == "Anmeldung offen: anmeldung:gh (beta)"]) == 1
    assert not any(z == "Anmeldung nicht messbar: anmeldung:claude (beta)" for z in zeilen)


def test_vergleich_schluss_liste_feste_zeilen(welt):
    # Faengt: feste Zeile nur bei offenen Faellen; in --json enthalten.
    satz = "vorhanden = Zugang liegt da, Gültigkeit nicht geprüft"
    # T6109 E3: die feste Zeile nennt zusaetzlich die Grenze der Haken-Pruefung (Claude-Start im Unterordner).
    zeile_un = ("Nicht gemessen, von Hand prüfen: Runner-Anmeldung, claude-swap (Installation und Konten), "
                "Anmeldungen in Orca-Profilen, weitere pi-Anbieter, Berechtigungen, "
                "Claude-Start im Unterordner: die anderen Projekt-Haken laufen dort nicht, "
                "die Regeln kommen über die persönliche Datei")
    assert kar.SATZ_VORHANDEN == satz and kar.ZEILE_NICHT_GEMESSEN == zeile_un
    assert welt.lauf() == 0
    zeilen = welt.out.splitlines()
    assert zeilen.count(satz) == 1 and zeilen.count(zeile_un) == 1
    exit_i = next(i for i, z in enumerate(zeilen) if z.startswith("Exit "))
    assert zeilen.index(satz) < zeilen.index(zeile_un) < exit_i
    code, obj = welt.json()
    assert code == 0
    assert satz not in welt.out and zeile_un not in welt.out and "Nicht gemessen" not in welt.out


def test_vergleich_json_rollen(welt):
    # Faengt: Schluessel fehlt oder ist None.
    welt.soll["schichten"]["server"] = {}
    welt.soll["rechner"]["alpha"]["rollen"] = ["worker"]
    welt.soll["rechner"]["beta"]["rollen"] = ["server", "worker"]
    welt.soll["rechner"]["gamma"].pop("rollen", None)
    code, obj = welt.json()
    assert code == 0
    assert rechner(obj, "alpha")["rollen"] == ["worker"]
    assert rechner(obj, "beta")["rollen"] == ["server", "worker"]
    assert rechner(obj, "gamma")["rollen"] == []


def test_vergleich_nicht_erreichbar_exit_drei(welt, monkeypatch):
    # Faengt: nicht erreichbar gilt als gleich (Exit 0) oder wird durch `soll: null` zu Exit 4. Der echte ist_fern()
    # laeuft mit Ersatz-subprocess.run und ersetztem orca_befehl_bestand (kein echtes orca).
    aufrufe = []

    class Prozess:  # Attrappe fuer subprocess.Popen: Exit 1, stdout als BytesIO
        def __init__(self, argv, **kw):
            aufrufe.append((list(argv), kw))
            antwort = {"id": "x", "ok": False, "error": {"code": ABGELEHNT, "message": "Fremdtext " + GEHEIM}, "_meta": {"runtimeId": None}}
            self.returncode = 1
            self.stdout = io.BytesIO(json.dumps(antwort).encode("utf-8"))

        def wait(self, timeout=None):
            return self.returncode

        def poll(self):
            return self.returncode

        def kill(self):
            pass

    monkeypatch.setattr(subprocess, "Popen", Prozess)
    monkeypatch.setattr(kar, "orca_befehl_bestand", lambda: ["orca"])
    monkeypatch.setattr(kar, "ist_fern", welt.echter_ist_fern)
    z = welt.zeile("ablage:worktrees", "gamma")
    z["soll"], z["quelle"] = None, "ungemessen: Rechner nicht erreichbar"
    code, obj = welt.json("--rechner", "gamma")
    assert code == 3 and rechner(obj, "gamma")["urteil"] == "nicht_erreichbar"
    assert set(status(obj, "gamma").values()) == {"nicht_erreichbar"}  # auch die Zeile mit soll null, nie nicht_messbar
    assert [a[0][1:3] for a in aufrufe] == [["mcp", "list"]] and all(a[1]["stdin"] is subprocess.DEVNULL for a in aufrufe)
    assert GEHEIM not in welt.out + welt.err
    assert welt.lauf("--rechner", "gamma") == 3 and "nicht_erreichbar" in welt.out


@pytest.mark.parametrize("beta,gamma,erwartet", [
    ("gleich", "nicht_erreichbar", 3),
    ("nicht_messbar", "nicht_erreichbar", 4),
    ("unbegruendet", "nicht_erreichbar", 1),
    ("unbegruendet", "nicht_messbar", 1),
    ("begruendet", "gleich", 0),
    ("begruendet", "nicht_erreichbar", 3),
    ("nicht_messbar", "begruendet", 4),
    ("gleich", "gleich", 0),
])
def test_vergleich_rangfolge(welt, beta, gamma, erwartet):
    # Faengt: der hoehere Zahlenwert gewinnt statt der Rangfolge 5 vor 1 vor 4 vor 3 vor 0 (1 gegen 3: der Wert 3 wuerde
    # den Fehler verdecken); das Urteil je Rechner stimmt.
    welt.setze("beta", beta)
    welt.setze("gamma", gamma)
    code, obj = welt.json("--rechner", "beta", "--rechner", "gamma")
    assert code == erwartet
    assert [rechner(obj, "beta")["urteil"], rechner(obj, "gamma")["urteil"]] == [beta, gamma]


def test_vergleich_datenfehler_exit_fuenf_ohne_messung(welt):
    # Faengt: bei ungueltigen Daten wird trotzdem gemessen (Ersatz-Messung ruft auf); Traceback; Exit 1 statt 5.
    welt.zeile("mcp:fal")["quelle"] = ""
    assert welt.lauf() == 5 and welt.aufrufe == [] and "Daten ungueltig" in welt.out and "quelle" in welt.out
    code = welt.lauf("--json")
    obj = json.loads(welt.out)
    assert code == 5 and obj["exit"] == 5 and obj["fehler"] and "rechner" not in obj and welt.aufrufe == []
    # soll null ohne "ungemessen:" ist ein Datenfehler (5), nie "nicht messbar" (4)
    welt.zeile("mcp:fal")["quelle"] = "q"
    welt.zeile("mcp:fal")["soll"] = None
    assert welt.lauf() == 5 and welt.aufrufe == []
    # Eintrag zeigt auf keine Soll-Zeile; Exit 5 geht vor jedem Messergebnis
    welt.zeile("mcp:fal")["soll"] = "vorhanden"
    welt.eintrag("beta", "mcp:gibtsnicht", "fehlt")
    assert welt.lauf() == 5 and welt.aufrufe == []
    # Soll-Datei fehlt
    welt.soll_pfad.write_text("{kaputt", encoding="utf-8")
    code = kar.main(["abgleich", "--soll", str(welt.soll_pfad), "--abweichungen", str(welt.abw_pfad)])
    assert code == 5 and welt.aufrufe == []


def test_vergleich_ich_nicht_erkennbar_exit_zwei(welt, monkeypatch):
    # Faengt: ohne Treffer laeuft der Befehl mit allen Rechnern als Fern-Rechner; Exit 1 oder Traceback; Meldung ohne
    # Hinweis auf --ich; Ausgabe auf stdout (im JSON-Modus gehoert nur die Meldung auf stderr).
    monkeypatch.delenv("COMPUTERNAME")
    for argv in ((), ("--json",), ("--ich", "gibtsnicht"), ("--nur-ich",)):
        assert welt.lauf(*argv) == 2, argv
        assert welt.aufrufe == [] and welt.out == "" and "--ich" in welt.err
    monkeypatch.setenv("COMPUTERNAME", "ANDERER-RECHNER")
    assert welt.lauf() == 2 and welt.aufrufe == [] and "--ich" in welt.err and "ANDERER-RECHNER" not in welt.err
    assert welt.lauf("--ich", "alpha") == 0  # --ich nennt ihn


def test_vergleich_rechnerwahl(welt, monkeypatch):
    # Faengt: der eigene Rechner geht ueber den Fern-Weg; `--nur-ich` oder `--rechner` waehlt falsch; die Schreibung
    # des Rechner-Namens entscheidet ("HANS-MINI" trifft hans-mini); ein unbekannter Name bei --rechner ist Exit 2.
    assert welt.lauf() == 0
    assert welt.aufrufe == [("lokal", "alpha"), ("fern", "beta"), ("fern", "gamma")]
    for argv, erwartet in ((("--nur-ich",), [("lokal", "alpha")]), (("--rechner", "beta"), [("fern", "beta")]),
                           (("--rechner", "alpha"), [("lokal", "alpha")]), (("--rechner", "BETA"), [("fern", "beta")]),
                           (("--rechner", "gamma", "--rechner", "alpha"), [("lokal", "alpha"), ("fern", "gamma")]),
                           (("--ich", "Beta"), [("fern", "alpha"), ("lokal", "beta"), ("fern", "gamma")]),
                           (("--ich", "beta", "--nur-ich"), [("lokal", "beta")])):
        welt.aufrufe.clear()
        assert welt.lauf(*argv) == 0, argv
        assert welt.aufrufe == erwartet, argv
    monkeypatch.setenv("COMPUTERNAME", "alpha")  # kleingeschrieben trifft ebenso
    welt.aufrufe.clear()
    assert welt.lauf("--nur-ich") == 0 and welt.aufrufe == [("lokal", "alpha")]
    welt.aufrufe.clear()
    assert welt.lauf("--rechner", "gibtsnicht") == 2 and welt.aufrufe == [] and welt.out == ""
    with pytest.raises(SystemExit) as ende:
        welt.lauf("--rechner", "beta", "--nur-ich")
    assert ende.value.code == 2 and welt.aufrufe == []


def test_vergleich_json_form(welt):
    # Faengt: Feld fehlt oder heisst anders; Fortschrittszeilen stehen auf stdout und machen das JSON ungueltig.
    welt.werte["beta"] = {"mcp:blender": "fehlt", "anmeldung:gh": "Anmeldung offen"}
    welt.eintrag("beta", "mcp:blender", "fehlt")
    welt.eintrag("beta", "ablage:worktrees", "egal")
    code, obj = welt.json()
    assert code == 0 and set(obj) == {"exit", "rechner"}
    for r in obj["rechner"]:
        # RV-6-W4 E1 (Plan Abschnitt d): je Rechner zusaetzlicher Schluessel rollen.
        assert set(r) == {"rechner", "urteil", "hinweis", "zeilen", "anmeldungen_offen", "hinweise", "warnungen", "rollen"}
        assert r["urteil"] in ("gleich", "begruendet", "unbegruendet", "nicht_erreichbar", "nicht_messbar")
        for z in r["zeilen"]:
            assert set(z) == {"id", "soll", "ist", "status", "grund"}
            assert z["status"] in ("gleich", "begruendet", "unbegruendet", "anmeldung_offen", "nicht_messbar", "nicht_erreichbar")
    assert rechner(obj, "beta")["hinweise"] == ["Eintrag ohne Abweichung: ablage:worktrees"]
    assert "KS_ABGLEICH_SCHRITT" in welt.err and "KS_ABGLEICH_SCHRITT" not in welt.out  # Fortschritt nur auf stderr
    # Programm als eigener Prozess, Daten-Fehler: ein JSON-Objekt, kein Traceback, nichts gemessen (Exit 5 vor dem Messen)
    welt.zeile("mcp:fal")["quelle"] = ""
    welt.schreibe()
    lauf = subprocess.run([sys.executable, str(SKRIPT), "abgleich", "--json", "--ich", "alpha", "--soll", str(welt.soll_pfad),
                           "--abweichungen", str(welt.abw_pfad)], cwd=WURZEL, capture_output=True, stdin=subprocess.DEVNULL,
                          timeout=60, **verborgen_kwargs())  # H6: Haenger endet als roter Test
    assert lauf.returncode == 5, lauf.stdout + lauf.stderr
    assert b"Traceback" not in lauf.stderr
    assert json.loads(lauf.stdout.decode("utf-8"))["exit"] == lauf.returncode


def test_vergleich_feste_stellen_aendern_nichts(welt):
    # Faengt: der Vergleich liest `feste_stellen` (ein Eintrag mit gleicher Fundstelle wie die id begruendet nichts).
    welt.werte["beta"] = {"mcp:blender": "fehlt"}
    _, vorher = welt.json("--rechner", "beta")
    welt.abw["feste_stellen"] = [{"fundstelle": "mcp:blender", "art": "Daten", "grund": "FEST-" + GEHEIM, "quelle": "q", "stand": "fehlt"},
                                 {"fundstelle": "anderswo", "art": "Daten", "grund": "g2", "quelle": "q2", "stand": "s2"}]
    code, nachher = welt.json("--rechner", "beta")
    assert nachher == vorher and code == 1 and GEHEIM not in welt.out


def test_vergleich_absichtliche_abweichung_exit_eins(tmp_path, monkeypatch, capsys):
    # Faengt (RV-4-4): eine Zusatz-Zeile `programm:jqlang.jq` in einer vollstaendigen Kopie der echten Soll-Datei bleibt
    # unbemerkt, oder die Probe endet mit 5 statt 1. Die Gegenprobe ohne die Zeile endet nicht mit 1.
    echt = WURZEL / "config"
    soll = json.loads((echt / "rechner_soll.json").read_text(encoding="utf-8"))
    soll["schichten"]["grund"]["programme"].append(_zeile("programm:jqlang.jq", "vorhanden"))
    w = Welt(tmp_path, monkeypatch, capsys)
    w.soll = soll
    w.abw = json.loads((echt / "rechner_abweichungen.json").read_text(encoding="utf-8"))
    w.rechner_daten = json.loads((echt / "rechner.json").read_text(encoding="utf-8"))
    monkeypatch.setenv("COMPUTERNAME", "HANS02")
    w.werte = {"hans02": {"programm:jqlang.jq": "fehlt"}}
    code, obj = w.json()
    assert code == 1 and rechner(obj, "hans02")["urteil"] == "unbegruendet"
    assert status(obj, "hans02")["programm:jqlang.jq"] == "unbegruendet"
    assert status(obj, "hans02")["programm:Git.Git"] == "gleich"
    del w.soll["schichten"]["grund"]["programme"][-1]
    w.werte = {}
    code, obj = w.json()
    # Plan RV-6-W5 E1: razer-Ablage ist gemessen; ohne die jq-Zeile endet die Gegenprobe mit 0.
    assert code == 0


def test_vergleich_echte_daten_mini_begruendet(tmp_path, monkeypatch, capsys):
    # Faengt (RV-4-2, RV-6): die echten Eintraege des hans-mini passen nicht zu den Ist-Werten des Sammlers (drei MCP-Dienste
    # fehlen; Ablage-Ort entspricht dem Soll, Eintrag nur Hinweis). autoCompactWindow ist seit RV-6 gesetzt (Ist 1000000 =
    # Soll, Eintrag entfernt); ein Ist "fehlt" bleibt ohne Eintrag unbegruendet und Exit 1.
    echt = WURZEL / "config"
    w = Welt(tmp_path, monkeypatch, capsys)
    w.soll = json.loads((echt / "rechner_soll.json").read_text(encoding="utf-8"))
    w.abw = json.loads((echt / "rechner_abweichungen.json").read_text(encoding="utf-8"))
    w.rechner_daten = json.loads((echt / "rechner.json").read_text(encoding="utf-8"))
    monkeypatch.setenv("COMPUTERNAME", "HANS02")
    # Plan RV-6-W5 E1: Claude Code laeuft auf dem Mini aus npm und fehlt als winget-Paket begruendet.
    w.werte = {"hans-mini": {"programm:Anthropic.ClaudeCode": "fehlt",
                             "mcp:blender": "fehlt", "mcp:comfy-mcp": "fehlt", "mcp:higgsfield": "fehlt",
                             "einstellung:autoCompactWindow": 1000000}}
    code, obj = w.json("--rechner", "hans-mini")
    assert code == 0 and rechner(obj, "hans-mini")["urteil"] == "begruendet"
    zeilen = {z["id"]: z for z in rechner(obj, "hans-mini")["zeilen"]}
    assert zeilen["programm:Anthropic.ClaudeCode"]["status"] == "begruendet"
    for zid in ("mcp:blender", "mcp:comfy-mcp", "mcp:higgsfield"):
        assert zeilen[zid]["status"] == "begruendet" and zeilen[zid]["grund"] == "Orca ohne Anlege-Befehl, Hans-Entscheid 2026-12-18"
    assert zeilen["einstellung:autoCompactWindow"]["status"] == "gleich"
    assert zeilen["ablage:worktrees"]["status"] == "gleich" and zeilen["ablage:worktrees"]["soll"] == "C:/ks/Bau_System.worktrees"
    assert rechner(obj, "hans-mini")["hinweise"] == ["Eintrag ohne Abweichung: ablage:worktrees"]
    # Zweiter Lauf: Ist "fehlt" ergibt ohne Eintrag unbegruendet und Exit 1.
    w.werte["hans-mini"]["einstellung:autoCompactWindow"] = "fehlt"
    code, obj = w.json("--rechner", "hans-mini")
    assert code == 1 and rechner(obj, "hans-mini")["urteil"] == "unbegruendet"
    zeilen = {z["id"]: z for z in rechner(obj, "hans-mini")["zeilen"]}
    assert zeilen["einstellung:autoCompactWindow"]["status"] == "unbegruendet"


def test_vergleich_abbruch_exit_vier(welt):
    # Faengt: Strg-C ergibt Traceback, oder der Lauf misst den naechsten Rechner weiter; ein schon beurteilter Rechner
    # geht verloren; Exit 1 statt 4 neben einer unbegruendeten Abweichung.
    welt.werte["alpha"] = {"mcp:blender": "fehlt"}  # alpha: unbegruendet, vor dem Abbruch beurteilt
    welt.fern["beta"] = KeyboardInterrupt()
    code, obj = welt.json()
    assert code == 4 and welt.aufrufe == [("lokal", "alpha"), ("fern", "beta")]  # gamma wird nicht mehr gemessen
    assert rechner(obj, "alpha")["urteil"] == "unbegruendet"
    for name in ("beta", "gamma"):
        assert rechner(obj, name)["urteil"] == "nicht_messbar" and rechner(obj, name)["hinweis"] == "abgebrochen"
        assert set(status(obj, name).values()) == {"nicht_messbar"}
    assert {z["grund"] for z in rechner(obj, "gamma")["zeilen"]} == {"abgebrochen"}
    assert welt.lauf() == 4 and "nicht messbar: abgebrochen" in welt.out
    # ist_fern() fing Strg-C selbst (Feld abgebrochen), auch bei vollstaendigem Ist: kein weiterer Rechner, Exit 4
    welt.aufrufe.clear()
    welt.fern["beta"] = welt.ergebnis("beta", "erhoben", abgebrochen=True)
    code, obj = welt.json()
    assert code == 4 and welt.aufrufe == [("lokal", "alpha"), ("fern", "beta")]
    assert rechner(obj, "beta")["urteil"] == "gleich" and rechner(obj, "gamma")["hinweis"] == "abgebrochen"
    # Strg-C im eigenen Rechner (lokale Messung)
    welt.aufrufe.clear()
    welt.fern = {"alpha": KeyboardInterrupt()}
    code, obj = welt.json()
    assert code == 4 and welt.aufrufe == [("lokal", "alpha")]
    assert {rechner(obj, n)["urteil"] for n in ("alpha", "beta", "gamma")} == {"nicht_messbar"}


def test_vergleich_unerwartete_ausnahme_nicht_messbar(welt):
    # Faengt: eine Ausnahme beim Messen endet als Traceback mit Exit 1 und liest sich als "unbegruendet"; Fremdtext der
    # Ausnahme in Ausgabe oder Hinweis; die uebrigen Rechner werden nicht mehr gemessen.
    welt.fern["beta"] = RuntimeError(GEHEIM)
    code, obj = welt.json()
    assert code == 4 and welt.aufrufe == [("lokal", "alpha"), ("fern", "beta"), ("fern", "gamma")]
    assert rechner(obj, "beta")["urteil"] == "nicht_messbar" and rechner(obj, "beta")["hinweis"] == "Messung warf eine Ausnahme: RuntimeError"
    assert set(status(obj, "beta").values()) == {"nicht_messbar"} and rechner(obj, "gamma")["urteil"] == "gleich"
    assert GEHEIM not in welt.out + welt.err and "Traceback" not in welt.err
    # neben einer unbegruendeten Abweichung eines anderen Rechners gilt die Rangfolge (1 vor 4)
    welt.werte["gamma"] = {"mcp:blender": "fehlt"}
    assert welt.lauf() == 1
    # auch die lokale Messung faengt die Mess-Grenze
    welt.fern = {"alpha": ValueError(GEHEIM)}
    code, obj = welt.json("--nur-ich")
    assert code == 4 and rechner(obj, "alpha")["hinweis"] == "Messung warf eine Ausnahme: ValueError" and GEHEIM not in welt.out + welt.err


def test_vergleich_urteil_je_rechner_vorrang(welt):
    # Faengt (Nachtrag b): der Vorrang der Urteile innerhalb eines Rechners ist je Paar fest: unbegruendet vor nicht messbar
    # vor begruendet vor gleich (nicht erreichbar steht ueber allem); jede Vertauschung zweier Stufen wird rot.
    stufen = ["nicht_erreichbar", "unbegruendet", "nicht_messbar", "begruendet", "gleich"]

    def urteil(zeilen_stati, zustand="erhoben"):
        return kar._rechner_urteil(zustand, [dict(status=s) for s in zeilen_stati])

    for i, hoch in enumerate(stufen):
        for tief in stufen[i + 1:]:
            if hoch == "nicht_erreichbar":
                assert urteil([tief], "nicht_erreichbar") == hoch, (hoch, tief)
                continue
            assert urteil([hoch, tief]) == hoch and urteil([tief, hoch]) == hoch, (hoch, tief)
    # nicht messbar auch ueber den Zustand des Rechners (Zeilen alle gleich oder begruendet)
    assert urteil(["gleich", "begruendet"], "nicht_messbar") == "nicht_messbar"
    assert urteil(["unbegruendet"], "nicht_messbar") == "unbegruendet"
    # im echten Lauf
    welt.werte["beta"] = {"mcp:blender": "fehlt", "mcp:fal": NM("fest")}
    welt.eintrag("beta", "mcp:blender", "fehlt")
    code, obj = welt.json("--rechner", "beta")
    assert code == 4 and rechner(obj, "beta")["urteil"] == "nicht_messbar"  # nicht messbar vor begruendet
    welt.werte["beta"]["programm:Zweit.Prog"] = "fehlt"
    code, obj = welt.json("--rechner", "beta")
    assert code == 1 and rechner(obj, "beta")["urteil"] == "unbegruendet"  # unbegruendet vor nicht messbar
    assert welt.lauf("--rechner", "beta") == 1 and "Urteil unbegruendet" in welt.out


def test_vergleich_warnungen_in_text_und_json(welt):
    # Faengt (Nachtrag c): die Warnung mit dem Handgriff zum offenen Terminal erscheint nicht in der Text-Ausgabe oder
    # nicht in --json (je Rechner im Feld warnungen).
    warnung = "Terminal nicht geschlossen; von Hand: orca terminal close --environment beta --terminal term-1"
    welt.fern["beta"] = welt.ergebnis("beta", "erhoben", warnungen=[warnung])
    code, obj = welt.json("--rechner", "beta", "--rechner", "gamma")
    assert code == 0
    assert rechner(obj, "beta")["warnungen"] == [warnung] and rechner(obj, "gamma")["warnungen"] == []
    assert welt.lauf("--rechner", "beta", "--rechner", "gamma") == 0
    assert "  Warnung: " + warnung in welt.out.splitlines()
    assert welt.out.count("Warnung:") == 1


def test_vergleich_rechner_ohne_soll_zeile_ist_datenfehler(welt):
    # Faengt (Nachtrag d): ein Rechner ohne jede Soll-Zeile ergibt "gleich" mit Exit 0 (Urteil aus Leere); der Lader
    # (und damit `pruefen`) meldet ihn nicht. Es wird nichts gemessen.
    for schicht in welt.soll["schichten"].values():
        for block in schicht:
            schicht[block] = []
    welt.soll["rechner"]["beta"] = {}
    welt.schreibe()
    fehler = kar.pruefe(welt.soll_pfad, welt.abw_pfad, welt.rechner_pfad)
    assert [(f.art, f.rechner, f.text) for f in fehler] == [("rechner_ohne_zeile", "beta", "Rechner ohne Soll-Zeile")]
    assert kar.main(["pruefen", "--soll", str(welt.soll_pfad), "--abweichungen", str(welt.abw_pfad)]) == 5
    assert welt.lauf() == 5 and welt.aufrufe == [] and "Rechner ohne Soll-Zeile" in welt.out
    code = welt.lauf("--json", "--rechner", "alpha")
    assert code == 5 and json.loads(welt.out)["exit"] == 5 and welt.aufrufe == []
    # eine Soll-Zeile nur aus der gemeinsamen Schicht genuegt
    welt.soll["schichten"]["grund"]["programme"] = [_zeile("programm:Git.Git")]
    welt.schreibe()
    assert kar.pruefe(welt.soll_pfad, welt.abw_pfad, welt.rechner_pfad) == []


def _strg_c(*args, **kwargs):
    raise KeyboardInterrupt


@pytest.mark.parametrize("stelle", ["laden", "auswahl", "fortschritt", "messen", "bewerten", "ausgabe_text", "ausgabe_json"])
def test_vergleich_abbruch_an_jeder_stelle(welt, monkeypatch, stelle):
    # Faengt (Nachtrag e): Strg-C ausserhalb von _messe() (beim Laden, bei der Rechner-Wahl, in der Fortschrittszeile, beim
    # Bewerten, in der Ausgabe) endet als Traceback; ein schon beurteilter Rechner (alpha, unbegruendet) geht verloren; ein
    # weiterer Rechner wird noch gemessen; Exit 1 statt 4; die Ausgabe erscheint nach Strg-C in der Ausgabe ein zweites Mal.
    welt.werte["alpha"] = {"mcp:blender": "fehlt"}  # alpha: unbegruendet, vor dem Abbruch beurteilt
    gewirft: list = []
    original_schritt, original_bewerte = kar._schritt, kar._bewerte
    if stelle == "laden":
        monkeypatch.setattr(kar, "_lade_alles", _strg_c)
    elif stelle == "auswahl":
        monkeypatch.setattr(kar, "_finde_rechner", _strg_c)
    elif stelle == "fortschritt":
        monkeypatch.setattr(kar, "_schritt", lambda text: _strg_c() if text.endswith(" beta") else original_schritt(text))
    elif stelle == "messen":
        welt.fern["beta"] = KeyboardInterrupt()
    elif stelle == "bewerten":
        def bewerte(soll, abw, name, mess, rd):
            if name == "beta" and not gewirft:
                gewirft.append(name)
                raise KeyboardInterrupt
            return original_bewerte(soll, abw, name, mess, rd)
        monkeypatch.setattr(kar, "_bewerte", bewerte)
    elif stelle == "ausgabe_text":
        def text(ergebnisse, exit_code, abgebrochen):
            print("AUSGABE-ANFANG")
            raise KeyboardInterrupt
        monkeypatch.setattr(kar, "_ausgabe_text", text)
    else:
        monkeypatch.setattr(kar, "_ausgabe_json", _strg_c)

    def fahre(*argv):
        gewirft.clear()
        welt.aufrufe.clear()
        try:
            return welt.lauf(*argv)
        except KeyboardInterrupt:
            pytest.fail("Strg-C ohne Behandlung (Traceback) an der Stelle " + stelle)

    json_modus = stelle != "ausgabe_text"
    code = fahre("--json") if json_modus else fahre()
    assert code == 4 and "Traceback" not in welt.err
    if stelle == "ausgabe_json":
        assert welt.out == ""  # nichts halb Ausgegebenes, kein zweites Mal
        return
    if stelle == "ausgabe_text":
        assert welt.out == "AUSGABE-ANFANG\n"  # nach Strg-C in der Ausgabe nicht noch einmal ausgeben
        return
    obj = json.loads(welt.out)
    assert obj["exit"] == 4
    if stelle in ("laden", "auswahl"):
        assert obj["rechner"] == [] and welt.aufrufe == []  # noch nichts gewaehlt, nichts gemessen
    else:
        assert rechner(obj, "alpha")["urteil"] == "unbegruendet"  # fertig beurteilt: bleibt
        for name in ("beta", "gamma"):
            r = rechner(obj, name)
            assert r["urteil"] == "nicht_messbar" and r["hinweis"] == "abgebrochen"
            assert {z["status"] for z in r["zeilen"]} == {"nicht_messbar"} and {z["grund"] for z in r["zeilen"]} == {"abgebrochen"}
        assert ("fern", "gamma") not in welt.aufrufe  # kein weiterer Rechner wird gemessen
        if stelle == "fortschritt":
            assert welt.aufrufe == [("lokal", "alpha")]
    # Text-Ausgabe derselben Stelle
    assert fahre() == 4 and "nicht messbar: abgebrochen" in welt.out and "Traceback" not in welt.err
    if stelle not in ("laden", "auswahl"):
        assert "Rechner alpha: Urteil unbegruendet" in welt.out and "Rechner gamma: Urteil nicht_messbar" in welt.out


def test_vergleich_daten_nur_einmal_gelesen(welt, monkeypatch):
    # Faengt (Nachtrag f): Soll-Datei, Abweichungs-Liste oder config/rechner.json werden zweimal gelesen (pruefe() und danach
    # lade_soll(), oder erneut beim Bewerten); die Messung bekommt die gemerkten Rechner-Daten nicht (rechner_daten fehlt);
    # eine Aenderung der Dateien waehrend des Laufs veraendert das Urteil oder stuerzt ab; ist_lokal() oder ist_fern() lesen
    # die rechner.json selbst noch einmal.
    gamma = welt.soll["rechner"]["gamma"]["pfade"]
    gamma[:] = [{"id": "pfad:hauptklon", "art": "ordner", "soll_aus": kar.SOLL_AUS_KLON, "quelle": "q"}]
    code, vorher = welt.json()  # Vergleichslauf mit unveraenderten Dateien
    assert code == 0 and status(vorher, "gamma")["pfad:hauptklon"] == "gleich"
    zeilen = {z["id"]: z for z in rechner(vorher, "gamma")["zeilen"]}
    assert zeilen["pfad:hauptklon"]["soll"] == "C:\\ks\\Gamma"  # soll_aus ist aufgeloest

    gelesen: list = []
    original = Path.read_text

    def zaehle(self, *args, **kwargs):
        gelesen.append(self.name)
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", zaehle)
    rds: list = []
    spy_alt = kar.fragen_aus_soll

    def spy(soll, rechner_name, rechner_pfad=None, rechner_daten=None):
        rds.append(rechner_daten)
        return spy_alt(soll, rechner_name, rechner_pfad, rechner_daten)

    monkeypatch.setattr(kar, "fragen_aus_soll", spy)
    fake_lokal, fake_fern = kar.ist_lokal, kar.ist_fern

    def nach_dem_laden_kaputt(fake):
        def messe(*args, **kwargs):
            assert kwargs.get("rechner_daten") is not None  # die gemerkten Rechner-Daten kommen bei der Messung an
            welt.soll_pfad.write_text("{kaputt", encoding="utf-8")  # waehrend des Laufs: alle drei Dateien zerstoert
            welt.abw_pfad.unlink(missing_ok=True)
            welt.rechner_pfad.write_text("{kaputt", encoding="utf-8")
            return fake(*args, **kwargs)
        return messe

    monkeypatch.setattr(kar, "ist_lokal", nach_dem_laden_kaputt(fake_lokal))
    monkeypatch.setattr(kar, "ist_fern", nach_dem_laden_kaputt(fake_fern))
    code, nachher = welt.json()
    assert code == 0 and nachher == vorher  # Aenderung der Dateien waehrend des Laufs aendert nichts
    assert Counter(n for n in gelesen if n in ("soll.json", "abw.json", "rechner.json")) == \
        {"soll.json": 1, "abw.json": 1, "rechner.json": 1}  # genau einmal, nichts nach der Messung
    assert rds and all(r is not None for r in rds)  # auch das Bewerten loest soll_aus ueber die gemerkten Daten

    # Die echten Messfunktionen lesen config/rechner.json nicht noch einmal, wenn sie die gemerkten Daten bekommen.
    monkeypatch.setattr(Path, "read_text", original)
    welt.schreibe()
    rd = kar._RechnerDaten(welt.rechner_pfad, [])
    assert rd.holen() is not None
    welt.rechner_pfad.unlink()
    soll_gamma = copy.deepcopy(welt.soll)
    fragen_gesehen: list = []

    def sammle(fragen, wurzel=None):
        fragen_gesehen.append(fragen["pfade"])
        return []

    monkeypatch.setattr(kar, "sammle", sammle)
    monkeypatch.setattr(kar, "_mcp_namen", lambda *a, **k: (set(), None, None))
    welt.echter_ist_lokal(soll_gamma, "gamma", rechner_pfad=welt.rechner_pfad, orca_befehl=["orca"], rechner_daten=rd)
    assert fragen_gesehen == [[{"id": "pfad:hauptklon", "art": "ordner", "pfad": "C:\\ks\\Gamma"}]]
    rds.clear()
    monkeypatch.setattr(kar, "_mcp_namen", lambda *a, **k: (None, "ersatz", None))  # Fern-Weg endet vor dem Terminal
    erg = welt.echter_ist_fern(soll_gamma, "gamma", rechner_pfad=welt.rechner_pfad, orca_befehl=["orca"], rechner_daten=rd)
    assert erg["zustand"] == "nicht_messbar" and rds == [rd]  # fragen_aus_soll bekam die gemerkten Daten


@pytest.mark.parametrize("datei", ["soll", "abw", "rechner"])
def test_vergleich_daten_tief_verschachtelt_exit_fuenf(welt, datei):
    # Faengt: eine tief verschachtelte JSON-Datei (RecursionError) endet als Traceback mit Exit 1 und liest sich als
    # "unbegruendet"; richtig ist Datenfehler Exit 5 ohne Messung.
    gamma = welt.soll["rechner"]["gamma"]["pfade"]
    gamma[:] = [{"id": "pfad:hauptklon", "art": "ordner", "soll_aus": kar.SOLL_AUS_KLON, "quelle": "q"}]  # liest die rechner.json
    welt.schreibe()
    pfad = {"soll": welt.soll_pfad, "abw": welt.abw_pfad, "rechner": welt.rechner_pfad}[datei]
    pfad.write_text("[" * 100000, encoding="utf-8")
    code = kar.main(["abgleich", "--soll", str(welt.soll_pfad), "--abweichungen", str(welt.abw_pfad)])
    out = welt.capsys.readouterr().out
    assert code == 5 and welt.aufrufe == [] and "RecursionError" in out and "Daten ungueltig" in out


@pytest.mark.parametrize("zustand", ["fehlt", "kaputt"])
def test_vergleich_rechner_json_immer_vorab(welt, zustand):
    # Faengt (Nachtrag g): config/rechner.json wird nur bei einer soll_aus-Zeile gelesen; fehlt sie oder ist sie kaputt und
    # keine Zeile braucht sie, laeuft die Messung trotzdem (Exit 0 oder 1 statt 5); oder sie wird mehrfach gemeldet.
    assert not any("soll_aus" in z for r in welt.soll["rechner"].values() for b in r.values() for z in b)  # keine Zeile braucht sie
    welt.schreibe()
    if zustand == "fehlt":
        welt.rechner_pfad.unlink()
    else:
        welt.rechner_pfad.write_text("{kaputt", encoding="utf-8")
    code = kar.main(["abgleich", "--soll", str(welt.soll_pfad), "--abweichungen", str(welt.abw_pfad)])
    out = welt.capsys.readouterr().out
    assert code == 5 and welt.aufrufe == [] and "rechner.json" in out and "Daten ungueltig" in out
    assert "1 Fehler" in out  # einmal gelesen, einmal gemeldet


def test_vergleich_rechner_json_gueltig_wird_einmal_gelesen(welt, monkeypatch):
    # Faengt (Nachtrag g): die immer gelesene config/rechner.json wird bei gueltigem Inhalt mehr als einmal gelesen.
    gelesen: list = []
    original = Path.read_text

    def zaehle(self, *args, **kwargs):
        gelesen.append(self.name)
        return original(self, *args, **kwargs)

    welt.schreibe()
    monkeypatch.setattr(Path, "read_text", zaehle)
    assert kar.main(["abgleich", "--soll", str(welt.soll_pfad), "--abweichungen", str(welt.abw_pfad)]) == 0
    assert gelesen.count("rechner.json") == 1


@pytest.mark.parametrize("stelle", ["schreiben", "leeren"])
@pytest.mark.parametrize("json_modus", [False, True])
def test_vergleich_ausgabe_scheitert_exit_vier(welt, monkeypatch, stelle, json_modus):
    # Faengt (Nachtrag h): ein OSError beim Schreiben oder Leeren der Ausgabe endet als Traceback (Exit 1, liest sich als
    # "unbegruendet") oder behaelt den Code des Urteils (hier unbegruendet = 1); richtig ist Exit 4 ohne Traceback.
    welt.werte["alpha"] = {"mcp:blender": "fehlt"}  # das Urteil waere unbegruendet (Exit 1), wenn die Ausgabe ginge
    assert welt.lauf() == 1  # Gegenprobe ohne Fehler in der Ausgabe

    def kaputt(*args, **kwargs):
        raise BrokenPipeError("Ausgabe zu")

    class FlushKaputt:
        """stdout, dessen Leeren scheitert (Schreiben geht an den Mitschnitt von capsys)."""

        def __init__(self, echt):
            self.echt = echt

        def write(self, text):
            return self.echt.write(text)

        flush = kaputt

    welt.schreibe()
    argv = ["abgleich", "--soll", str(welt.soll_pfad), "--abweichungen", str(welt.abw_pfad), *(["--json"] if json_modus else [])]
    with monkeypatch.context() as m:  # nur um den Aufruf; capsys liest danach mit heilem Strom
        if stelle == "schreiben":
            m.setattr(kar, "_ausgabe_json" if json_modus else "_ausgabe_text", kaputt)
        else:
            m.setattr(sys, "stdout", FlushKaputt(sys.stdout))
        try:
            code = kar.main(argv)
        except OSError:
            pytest.fail("OSError der Ausgabe ohne Behandlung (Traceback)")
    assert code == 4
    assert "Traceback" not in welt.capsys.readouterr().err


def test_vergleich_abbruch_behaelt_warnung(welt, monkeypatch):
    # Faengt (Nachtrag i): Strg-C nach der Messung (beim Bewerten) verwirft die Warnung mit dem Handgriff zum offenen
    # Terminal, obwohl das Messergebnis sie schon trug; Urteil und Hinweis muessen trotzdem "nicht_messbar" / "abgebrochen" sein.
    warnung = "Terminal nicht geschlossen; von Hand: orca terminal close --environment beta --terminal term-1"
    welt.fern["beta"] = welt.ergebnis("beta", "erhoben", warnungen=[warnung])
    original = kar._bewerte
    gewirft: list = []

    def bewerte(soll, abw, name, mess, rd):
        if name == "beta" and not gewirft:
            gewirft.append(name)
            raise KeyboardInterrupt
        return original(soll, abw, name, mess, rd)

    monkeypatch.setattr(kar, "_bewerte", bewerte)
    code, obj = welt.json()
    assert code == 4
    beta = rechner(obj, "beta")
    assert beta["urteil"] == "nicht_messbar" and beta["hinweis"] == "abgebrochen" and beta["warnungen"] == [warnung]
    assert rechner(obj, "gamma")["warnungen"] == [] and rechner(obj, "gamma")["hinweis"] == "abgebrochen"
    gewirft.clear()
    assert welt.lauf() == 4 and "  Warnung: " + warnung in welt.out.splitlines()


@pytest.mark.parametrize("json_modus", [False, True])
def test_vergleich_geschlossenes_rohr_echter_prozess(tmp_path, json_modus):
    # Faengt (Nachtrag j): bei geschlossenem stdout-Rohr scheitert Python beim Beenden ein zweites Mal am Leeren des Puffers
    # und endet mit Exit 120 statt mit dem Urteil (hier Datenfehler 5). Echter Programm-Aufruf, Datei mit Kindprozess.
    soll = tmp_path / "soll.json"
    soll.write_text("{kaputt", encoding="utf-8")  # Datenfehler: es wird nichts gemessen, kein Fremdprogramm gestartet
    leser, schreiber = os.pipe()
    os.close(leser)  # Lese-Ende zu, bevor das Kind schreibt: jedes Schreiben scheitert
    try:
        p = subprocess.run([sys.executable, "-B", str(SKRIPT), "abgleich", "--soll", str(soll), "--ich", "alpha",
                            *(["--json"] if json_modus else [])],
                           stdin=subprocess.DEVNULL, stdout=schreiber, stderr=subprocess.PIPE, timeout=60,
                           cwd=str(tmp_path), **verborgen_kwargs())
    finally:
        os.close(schreiber)
    assert p.returncode == 5, p.stderr.decode("utf-8", "replace")
    assert b"Traceback" not in p.stderr and b"Exception ignored" not in p.stderr


def test_vergleich_fortschritt_stderr_zu_lenkt_um(monkeypatch):
    # Faengt (Nachtrag j, stderr): eine geschlossene stderr-Pipe bei der Fortschrittszeile bleibt ohne Umlenken bestehen,
    # sodass jede weitere Zeile und das Beenden erneut scheitern.
    leser, schreiber = os.pipe()
    os.close(leser)
    strom = open(schreiber, "w", encoding="utf-8", closefd=False)
    try:
        monkeypatch.setattr(sys, "stderr", strom)
        kar._schritt("erste Zeile")  # scheitert am zugemachten Rohr, kein Traceback
        kar._schritt("zweite Zeile")  # nach dem Umlenken geht das Schreiben (auf devnull)
        strom.write("x")
        strom.flush()  # wirft nicht mehr
    finally:
        monkeypatch.undo()
        try:
            strom.close()
        except OSError:
            pass
        os.close(schreiber)


# --------------------------------------------------------------------------- #
# RV-4-W2-5 (#4646): Ausgabe- und Meldungswege ohne stdout/stderr, razer mit echten Daten
# --------------------------------------------------------------------------- #
def _geschlossener_strom():
    """Ein geschlossener Text-Strom mit reconfigure() (wie sys.stdout der Konsole): reconfigure und Schreiben werfen ValueError."""
    strom = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
    strom.close()
    return strom


@pytest.mark.parametrize("json_modus", [False, True])
@pytest.mark.parametrize("zustand", ["none", "geschlossen"])
def test_ausgabe_stdout_fehlt_exit_vier(welt, monkeypatch, zustand, json_modus):
    # Faengt: sys.stdout None (None.flush() -> AttributeError) oder geschlossen (reconfigure/flush -> ValueError) endet als
    # Traceback mit Exit 1 (liest sich als "unbegruendet"); richtig ist Exit 4, bei einem Datenfehler weiter Exit 5.
    welt.werte["alpha"] = {"mcp:blender": "fehlt"}  # das Urteil waere unbegruendet (Exit 1), wenn die Ausgabe ginge
    welt.schreibe()
    argv = ["abgleich", "--soll", str(welt.soll_pfad), "--abweichungen", str(welt.abw_pfad), *(["--json"] if json_modus else [])]
    with monkeypatch.context() as m:
        m.setattr(sys, "stdout", None if zustand == "none" else _geschlossener_strom())
        code = kar.main(argv)  # ohne Fix: AttributeError oder ValueError statt eines Exit-Codes
    assert code == 4
    assert "Traceback" not in welt.capsys.readouterr().err
    welt.soll_pfad.write_text("{kaputt", encoding="utf-8")  # Datenfehler bleibt Exit 5, auch wenn die Ausgabe nicht geht
    with monkeypatch.context() as m:
        m.setattr(sys, "stdout", None if zustand == "none" else _geschlossener_strom())
        assert kar.main(argv) == 5


def test_ausgabe_logikfehler_bleibt_sichtbar(welt, monkeypatch):
    # Gegenprobe (heute gruen): ein ValueError aus der Ausgabe-Logik bei OFFENEM stdout ist ein Programmfehler und darf nicht
    # zu "Ausgabe nicht schreibbar" (Exit 4) werden; rot, wenn `schreibe()` breit (ValueError/AttributeError) gefangen wird.
    def kaputt(*args, **kwargs):
        raise ValueError("Fehler in der Ausgabe-Logik")

    monkeypatch.setattr(kar, "_ausgabe_text", kaputt)
    welt.schreibe()
    with pytest.raises(ValueError):
        kar.main(["abgleich", "--soll", str(welt.soll_pfad), "--abweichungen", str(welt.abw_pfad)])


@pytest.mark.parametrize("zustand", ["none", "geschlossen"])
@pytest.mark.parametrize("meldung", [("--ich", "gibtsnicht"), ("--rechner", "gibtsnicht")])
def test_bedienfehler_ohne_stderr_exit_zwei(welt, monkeypatch, zustand, meldung):
    # Faengt: Bedienfehler-Meldung bei sys.stderr None (print schreibt nach stdout) oder geschlossen (ValueError, Traceback);
    # richtig ist Exit 2 und stdout bleibt leer.
    welt.schreibe()
    argv = ["abgleich", "--soll", str(welt.soll_pfad), "--abweichungen", str(welt.abw_pfad), *meldung]
    with monkeypatch.context() as m:
        m.setattr(sys, "stderr", None if zustand == "none" else _geschlossener_strom())
        code = kar.main(argv)
    assert code == 2
    assert welt.capsys.readouterr().out == ""


def test_schritt_ohne_stderr_nicht_auf_stdout(welt, monkeypatch):
    # Faengt: print(..., file=None) schreibt bei sys.stderr None nach stdout; die Fortschrittszeilen machen --json ungueltig.
    monkeypatch.setattr(sys, "stderr", None)
    code = welt.lauf("--json")
    zeilen = welt.out.splitlines()
    assert code == 0 and len(zeilen) == 1 and "KS_ABGLEICH_SCHRITT" not in welt.out
    assert json.loads(zeilen[0])["exit"] == 0  # stdout ist genau ein JSON-Objekt


def test_vergleich_echte_daten_razer_begruendet(tmp_path, monkeypatch, capsys):
    # Faengt (W2-5/RV-6-W1): die vier MCP-Eintraege oder die fnm-begruendete Node-Abweichung am razer fehlen
    # oder nennen eine andere id/ein anderes ist/einen falschen Grund; mcp:notion wird zu Unrecht begruendet.
    # RV-6-W1: Blender hat Hans' neuen Verzicht als Grund, die drei anderen Dienste behalten den bisherigen.
    # Echte drei Dateien, ist_fern() ersetzt; keine erwarteten Gruende aus der Datei ableiten.
    echt = WURZEL / "config"
    w = Welt(tmp_path, monkeypatch, capsys)
    w.soll = json.loads((echt / "rechner_soll.json").read_text(encoding="utf-8"))
    w.abw = json.loads((echt / "rechner_abweichungen.json").read_text(encoding="utf-8"))
    w.rechner_daten = json.loads((echt / "rechner.json").read_text(encoding="utf-8"))
    monkeypatch.setenv("COMPUTERNAME", "HANS02")
    dienste = ("mcp:blender", "mcp:comfy-mcp", "mcp:higgsfield", "mcp:magnific-job")
    w.werte = {"razer": {zid: "fehlt" for zid in dienste}}
    w.werte["razer"]["programm:OpenJS.NodeJS.LTS"] = "fehlt"
    code, obj = w.json("--rechner", "razer")
    zeilen = {z["id"]: z for z in rechner(obj, "razer")["zeilen"]}
    for zid in dienste:
        assert zeilen[zid]["status"] == "begruendet", zid
    assert zeilen["mcp:blender"]["grund"] == 'Hans 2026-12-24: "ich brauche blender gar nicht am razer"'
    for zid in ("mcp:comfy-mcp", "mcp:higgsfield", "mcp:magnific-job"):
        assert zeilen[zid]["grund"] == "Am Razer nicht in Orca eingetragen; Hans 2026-12-22: reicht übergangsweise"
    assert zeilen["programm:OpenJS.NodeJS.LTS"]["status"] == "begruendet"
    assert zeilen["programm:OpenJS.NodeJS.LTS"]["grund"] == "Node laeuft am razer ueber fnm (Schniz.fnm), nicht als winget-Paket."
    assert zeilen["mcp:fal"]["status"] == "gleich" and zeilen["mcp:notion"]["status"] == "gleich"
    # Plan RV-6-W5 E1: beide razer-Ablageorte sind gemessen; begruendete Abweichungen ergeben Exit 0.
    assert code == 0
    assert zeilen["ablage:worktrees"]["status"] == "gleich"
    assert zeilen["ablage:fremd"]["status"] == "gleich"
    w.werte["razer"]["mcp:notion"] = "fehlt"
    code, obj = w.json("--rechner", "razer")
    zeilen = {z["id"]: z for z in rechner(obj, "razer")["zeilen"]}
    assert zeilen["mcp:notion"]["status"] == "unbegruendet"
    assert rechner(obj, "razer")["urteil"] == "unbegruendet" and code == 1
