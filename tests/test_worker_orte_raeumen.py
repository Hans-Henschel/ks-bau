"""B3: Worker `scripts/worker_orte_raeumen.py` über die Kindprozess-Naht `_kind` (kein echter Prozess)."""

# Rückverfolgung: test_b3_worker_ausfuehren_nur_bei_raeumen | Vorgabe B3 „Neu 3“ | „`--ausfuehren` wird nur an Einträge mit `stellung == "raeumen"` weitergereicht“
# Rückverfolgung: test_b3_worker_zaehlen_immer_trockenlauf | Vorgabe B3 „Neu 3“ | „`zaehlen`-Einträge laufen immer als Trockenlauf“
# Rückverfolgung: test_b3_worker_kind_aufruf_form | Vorgabe B3 „Neu 3“ | „Kindprozess `python scripts/orca_ticket.py wegwerf --json [--ausfuehren]`“
# Rückverfolgung: test_b8_worker_ps1_kind_statt_warnung | Vorgabe B8 „Neu 3“ | „B8 löst die B3-Zusage `ps1-kindprozess erst in B8` ein (Vorgabe B3 »Neu 3«)“
# Rückverfolgung: test_b3_worker_kind_exit_fehler | Vorgabe B3 „Neu 3“ | „Exit 1, wenn … ein Kindprozess mit Exit ≠ 0 endet“
# Rückverfolgung: test_b3_worker_kind_kaputtes_json | Vorgabe B3 „Neu 3“ | „oder kein lesbares JSON liefert (Text der letzten stderr-Zeilen in `warnungen`)“
# Rückverfolgung: test_b3_worker_ungueltige_liste_exit_1_kein_kind | Vorgabe B3 „Neu 3“ | „Exit 1, wenn die Räum-Liste ungültig ist“
# Rückverfolgung: test_b3_worker_ausgabe_schluessel_und_ort | Vorgabe B3 „Neu 3“ | „jeder Listeneintrag trägt `ort: <id>`“
# Rückverfolgung: test_b3_worker_ausgabe_text_ohne_json | Vorgabe B3 „Neu 3“ | „`python scripts/worker_orte_raeumen.py [--ausfuehren] [--json]`“
# Rückverfolgung: test_b3_worker_weiter_nach_kindfehler | Vorgabe B3 „Neu 3“ | „geht die Einträge der Reihe nach durch“

import json
import shutil
import sys
from pathlib import Path

import pytest

from scripts import worker_orte_raeumen as wo

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Importiert den Worker, der Kindprozesse startet; die Kindnaht `_kind` ist in jedem "
                         "Test ersetzt, es läuft kein echter Prozess.",
    zustaendig="ticket-4362 / SYS-ENTRUEMPELN-01-B3",
)

# Festgelegte Namen (Bauer übernimmt): wo._kind(argv) -> (rc, stdout, stderr); wo.raeum_liste_lesen (Modul-Name,
# vom Worker über sein Modul-Global gerufen); wo.MECHANIKEN; wo.main(argv=None) -> int.


def _eintrag(i, mechanik="orca-worktree-rm", stellung="raeumen"):
    return {"id": i, "laufwerk": "D:", "wurzel": "D:/x/" + i, "einheit": "worktree", "mechanik": mechanik,
            "alter_tage": None, "schutz": ["S1"], "nie": ["a"], "quelle": "Wert · Quelle · Konsequenz",
            "stellung": stellung, "go": "https://x/1" if stellung == "raeumen" else None}


def _liste(monkeypatch, tmp_path, orte):
    """Echte Lese-Funktion des Workers, auf eine tmp-Datei gelenkt (so fängt der Worker dieselbe Abbruch-Klasse)."""
    echt = wo.raeum_liste_lesen
    p = tmp_path / "liste.json"
    p.write_text(json.dumps({"version": 1, "orte": orte}), encoding="utf-8")
    monkeypatch.setattr(wo, "raeum_liste_lesen", lambda *a, **k: echt(p))
    return p


class Kind:
    def __init__(self, antworten=None):
        self.aufrufe = []
        self.antworten = antworten or {}

    def __call__(self, argv):
        self.aufrufe.append(list(argv))
        a = self.antworten.get(len(self.aufrufe))
        if a is not None:
            return a
        return 0, json.dumps({
            "routine": "orte-raeumen", "ausfuehren": "--ausfuehren" in argv, "eintrag": "O1",
            "geraeumt": [{"nr": 11, "grund": "geraeumt", "detail": "weg"}],
            "uebersprungen": [{"nr": 12, "grund": "ungesichert", "detail": "x.py"}],
            "melden": [{"nr": 13, "grund": "m", "detail": "d"}],
            "warnungen": [{"text": "kind-warnung"}], "zusatzzahl": 0, "kandidaten": 3,
            "kommentar_entwurf": None}), ""


@pytest.fixture
def kind(monkeypatch):
    k = Kind()
    monkeypatch.setattr(wo, "_kind", k, raising=False)
    return k


