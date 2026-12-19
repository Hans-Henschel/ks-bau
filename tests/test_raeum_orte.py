"""B3: Räum-Liste `scripts/raeum_orte.json` und ihre fail-closed-Lese-Funktion (nur Dateien unter tmp_path)."""

# Rückverfolgung: test_b3_liste_form_und_pflichtfelder | Vorgabe B3 „Neu 1“ | „Eintrag-Felder (alle Pflicht)“
# Rückverfolgung: test_b3_liste_ids_eindeutig_raeumen_nur_mit_go | Vorgabe B3 „Neu 1“ | „`id` (eindeutig)“ und „bei `stellung="raeumen"` Pflicht nicht-leer“
# Rückverfolgung: test_b3_liste_o1_inhalt | Vorgabe B3 „Neu 1“ | „Inhalt jetzt: genau **ein** Eintrag `O1`“
# Rueckverfolgung: test_o1_fester_pfad_in_abweichungs_notiz | RV-3 Nachbesserung 3 | fester Raeum-Pfad braucht eine begruendete Abweichung
# Rückverfolgung: test_b3_liste_mechanik_im_worker_bekannt | Vorgabe B3 „Neu 3“ (Auftrag Schritt 2) | „jede mechanik der Liste ist im Worker behandelt“
# Rückverfolgung: test_b3_liste_jede_mechanik_der_echten_liste_laeuft_im_worker | Vorgabe B3 „Neu 3“ | „geht die Einträge der Reihe nach durch und wählt je `mechanik`“
# Rückverfolgung: test_b3_lesen_gueltige_liste_roundtrip | Vorgabe B3 „Neu 1“ | „Form: `{"version": 1, "orte": [ <eintrag>, ... ]}`“
# Rückverfolgung: test_b3_lesen_zaehlen_ohne_go_und_alter_zahl_gueltig | Vorgabe B3 „Neu 1“ | „`alter_tage` (Zahl|null)“ und „`go` (str|null“
# Rückverfolgung: test_b3_lesen_fail_closed_datei_fehlt | Vorgabe B3 „Neu 1“ | „Datei fehlt, … → es wird **nichts** geräumt, Meldung laut“
# Rückverfolgung: test_b3_lesen_fail_closed_kein_json | Vorgabe B3 „Neu 1“ | „kein gültiges JSON“
# Rückverfolgung: test_b3_lesen_fail_closed_kopf_falsch | Vorgabe B3 „Neu 1“ | „`{"version": 1, "orte": [ <eintrag>, ... ]}`“
# Rückverfolgung: test_b3_lesen_fail_closed_pflichtfeld_fehlt | Vorgabe B3 „Neu 1“ | „Pflichtfeld fehlt/falscher Typ/unbekannter Enum-Wert“
# Rückverfolgung: test_b3_lesen_fail_closed_falscher_typ | Vorgabe B3 „Neu 1“ | „Pflichtfeld fehlt/falscher Typ/unbekannter Enum-Wert“
# Rückverfolgung: test_b3_lesen_fail_closed_unbekannter_enum | Vorgabe B3 „Neu 1“ | „Pflichtfeld fehlt/falscher Typ/unbekannter Enum-Wert“
# Rückverfolgung: test_b3_lesen_fail_closed_doppelte_id | Vorgabe B3 „Neu 1“ | „doppelte `id`“
# Rückverfolgung: test_b3_lesen_aendert_eingabe_nicht | Vorgabe B3 „Neu 1“ | „Eine Datei, maschinenlesbar“
# Rückverfolgung: test_b3_lesen_fail_closed_raeumen_ohne_go | Vorgabe B3 „Neu 1“ | „`raeumen` ohne `go`“

import json
import shutil
from pathlib import Path

import pytest

from scripts import orca_ticket as ot
from scripts import worker_orte_raeumen as wo

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Importiert scripts/orca_ticket.py und den Worker; startet selbst keinen Kindprozess "
                         "(Kindnaht des Workers ist ersetzt), prüft nur Dateien unter tmp_path.",
    zustaendig="ticket-4362 / SYS-ENTRUEMPELN-01-B3",
)

# Festgelegte Namen (Bauer übernimmt): ot.raeum_liste_lesen(pfad=None) -> list[dict], wirft ot.Abbruch;
# ot.RAEUM_LISTE_PFAD; wo.MECHANIKEN; wo.raeum_liste_lesen (Modul-Name im Worker).
ECHTE_LISTE = Path(__file__).resolve().parents[1] / "scripts" / "raeum_orte.json"
FELDER = ("id", "laufwerk", "wurzel", "einheit", "mechanik", "alter_tage", "schutz", "nie", "quelle",
          "stellung", "go")
O1_WURZEL = "D:/00_AI_Projekte/01_Bau_System/Bau_System.worktrees"
O1_GO = "https://github.com/Hans-Henschel/kalter-stern/issues/4220#issuecomment-7660382890"
O1_SCHUTZ = ["S1 Ticket CLOSED", "S2 git status leer", "S3 Zweig in origin/main",
             "S4 nur bekannte ignorierte Dateien", "S5 keine arbeitende Sitzung", "keine Orca-Repo-Wurzel",
             "Sonderfall 1831", "Fremd-Werkstueck nur Einzel-Lauf"]


def _eintrag(**ueber):
    e = {"id": "T1", "laufwerk": "D:", "wurzel": "D:/x", "einheit": "ordner", "mechanik": "orca-worktree-rm",
         "alter_tage": None, "schutz": ["S1"], "nie": ["a"], "quelle": "Wert · Quelle · Konsequenz",
         "stellung": "zaehlen", "go": None}
    e.update(ueber)
    return e


def _datei(tmp_path, orte, version=1):
    p = tmp_path / "liste.json"
    p.write_text(json.dumps({"version": version, "orte": orte}), encoding="utf-8")
    return p


def _echt():
    return json.loads(ECHTE_LISTE.read_text(encoding="utf-8"))


# --- die echte Datei (Spiegel) ----------------------------------------------------------------------------


def test_b3_liste_form_und_pflichtfelder():
    # Fehler: Datei fehlt, hat falsche Form, fehlende Pflichtfelder oder unerlaubte Enum-Werte.
    daten = _echt()
    assert daten["version"] == 1 and isinstance(daten["orte"], list) and daten["orte"]
    for e in daten["orte"]:
        assert set(FELDER) <= set(e)
        assert isinstance(e["id"], str) and e["id"]
        assert e["laufwerk"] in ("C:", "D:")
        assert isinstance(e["wurzel"], str) and e["wurzel"]
        assert e["einheit"] in ("ordner", "datei", "worktree")
        assert e["mechanik"] in ("orca-worktree-rm", "ps1-kindprozess")
        assert e["alter_tage"] is None or (isinstance(e["alter_tage"], (int, float))
                                           and not isinstance(e["alter_tage"], bool))
        assert isinstance(e["schutz"], list) and all(isinstance(s, str) for s in e["schutz"])
        assert isinstance(e["nie"], list) and all(isinstance(s, str) for s in e["nie"])
        assert isinstance(e["quelle"], str) and e["quelle"].strip()
        assert e["stellung"] in ("zaehlen", "raeumen")
        assert e["go"] is None or isinstance(e["go"], str)
    # Die Lese-Funktion nimmt dieselbe Datei an (Standardpfad = echte Liste).
    assert [e["id"] for e in ot.raeum_liste_lesen()] == [e["id"] for e in daten["orte"]]
    assert Path(ot.RAEUM_LISTE_PFAD).resolve() == ECHTE_LISTE


def test_b3_liste_ids_eindeutig_raeumen_nur_mit_go():
    # Fehler: doppelte id oder ein Räum-Eintrag ohne Go-Beleg steht in der ausgelieferten Liste.
    orte = _echt()["orte"]
    ids = [e["id"] for e in orte]
    assert len(ids) == len(set(ids))
    for e in orte:
        if e["stellung"] == "raeumen":
            assert isinstance(e["go"], str) and e["go"].strip()


def test_b3_liste_o1_inhalt():
    # Fehler: O1 hat falsche Werte (Wurzel, Mechanik, Schutz, nie, Stellung, Go, Quelle ohne Gate-Hinweis).
    o1 = {e["id"]: e for e in _echt()["orte"]}["O1"]
    assert o1["laufwerk"] == "D:" and o1["wurzel"] == O1_WURZEL
    assert o1["einheit"] == "worktree" and o1["mechanik"] == "orca-worktree-rm"
    assert o1["alter_tage"] is None
    assert o1["schutz"] == O1_SCHUTZ
    assert o1["nie"] == ["Bau_System", "Bau_System.fremd", "_gesichert"]
    assert o1["stellung"] == "raeumen" and o1["go"] == O1_GO
    assert "kern_raeum_orte_eingebaut" in o1["quelle"] and "--ausfuehren" in o1["quelle"]