def _lauf(capsys, *args):
    rc = wo.main(list(args))
    ausgabe = capsys.readouterr()
    return rc, ausgabe


def _alles(teil):
    return json.dumps(teil, ensure_ascii=False)


@pytest.mark.parametrize("flag,stellung,erwartet", [
    (True, "raeumen", True),
    (False, "raeumen", False),
    (True, "zaehlen", False),
    (False, "zaehlen", False),
])
def test_b3_worker_ausfuehren_nur_bei_raeumen(monkeypatch, tmp_path, capsys, kind, flag, stellung, erwartet):
    # Fehler: `--ausfuehren` geht an einen zaehlen-Eintrag oder fehlt bei einem raeumen-Eintrag.
    _liste(monkeypatch, tmp_path, [_eintrag("O1", stellung=stellung)])
    rc, ausgabe = _lauf(capsys, "--json", *(["--ausfuehren"] if flag else []))
    assert rc == 0 and len(kind.aufrufe) == 1
    assert ("--ausfuehren" in kind.aufrufe[0]) is erwartet
    assert json.loads(ausgabe.out)["ausfuehren"] is flag


def test_b3_worker_zaehlen_immer_trockenlauf(monkeypatch, tmp_path, capsys, kind):
    # Fehler: ein gemischter Lauf reicht `--ausfuehren` an alle Einträge statt nur an die räumenden.
    _liste(monkeypatch, tmp_path, [_eintrag("O1", stellung="raeumen"), _eintrag("O2", stellung="zaehlen")])
    rc, _ = _lauf(capsys, "--json", "--ausfuehren")
    assert rc == 0 and len(kind.aufrufe) == 2
    assert "--ausfuehren" in kind.aufrufe[0] and "--ausfuehren" not in kind.aufrufe[1]


def test_b3_worker_kind_aufruf_form(monkeypatch, tmp_path, capsys, kind):
    # Fehler: falscher Interpreter, falsches Skript oder fehlendes --json im Kindaufruf.
    _liste(monkeypatch, tmp_path, [_eintrag("O1")])
    _lauf(capsys, "--json", "--ausfuehren")
    argv = kind.aufrufe[0]
    assert argv[0] == sys.executable
    assert Path(argv[1]).name == "orca_ticket.py" and Path(argv[1]).parent.name == "scripts"
    assert argv[2:] == ["wegwerf", "--json", "--ausfuehren"]


def test_b8_worker_ps1_kind_statt_warnung(monkeypatch, tmp_path, capsys, kind):
    # B8 löst die B3-Zusage `ps1-kindprozess erst in B8` ein (Vorgabe B3 »Neu 3«): ersetzt
    # test_b3_worker_ps1_nur_warnung_kein_kind, das den alten Warn-Zweig pinnte.
    # Fehler: ps1-kindprozess meldet wieder nur die Warnung „erst in B8“, ruft den orca-Weg auf oder bricht den Lauf ab.
    monkeypatch.setattr(shutil, "which", lambda n, *a, **k: "C:/fake/pwsh.exe" if n == "pwsh" else None)
    monkeypatch.setattr(wo, "kern_raeum_orte_eingebaut", lambda: True, raising=False)
    c1 = _eintrag("C1", mechanik="ps1-kindprozess")
    c1.update(laufwerk="C:", wurzel="C:/Users/x/Temp", einheit="ordner", alter_tage=7)  # benutzerpfad-ok: Testwert fuer C1-Wurzel, nur Text, kein Zugriff
    _liste(monkeypatch, tmp_path, [c1, _eintrag("O1")])
    # Naht-Korrektur Runde 2: mit -Ausfuehren liefert die echte ps1 zusätzlich die Zeile „Nachpruefung vor dem
    # Loeschen“ (scripts/temp_aufraeumen_lib.ps1 Z. 498); der Worker lehnt sonst als „unlesbare Kind-Ausgabe“ ab
    # (scripts/worker_orte_raeumen.py _ps1_teil).
    ps1_aus = ("2026-12-13 05:00:00 [ECHT] Probe SUMME = 0,00 GB\n"
               "2026-12-13 05:00:00 [ECHT] Nachpruefung vor dem Loeschen: wieder-aktiv(uebersprungen)=0 "
               "Reparse-Pfad(uebersprungen)=0 Schutz/Scan-Fehler(uebersprungen)=0; Loeschen fehlgeschlagen gesamt=0\n")
    orig = kind.__call__
    kind_ps1 = []

    def weiche(argv):
        if any(str(a).endswith("temp_aufraeumen.ps1") for a in argv):
            kind_ps1.append(list(argv))
            return 0, ps1_aus, ""
        return orig(argv)

    monkeypatch.setattr(wo, "_kind", weiche, raising=False)
    rc, ausgabe = _lauf(capsys, "--json", "--ausfuehren")
    teil = json.loads(ausgabe.out)
    assert rc == 0
    assert len(kind_ps1) == 1 and len(kind.aufrufe) == 1 and "wegwerf" in kind.aufrufe[0]   # C1 über ps1, O1 über orca
    assert "erst in B8" not in _alles(teil["warnungen"])
    assert "C1" in teil["eintraege"] and "O1" in teil["eintraege"]