# RV-3 (#4645): ersetzt test_b3_liste_o1_wurzel_gleich_orca_ticket (Konstante WEGWERF_WURZEL entfernt).
def test_o1_fester_pfad_in_abweichungs_notiz():
    # Begruendung H8/V7: ersetzt den tautologischen Selbstvergleich. CI kann den echten Hauptordner
    # nicht messen; geprueft wird die zugesagte Dokumentation, nicht Gleichheit mit dem CI-Checkout.
    o1 = {e["id"]: e for e in _echt()["orte"]}["O1"]
    notiz = (Path(__file__).resolve().parents[1] / "docs/belege/4645_rechnerverbund/ABWEICHUNGEN_RV-3.md").read_text(encoding="utf-8")
    zeilen = [z for z in notiz.splitlines() if z.startswith("| ") and o1["wurzel"] in z]
    assert zeilen, "O1-Pfad fehlt in der Abweichungs-Notiz"
    assert any("Lösch-Konfiguration" in z and "nicht in RV-3 geändert" in z for z in zeilen)


def test_b3_liste_mechanik_im_worker_bekannt():
    # Fehler: ein Listeneintrag nennt eine Mechanik, die der Worker nicht kennt.
    for e in _echt()["orte"]:
        assert e["mechanik"] in wo.MECHANIKEN
    assert {"orca-worktree-rm", "ps1-kindprozess"} <= set(wo.MECHANIKEN)


def test_b3_liste_jede_mechanik_der_echten_liste_laeuft_im_worker(monkeypatch, capsys):
    # Fehler: eine Mechanik der echten Liste ist im Worker nicht behandelt (Eintrag fehlt in der Ausgabe).
    # B8: ps1-kindprozess (C1) ruft ein Kind mit ps1-förmiger Ausgabe statt O1-JSON; PowerShell/Kern-Gate sind ersetzt.
    def kind(argv):
        if any(str(a).endswith("temp_aufraeumen.ps1") for a in argv):
            return 0, "2026-12-13 05:00:00 [PROBE] Probe SUMME = 0,00 GB\n", ""
        return 0, json.dumps({"routine": "orte-raeumen", "geraeumt": [], "uebersprungen": [], "melden": [],
                              "warnungen": []}), ""
    monkeypatch.setattr(wo, "_kind", kind, raising=False)
    monkeypatch.setattr(shutil, "which", lambda n, *a, **k: "C:/fake/pwsh.exe" if n == "pwsh" else None)
    monkeypatch.setattr(wo, "kern_raeum_orte_eingebaut", lambda: False, raising=False)
    wo.main(["--json"])
    ausgabe = json.loads(capsys.readouterr().out)
    assert set(ausgabe["eintraege"]) == {e["id"] for e in _echt()["orte"]}


# --- Lese-Funktion fail-closed (tmp-Dateien) --------------------------------------------------------------


def test_b3_lesen_gueltige_liste_roundtrip(tmp_path):
    # Fehler: eine gültige Liste wird abgelehnt oder verändert zurückgegeben.
    orte = [_eintrag(id="A"), _eintrag(id="B", stellung="raeumen", go="https://x/1")]
    ergebnis = ot.raeum_liste_lesen(_datei(tmp_path, orte))
    assert [e["id"] for e in ergebnis] == ["A", "B"]
    assert ergebnis[1]["go"] == "https://x/1" and ergebnis[0]["go"] is None


@pytest.mark.parametrize("alter", [None, 7, 0.5])
def test_b3_lesen_zaehlen_ohne_go_und_alter_zahl_gueltig(tmp_path, alter):
    # Fehler: Zahl/null bei alter_tage oder go=null bei zaehlen wird zu streng abgelehnt.
    ergebnis = ot.raeum_liste_lesen(_datei(tmp_path, [_eintrag(alter_tage=alter, stellung="zaehlen", go=None)]))
    assert ergebnis[0]["alter_tage"] == alter


def test_b3_lesen_fail_closed_datei_fehlt(tmp_path):
    # Fehler: fehlende Datei gilt als leere Liste (still nichts) oder wirft keinen Abbruch.
    with pytest.raises(ot.Abbruch) as exc:
        ot.raeum_liste_lesen(tmp_path / "gibt_es_nicht.json")
    assert str(exc.value).strip()


def test_b3_lesen_fail_closed_kein_json(tmp_path):
    # Fehler: kaputtes JSON wird als leere Liste oder als JSON-Fehler statt Abbruch durchgereicht.
    p = tmp_path / "kaputt.json"
    p.write_text("{ nicht json", encoding="utf-8")
    with pytest.raises(ot.Abbruch):
        ot.raeum_liste_lesen(p)


@pytest.mark.parametrize("inhalt", [
    [],                                   # kein Objekt
    {"orte": []},                         # version fehlt
    {"version": 2, "orte": []},           # unbekannte Version
    {"version": 1},                       # orte fehlt
    {"version": 1, "orte": {}},           # orte kein Array
    {"version": 1, "orte": [5]},          # Eintrag kein Objekt
])
def test_b3_lesen_fail_closed_kopf_falsch(tmp_path, inhalt):
    # Fehler: ein falscher Kopf (Version/orte) wird akzeptiert.
    p = tmp_path / "kopf.json"
    p.write_text(json.dumps(inhalt), encoding="utf-8")
    with pytest.raises(ot.Abbruch):
        ot.raeum_liste_lesen(p)


@pytest.mark.parametrize("feld", FELDER)
def test_b3_lesen_fail_closed_pflichtfeld_fehlt(tmp_path, feld):
    # Fehler: ein fehlendes Pflichtfeld wird mit Vorgabewert ergänzt; die Meldung nennt das Feld nicht.
    e = _eintrag()
    del e[feld]
    with pytest.raises(ot.Abbruch) as exc:
        ot.raeum_liste_lesen(_datei(tmp_path, [e]))
    assert feld in str(exc.value)


@pytest.mark.parametrize("feld,wert", [
    ("id", 5), ("id", ""), ("laufwerk", 5), ("wurzel", ["x"]), ("einheit", None), ("mechanik", 1),
    ("alter_tage", "7"), ("alter_tage", True), ("schutz", "S1"), ("schutz", [1]), ("nie", "a"), ("nie", [None]),
    ("quelle", 3), ("stellung", None), ("go", 5),
])
def test_b3_lesen_fail_closed_falscher_typ(tmp_path, feld, wert):
    # Fehler: ein Feld mit falschem Typ wird angenommen (str statt Liste, Wahrheitswert als Zahl).
    with pytest.raises(ot.Abbruch) as exc:
        ot.raeum_liste_lesen(_datei(tmp_path, [_eintrag(**{feld: wert})]))
    assert feld in str(exc.value)


@pytest.mark.parametrize("feld,wert", [
    ("laufwerk", "E:"), ("laufwerk", "d:"), ("einheit", "verzeichnis"), ("mechanik", "rm-rf"),
    ("stellung", "loeschen"), ("stellung", "RAEUMEN"),
])
def test_b3_lesen_fail_closed_unbekannter_enum(tmp_path, feld, wert):
    # Fehler: ein unbekannter Enum-Wert (z. B. neue Stellung) wird als räumend oder zählend gedeutet.
    with pytest.raises(ot.Abbruch) as exc:
        ot.raeum_liste_lesen(_datei(tmp_path, [_eintrag(**{feld: wert})]))
    assert feld in str(exc.value)


def test_b3_lesen_fail_closed_doppelte_id(tmp_path):
    # Fehler: zwei Einträge mit derselben id; der zweite überschreibt den ersten still.
    with pytest.raises(ot.Abbruch) as exc:
        ot.raeum_liste_lesen(_datei(tmp_path, [_eintrag(id="O1"), _eintrag(id="O1")]))
    assert "O1" in str(exc.value)


@pytest.mark.parametrize("go", [None, "", "   "])
def test_b3_lesen_fail_closed_raeumen_ohne_go(tmp_path, go):
    # Fehler: ein Räum-Eintrag ohne Go-Beleg wird geliefert und könnte löschen.
    with pytest.raises(ot.Abbruch) as exc:
        ot.raeum_liste_lesen(_datei(tmp_path, [_eintrag(stellung="raeumen", go=go)]))
    assert "go" in str(exc.value)


def test_b3_lesen_aendert_eingabe_nicht(tmp_path):
    # Absicherung: Lesen liefert eine unabhängige Kopie (der Aufrufer darf sie verändern).
    orte = [_eintrag(id="A")]
    p = _datei(tmp_path, orte)
    erste = ot.raeum_liste_lesen(p)
    erste[0]["id"] = "X"
    assert ot.raeum_liste_lesen(p)[0]["id"] == "A"