def test_b3_worker_kind_exit_fehler(monkeypatch, tmp_path, capsys):
    # Fehler: Kind-Exit 1 wird als Erfolg gewertet oder die Ursache (letzte stderr-Zeile) geht verloren.
    k = Kind({1: (1, "", "Zeile eins\nABBRUCH: Raeum-Liste ungueltig")})
    monkeypatch.setattr(wo, "_kind", k, raising=False)
    _liste(monkeypatch, tmp_path, [_eintrag("O1")])
    rc, ausgabe = _lauf(capsys, "--json")
    assert rc == 1
    assert "Raeum-Liste ungueltig" in _alles(json.loads(ausgabe.out)["warnungen"])


@pytest.mark.parametrize("stdout", ["", "kein json", "[1, 2]"])
def test_b3_worker_kind_kaputtes_json(monkeypatch, tmp_path, capsys, stdout):
    # Fehler: unlesbare oder falsch geformte Kind-Ausgabe wird als leerer Erfolg gezählt.
    k = Kind({1: (0, stdout, "stderr-letzte-zeile")})
    monkeypatch.setattr(wo, "_kind", k, raising=False)
    _liste(monkeypatch, tmp_path, [_eintrag("O1")])
    rc, ausgabe = _lauf(capsys, "--json")
    assert rc == 1
    assert "stderr-letzte-zeile" in _alles(json.loads(ausgabe.out)["warnungen"])


def test_b3_worker_weiter_nach_kindfehler(monkeypatch, tmp_path, capsys):
    # Fehler: nach einem Kindfehler werden die übrigen Einträge nicht mehr bearbeitet.
    k = Kind({1: (1, "", "kaputt")})
    monkeypatch.setattr(wo, "_kind", k, raising=False)
    _liste(monkeypatch, tmp_path, [_eintrag("O1"), _eintrag("O2", stellung="zaehlen")])
    rc, ausgabe = _lauf(capsys, "--json")
    assert rc == 1 and len(k.aufrufe) == 2
    assert "O2" in json.loads(ausgabe.out)["eintraege"]


@pytest.mark.parametrize("inhalt", ["{ kein json", json.dumps({"version": 1, "orte": [{"id": "O1"}]})])
def test_b3_worker_ungueltige_liste_exit_1_kein_kind(monkeypatch, tmp_path, capsys, kind, inhalt):
    # Fehler: ungültige Liste → der Worker räumt/zählt trotzdem oder schweigt (kein laut-Fehler).
    echt = wo.raeum_liste_lesen
    p = tmp_path / "kaputt.json"
    p.write_text(inhalt, encoding="utf-8")
    monkeypatch.setattr(wo, "raeum_liste_lesen", lambda *a, **k: echt(p))
    rc, ausgabe = _lauf(capsys, "--json", "--ausfuehren")
    assert rc == 1 and kind.aufrufe == []
    assert "FEHLER" in ausgabe.err


def test_b3_worker_ausgabe_schluessel_und_ort(monkeypatch, tmp_path, capsys, kind):
    # Fehler: Ausgabe-Schlüssel weichen vom Worker-Vertrag ab oder Listeneinträge tragen keinen `ort`.
    _liste(monkeypatch, tmp_path, [_eintrag("O1"), _eintrag("O2", stellung="zaehlen")])
    rc, ausgabe = _lauf(capsys, "--json", "--ausfuehren")
    teil = json.loads(ausgabe.out)
    assert rc == 0
    assert set(teil) == {"routine", "ausfuehren", "eintraege", "geraeumt", "uebersprungen", "melden", "warnungen"}
    assert teil["routine"] == "orte-raeumen" and teil["ausfuehren"] is True
    assert set(teil["eintraege"]) == {"O1", "O2"}
    for liste in ("geraeumt", "uebersprungen", "melden"):
        assert sorted(e["ort"] for e in teil[liste]) == ["O1", "O2"]       # Vereinigung beider Kinder
        assert all({"nr", "grund", "detail"} <= set(e) for e in teil[liste])
    assert any(w.get("ort") == "O1" for w in teil["warnungen"] if isinstance(w, dict))
    assert teil["eintraege"]["O1"]["kandidaten"] == 3


def test_b3_worker_ausgabe_text_ohne_json(monkeypatch, tmp_path, capsys, kind):
    # Fehler: ohne --json wird kein lesbarer Text ausgegeben (oder doch JSON).
    _liste(monkeypatch, tmp_path, [_eintrag("O1")])
    rc, ausgabe = _lauf(capsys)
    assert rc == 0 and ausgabe.out.strip()
    with pytest.raises(ValueError):
        json.loads(ausgabe.out)
    assert "--json" in kind.aufrufe[0]   # das Kind liefert immer JSON
