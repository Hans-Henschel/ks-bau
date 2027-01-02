"""W8b-E3: keine Modell-/Netz-Aufrufe; Grenzen durch lokale Fakes ersetzt."""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import threading

import pytest

from scripts import go_nachpruefung as gn

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Ein echter Kindprozess startet scripts/go_nachpruefung.py ohne PYTHONPATH; nur so ist "
                         "belegt, dass alle Top-Level-Imports ohne den pytest-Importpfad tragen (ein Import im "
                         "Testprozess erbt sys.path und sys.modules).",
    zustaendig="Ticket #1510",
)


def test_nachpruefung_cli_importe_ohne_pythonpath():
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    # --help beendet nach allen Imports, vor Datei-Lesen und Modell-Laeufen.
    # 60 s: grosszuegiger Test-Haengerschutz nach testbau H6, kein Pipeline-Limit.
    result = subprocess.run(
        [sys.executable, "scripts/go_nachpruefung.py", "--help"],
        cwd=Path(__file__).resolve().parents[1], env=env,
        capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "--datei DATEI" in result.stdout
    assert not result.stderr


@pytest.fixture(autouse=True)
def freigabe_isoliert(monkeypatch):
    # Diese Alt-Tests pruefen Familie/Lesevertrag mit erfundenen Modellen.
    # Die echte GO-Wahl samt Belegfilter prueft test_pruef_freigabe.py separat.
    import pruef_freigabe
    monkeypatch.setattr(pruef_freigabe, "freigabe_gueltig", lambda *a, **kw: (True, ""))


@pytest.fixture
def fall():
    # Formale Quelle: langstack_ernte_urteil.beispiel_bauen (W1e), nicht eigene Keys.
    return {"id": "fall", "input": {"prompt": "ORIGINAL-PROMPT\nVolltext",
            "papier": [{"name": "plan.md", "sha256": "hash", "text": "PAPIER\nVolltext"}]},
            "expected": {"verdict": "GO", "begruendung": "ORIGINAL-ANTWORT\nGate: GO",
                         "begruendung_gekuerzt": False},
            "metadata": {"pruefung_id": "original-id", "pruef_platz": "1",
                         "pruef_versuch": "2", "model": "original", "cli": "opencode",
                         "pruef_art": "audit", "commit": "commit-stand", "stand": "sauber"}}


@pytest.fixture
def auswahl(monkeypatch):
    import pruefer_rotation
    familien = {"original": "A", "gleich": "A", "ohne-karte": "B", "fremd": "B", "andere-cli": "C"}
    monkeypatch.setattr(gn.gc, "familie", familien.get)
    monkeypatch.setattr(gn.gc, "konto", lambda *a, **kw: "fake-konto")
    # Registry und lokale Rotations-Datei sind Grenzen; Familienfilter bleibt echt.
    modelle = [("opencode", "gleich"), ("claude", "andere-cli"),
               ("opencode", "ohne-karte"), ("opencode", "fremd")]
    monkeypatch.setattr(gn.eskalation, "_rufbare_modelle", lambda *a: modelle)
    monkeypatch.setattr(pruefer_rotation, "lies_sperren", lambda *a: {})
    monkeypatch.setattr(pruefer_rotation, "sortiere", lambda roh, **kw: roh)
    karte = {paar: {"freigabe": ["pruefung"]} for paar in modelle}
    karte[("opencode", "ohne-karte")] = {"freigabe": ["bau"]}
    import modellkarte
    monkeypatch.setattr(modellkarte, "kategorie_quelle", lambda: karte)
    monkeypatch.setattr(gn.gc, "_pruefkarte", lambda: karte)
    monkeypatch.setattr(gn.eskalation, "_bau_freigabe_quelle", lambda: {
        p: {"pruefung"} for p in modelle})
    return karte


@pytest.fixture
def lauf(monkeypatch, tmp_path, auswahl):
    ordner, aufrufe, werte = [], [], []

    def basis(_id):
        p = tmp_path / str(len(ordner))
        p.mkdir()
        ordner.append(p)
        return p

    def export(commit, p):
        assert commit == "commit-stand"
        stand = p / "stand"
        stand.mkdir()
        return stand

    def adapter(cli, model, prompt, timeout, **kw):
        aufrufe.append((cli, model, Path(prompt).read_text(encoding="utf-8"), timeout, kw))
        assert cli == "opencode"
        assert model == "fremd"
        assert timeout is None
        assert kw["pruef_art"] == "go_nachpruefung"
        assert kw["effort"] == gn.eskalation.regel_denkstufe(cli, model)
        assert kw["wahl_grund"].startswith("Wahl go_nachpruefung: " + cli + "/" + model)
        assert "blind_ordner" not in kw
        assert Path(kw["stand_ordner"]).parent == kw["papier_ordner"]
        assert kw["papier_datei"] == [str(Path(prompt).resolve())]
        assert (kw["stille_max"], kw["anlauf_stille_max"]) == (900, 1800)
        # Der echte E0-Rollen-Bauer muss ein lokales Profil erzeugt haben.
        assert (kw["papier_ordner"] / "opencode.json").is_file()
        return sauber()

    monkeypatch.setattr(gn.gc, "_blind_basis_anlegen", basis)
    monkeypatch.setattr(gn.gc, "_stand_exportieren", export)
    monkeypatch.setattr(gn.gc, "_blind_plugin_eintrag", lambda: {})
    monkeypatch.setattr(gn.gc, "run_adapter", adapter)
    monkeypatch.setattr(gn.lb, "go_vermerk", lambda *a, **kw: werte.append((a, kw)) or "geschrieben")
    return ordner, aufrufe, werte


def sauber(urteil="stimmte"):
    return {"adapter_exit": 0, "returncode": 0, "run_status": "ok",
            "raw_output": "BELEG: scripts/a.py:3 korrekt\nNACHPRUEFUNG: " + urteil,
            "lese_nachweis": {"zustand": "belegt_ohne_fremd", "fremd_gelesen": [], "fremd_versucht": []}}


def test_familien_ausschluss_greift(auswahl, capsys, monkeypatch):
    # Echte kandidaten-Funktion: nur Registry/Rotation sind lokale Grenzen.
    kandidaten = gn.eskalation.kandidaten
    aufrufe = []

    def erfasst(rolle, ausschluss_familien=(), **kw):
        liste = kandidaten(rolle, ausschluss_familien=ausschluss_familien, **kw)
        aufrufe.append((rolle, ausschluss_familien, liste))
        return liste

    monkeypatch.setattr(gn.eskalation, "kandidaten", erfasst)
    assert gn.modell_waehlen("original")["model"] == "fremd"
    assert len(aufrufe) == 1
    rolle, ausgeschlossen, liste = aufrufe[0]
    assert (rolle, ausgeschlossen) == ("pruefer", ("A",))
    assert liste
    assert all(gn.gc.familie(k["model"]) != "A" for k in liste)
    assert "gleich" not in [k["model"] for k in liste]
    log = capsys.readouterr().out
    assert "waehle('go_nachpruefung', ausschluss_familien=('A',))" in log


@pytest.mark.parametrize("modell", ["gleich", "unbekannt"])
@pytest.mark.parametrize("mit_fremdem", [True, False])
def test_fehlerhafte_kandidatenliste_keine_gleiche_oder_unbekannte_familie(
        auswahl, monkeypatch, capsys, modell, mit_fremdem):
    # Gezielt defekte Systemantwort: der lokale Schutz selbst bleibt echt.
    liste = [{"cli": "opencode", "model": modell, "familie": "B", "konto": "fake-konto"}]
    if mit_fremdem:
        liste.append({"cli": "opencode", "model": "fremd", "familie": "B", "konto": "fake-konto"})
    auswahl[("opencode", modell)] = {"freigabe": ["pruefung"]}
    monkeypatch.setattr(gn.eskalation, "kandidaten", lambda *a, **kw: liste)
    if mit_fremdem:
        assert gn.modell_waehlen("original")["model"] == "fremd"
    else:
        with pytest.raises(ValueError, match="kein opencode-Nachpruefer"):
            gn.modell_waehlen("original")
    assert ("ausgeschlossen opencode/%s: Hersteller-Familie unbekannt oder gleich A" %
            modell) in capsys.readouterr().out


def test_karten_filter_greift(auswahl, capsys):
    assert gn.modell_waehlen("original")["model"] == "fremd"
    assert "ohne-karte: keine Karten-Freigabe pruefung" in capsys.readouterr().out
    auswahl[("opencode", "fremd")] = {"freigabe": []}
    with pytest.raises(ValueError, match="kein opencode-Nachpruefer"):
        gn.modell_waehlen("original")


@pytest.mark.parametrize("urteil", ["stimmte", "uebersehen", "unentscheidbar"])
def test_gueltige_schlusszeile_genau_ein_vermerk(fall, lauf, monkeypatch, urteil):
    ordner, aufrufe, werte = lauf
    adapter = gn.gc.run_adapter

    def lauf_mit_urteil(*a, **kw):
        adapter(*a, **kw)
        return sauber(urteil)

    monkeypatch.setattr(gn.gc, "run_adapter", lauf_mit_urteil)
    assert gn.nachpruefen([fall]) == 0
    assert len(aufrufe) == len(werte) == 1
    args, kw = werte[0]
    assert args[:3] == ("original-id", 1, urteil)
    # #3028 Runde 2: `pool` ist der traeger Einmal-Halter (aufrufbar); der
    # gestubbte Vermerk liest ihn nie — die Datensaetze bleiben unberuehrt.
    assert set(kw) == {"versuch", "pool"} and kw["versuch"] == 2 and callable(kw["pool"])
    assert "Nachpruefer=opencode/fremd" in args[3]
    assert "BELEG: scripts/a.py:3" in args[3]
    prompt = aufrufe[0][2]
    assert "Stimmt dieses GO?" in prompt
    assert "suche aktiv nach einem Fehler" not in prompt
    material = json.loads(prompt.split("MATERIAL (JSON, ungekuerzt):\n")[1].split("\nENDE MATERIAL")[0])
    assert material == {"Original-Prompt": fall["input"]["prompt"],
                        "Papier-Text": fall["input"]["papier"],
                        "Original-Antwort": fall["expected"]["begruendung"]}
    assert all(not p.exists() for p in ordner)


def test_fehlende_schlusszeile_wiederholung_dann_ohne_wert(fall, lauf, monkeypatch, capsys):
    ordner, aufrufe, werte = lauf
    adapter = gn.gc.run_adapter

    def ohne_schluss(*a, **kw):
        res = adapter(*a, **kw)
        res["raw_output"] = "BELEG: a.py:1 kein Schluss"
        return res

    monkeypatch.setattr(gn.gc, "run_adapter", ohne_schluss)
    assert gn.nachpruefen([fall]) == 1
    assert len(aufrufe) == 2
    assert not werte
    text = capsys.readouterr().out
    assert "fehlende oder ungueltige Schlusszeile" in text
    assert "einmalige Wiederholung" in text and "ohne Wert" in text
    assert all(not p.exists() for p in ordner)


def test_zweiter_versuch_erfolgreich(fall, lauf, monkeypatch):
    _, aufrufe, werte = lauf
    adapter = gn.gc.run_adapter

    def zweiter(*a, **kw):
        res = adapter(*a, **kw)
        if len(aufrufe) == 1:
            res["raw_output"] = ""
        return res

    monkeypatch.setattr(gn.gc, "run_adapter", zweiter)
    assert gn.nachpruefen([fall]) == 0
    assert len(aufrufe) == 2 and len(werte) == 1


# --- SYS-WORKER-01 P-DAEMON (#1846): Modellwechsel im zweiten Versuch ---
# Eigene Welt statt der `lauf`-Fixture: deren Fake-Adapter nagelt `model == "fremd"`
# fest und wuerde den Wechsel selbst verhindern.

def _auswahl_setzen(monkeypatch, familien, modelle, ohne_freigabe=()):
    """Familien, Registry und Karten sind Grenzen; die 6a-Ordnung bleibt echt."""
    import pruefer_rotation
    monkeypatch.setattr(gn.gc, "familie", familien.get)
    monkeypatch.setattr(gn.gc, "konto", lambda *a, **kw: "fake-konto")
    monkeypatch.setattr(gn.eskalation, "_rufbare_modelle", lambda *a: modelle)
    monkeypatch.setattr(pruefer_rotation, "lies_sperren", lambda *a: {})
    # 6a hat keine spaetere Nachsortierung: der echte Sortierer muss Sperren
    # und gemiedenes Programm pruefen; Hand-Raenge fixieren nur die Testdaten.
    karte = {paar: {"freigabe": ["pruefung"], "rang": len(modelle) - i}
             for i, paar in enumerate(modelle)}
    for paar in ohne_freigabe:
        karte[paar] = {"freigabe": ["bau"]}
    import modellkarte
    monkeypatch.setattr(modellkarte, "kategorie_quelle", lambda: karte)
    monkeypatch.setattr(gn.gc, "_pruefkarte", lambda: karte)
    monkeypatch.setattr(gn.eskalation, "_bau_freigabe_quelle", lambda: {
        p: {"pruefung"} for p in modelle})


def _welt(monkeypatch, tmp_path):
    """Basis, Export und Adapter lokal; kein Modell-, Netz- oder Backend-Kontakt."""
    ordner, aufrufe, werte = [], [], []

    def basis(_id):
        p = tmp_path / str(len(ordner))
        p.mkdir()
        ordner.append(p)
        return p

    def export(commit, p):
        assert commit == "commit-stand"
        stand = p / "stand"
        stand.mkdir()
        return stand

    def adapter(cli, model, prompt, timeout, **kw):
        aufrufe.append((cli, model, Path(prompt).read_text(encoding="utf-8"), timeout, kw))
        assert cli == "opencode"
        assert timeout is None
        assert kw["pruef_art"] == "go_nachpruefung"
        assert "blind_ordner" not in kw
        assert Path(kw["stand_ordner"]).parent == kw["papier_ordner"]
        assert kw["papier_datei"] == [str(Path(prompt).resolve())]
        assert (kw["stille_max"], kw["anlauf_stille_max"]) == (900, 1800)
        assert (kw["papier_ordner"] / "opencode.json").is_file()
        return sauber()

    monkeypatch.setattr(gn.gc, "_blind_basis_anlegen", basis)
    monkeypatch.setattr(gn.gc, "_stand_exportieren", export)
    monkeypatch.setattr(gn.gc, "_blind_plugin_eintrag", lambda: {})
    monkeypatch.setattr(gn.gc, "run_adapter", adapter)
    monkeypatch.setattr(gn.lb, "go_vermerk", lambda *a, **kw: werte.append((a, kw)) or "geschrieben")
    return ordner, aufrufe, werte


def _zwei_fremde(monkeypatch, ohne_zweiten=False):
    """Zwei fremde Kandidaten (fremd, fremd2) plus Familie-Gleicher, Karte-Loser und Fremd-CLI."""
    familien = {"original": "A", "gleich": "A", "ohne-karte": "B", "fremd": "B",
                "fremd2": "B", "andere-cli": "C"}
    modelle = [("opencode", "gleich"), ("claude", "andere-cli"),
               ("opencode", "ohne-karte"), ("opencode", "fremd")]
    if not ohne_zweiten:
        modelle.append(("opencode", "fremd2"))
    _auswahl_setzen(monkeypatch, familien, modelle,
                    ohne_freigabe=[("opencode", "ohne-karte")])


def test_zweiter_versuch_wechselt_modell(fall, monkeypatch, tmp_path, capsys):
    _zwei_fremde(monkeypatch)
    ordner, aufrufe, werte = _welt(monkeypatch, tmp_path)
    adapter = gn.gc.run_adapter

    def erster_ohne_wert(*a, **kw):
        res = adapter(*a, **kw)
        if len(aufrufe) == 1:
            res["raw_output"] = ""
        return res

    monkeypatch.setattr(gn.gc, "run_adapter", erster_ohne_wert)
    assert gn.nachpruefen([fall]) == 0
    assert [(cli, m) for cli, m, _, _, _ in aufrufe] == [("opencode", "fremd"),
                                                        ("opencode", "fremd2")]
    # Vermerk traegt das tatsaechlich verwendete Modell, nicht das des ersten Versuchs.
    assert len(werte) == 1 and "Nachpruefer=opencode/fremd2" in werte[0][0][3]
    text = capsys.readouterr().out
    assert "Modellwechsel Versuch 2: fremd -> fremd2" in text
    assert "ausgeschlossen opencode/fremd: im ersten Versuch schon verwendet" in text
    assert all(not p.exists() for p in ordner)


def test_zweiter_versuch_achtet_familie_karte_und_cli_erneut(fall, monkeypatch, tmp_path, capsys):
    _zwei_fremde(monkeypatch)
    _, aufrufe, _ = _welt(monkeypatch, tmp_path)
    adapter = gn.gc.run_adapter

    def erster_ohne_wert(*a, **kw):
        res = adapter(*a, **kw)
        if len(aufrufe) == 1:
            res["raw_output"] = ""
        return res

    monkeypatch.setattr(gn.gc, "run_adapter", erster_ohne_wert)
    assert gn.nachpruefen([fall]) == 0
    gewaehlt = [m for _, m, _, _, _ in aufrufe]
    # Reihenfolge der Kandidatenliste: gleich, andere-cli, ohne-karte, fremd, fremd2.
    # Der zweite Aufruf prueft Fremdheit, Karten-Freigabe und CLI erneut; `gleich`
    # (Familie des Autors), `andere-cli` (nicht gemessen) und `ohne-karte` (keine
    # Freigabe) bleiben aussen vor, `fremd` ist ausgeschlossen -> `fremd2`.
    assert gewaehlt == ["fremd", "fremd2"]
    text = capsys.readouterr().out
    assert "ausgeschlossen claude/andere-cli: nur opencode/pi gemessen" in text
    assert "ausgeschlossen opencode/ohne-karte: keine Karten-Freigabe pruefung" in text
    assert "ausgeschlossen opencode/fremd: im ersten Versuch schon verwendet" in text
    # Auch mit defekter Kandidatenliste (Familie-Gleicher und Karte-Loser darin)
    # prueft der zweite Aufruf Fremdheit, CLI und Freigabe selbst nach.
    monkeypatch.setattr(gn.eskalation, "kandidaten", lambda *a, **kw: [
        dict(k, konto="fake-konto", rang_sperre=0) for k in [  # 6a-Kandidatenvertrag
        {"cli": "opencode", "model": "gleich", "familie": "B"},
        {"cli": "claude", "model": "andere-cli", "familie": "C"},
        {"cli": "opencode", "model": "ohne-karte", "familie": "B"},
        {"cli": "opencode", "model": "fremd", "familie": "B"},
        {"cli": "opencode", "model": "fremd2", "familie": "B"}]])
    capsys.readouterr()
    assert gn.modell_waehlen("original", ausgeschlossen=("fremd",))["model"] == "fremd2"
    zweiter_text = capsys.readouterr().out
    assert ("ausgeschlossen opencode/gleich: Hersteller-Familie unbekannt oder gleich A"
            in zweiter_text)
    assert "ausgeschlossen claude/andere-cli: nur opencode/pi gemessen" in zweiter_text
    assert "ausgeschlossen opencode/ohne-karte: keine Karten-Freigabe" in zweiter_text
    assert "ausgeschlossen opencode/fremd: im ersten Versuch schon verwendet" in zweiter_text


def test_kein_zweites_modell_wiederholt_mit_grund(fall, monkeypatch, tmp_path, capsys):
    _zwei_fremde(monkeypatch, ohne_zweiten=True)
    ordner, aufrufe, werte = _welt(monkeypatch, tmp_path)
    adapter = gn.gc.run_adapter

    # Beide Versuche fallen ohne Wert aus: nur `fremd` ist zulaessig.
    def ohne_schluss(*a, **kw):
        res = adapter(*a, **kw)
        res["raw_output"] = "BELEG: a.py:1 ohne Schluss"
        return res

    monkeypatch.setattr(gn.gc, "run_adapter", ohne_schluss)
    assert gn.nachpruefen([fall]) == 1
    assert [m for _, m, _, _, _ in aufrufe] == ["fremd", "fremd"]
    assert not werte
    text = capsys.readouterr().out
    assert "kein zweites zulaessiges Modell" in text and "Wiederholung mit fremd" in text
    assert "einmalige Wiederholung" in text and "ohne Wert" in text
    assert all(not p.exists() for p in ordner)


def test_erster_versuch_erfolgreich_kein_wechsel(fall, monkeypatch, tmp_path, capsys):
    _zwei_fremde(monkeypatch)
    _, aufrufe, werte = _welt(monkeypatch, tmp_path)
    gerufen = []
    echt = gn.modell_waehlen

    def zaehlend(*a, **kw):
        gerufen.append(a)
        return echt(*a, **kw)

    monkeypatch.setattr(gn, "modell_waehlen", zaehlend)
    assert gn.nachpruefen([fall]) == 0
    assert len(aufrufe) == 1 and len(werte) == 1
    assert len(gerufen) == 1  # Versuch 1 waehlt; ohne Ausfall kein zweiter Aufruf.
    assert "Modellwechsel" not in capsys.readouterr().out


def test_modell_waehlen_ohne_parameter_wie_bisher(auswahl):
    # Standardwert `()` = Verhalten byte-gleich; go_sichtung und Alt-Tests rufen so.
    assert gn.modell_waehlen("original")["model"] == "fremd"


@pytest.mark.parametrize("zustand,fremd", [("kein_nachweis", []), ("fremd_gelesen", ["fremd.py"])])
def test_unsauberer_lese_nachweis_nie_vermerkt(fall, lauf, monkeypatch, capsys, zustand, fremd):
    _, aufrufe, werte = lauf
    adapter = gn.gc.run_adapter

    def unsauber(*a, **kw):
        res = adapter(*a, **kw)
        res["lese_nachweis"].update(zustand=zustand, fremd_gelesen=fremd)
        return res

    monkeypatch.setattr(gn.gc, "run_adapter", unsauber)
    assert gn.nachpruefen([fall]) == 1
    assert len(aufrufe) == 2 and not werte
    assert zustand in capsys.readouterr().out


def test_abgelehnter_fremdzugriff_nur_vermerken(fall, lauf, monkeypatch, capsys):
    adapter = gn.gc.run_adapter

    def abgelehnt(*a, **kw):
        res = adapter(*a, **kw)
        res["lese_nachweis"]["fremd_versucht"] = ["fremder-ordner"]
        return res

    monkeypatch.setattr(gn.gc, "run_adapter", abgelehnt)
    assert gn.nachpruefen([fall]) == 0
    assert len(lauf[2]) == 1
    assert 'fremd_versucht=["fremder-ordner"]' in capsys.readouterr().out


@pytest.mark.parametrize("feld,wert", [("adapter_exit", 1), ("returncode", 1), ("run_status", "abbruch")])
def test_lauf_fehler_trotz_schlusszeile_keine_wertung(fall, lauf, monkeypatch, feld, wert):
    adapter = gn.gc.run_adapter

    def kaputt(*a, **kw):
        res = adapter(*a, **kw)
        res[feld] = wert
        return res

    monkeypatch.setattr(gn.gc, "run_adapter", kaputt)
    assert gn.nachpruefen([fall]) == 1
    assert len(lauf[1]) == 2 and not lauf[2]


def test_backend_fehler_keine_modell_wiederholung(fall, lauf, monkeypatch, capsys):
    def fehler(*a, **kw):
        raise gn.lb.spuren_backend.SpurenBackendFehler("Backend kaputt")

    monkeypatch.setattr(gn.lb, "go_vermerk", fehler)
    assert gn.nachpruefen([fall]) == 1
    assert len(lauf[1]) == 1
    assert "Backend kaputt" in capsys.readouterr().out


def test_gekuerzte_originalantwort_laut_kein_modell(fall, lauf, capsys):
    fall["expected"]["begruendung_gekuerzt"] = True
    assert gn.nachpruefen([fall]) == 1
    assert not lauf[1] and not lauf[2]
    assert "Original-Antwort gekuerzt" in capsys.readouterr().out


def test_parallelitaet_hoechstens_sechs(fall, lauf, monkeypatch):
    # Ereignis/Barrier statt Schlafen: die erste Welle belegt alle sechs Slots.
    barrier = threading.Barrier(6)
    lock = threading.Lock()
    aktiv = maximum = gestartet = 0

    def adapter(*a, **kw):
        nonlocal aktiv, maximum, gestartet
        with lock:
            aktiv += 1
            gestartet += 1
            nr = gestartet
            maximum = max(maximum, aktiv)
        try:
            if nr <= 6:
                # 30 s: Test-Synchronisation, grosszuegig; kein Produktions-Limit.
                barrier.wait(timeout=30)
            return sauber()
        finally:
            with lock:
                aktiv -= 1

    # Parallelitaet wird am echten Adapter-Dispatch gezaehlt; Export/Jobaufbau sind Fake.
    # Fixture-Basis nutzt len()+mkdir(); in Paralleltests diese Dateigrenze sperren.
    basis = gn.gc._blind_basis_anlegen
    basis_lock = threading.Lock()

    def sichere_basis(pid):
        with basis_lock:
            return basis(pid)

    monkeypatch.setattr(gn.gc, "_blind_basis_anlegen", sichere_basis)
    monkeypatch.setattr(gn.gc, "run_adapter", adapter)
    faelle = [copy.deepcopy(fall) for _ in range(18)]
    for i, f in enumerate(faelle):
        f["metadata"]["pruefung_id"] = "fall-%d" % i
    assert gn.nachpruefen(faelle) == 0
    assert maximum == 6
    assert gestartet == len(lauf[2]) == 18


def test_cli_liste_und_dubletten(tmp_path, fall, lauf, capsys):
    datei = tmp_path / "ziehung.json"
    datei.write_text(json.dumps([fall]), encoding="utf-8")
    assert gn.main(["--datei", str(datei)]) == 0
    datei.write_text(json.dumps([fall, fall]), encoding="utf-8")
    assert gn.main(["--datei", str(datei)]) == 1
    assert "doppelte Faelle" in capsys.readouterr().out
    assert len(lauf[2]) == 1


@pytest.mark.parametrize("text", ["", "NACHPRUEFUNG: GO", "NACHPRUEFUNG: stimmte\nNoch etwas"])
def test_parser_nur_gueltige_letzte_zeile(text):
    with pytest.raises(ValueError, match="Schlusszeile"):
        gn.schlusszeile(text)


@pytest.fixture
def sichtung(monkeypatch, tmp_path, fall):
    import go_sichtung_lauf as gs
    import experiment_backend
    import pruefer_rotation
    familien = {"nach-A": "A", "nach-B": "B", "sichter-A": "A", "sichter-C": "C"}
    monkeypatch.setattr(gs.gc, "familie", familien.get)
    modelle = [("opencode", "sichter-A"), ("opencode", "sichter-C")]
    monkeypatch.setattr(gs.gn.eskalation, "_rufbare_modelle", lambda *a: modelle)
    monkeypatch.setattr(gs.gc, "konto", lambda *a, **kw: "fake-konto")
    monkeypatch.setattr(pruefer_rotation, "lies_sperren", lambda *a: {})
    monkeypatch.setattr(pruefer_rotation, "sortiere", lambda roh, **kw: roh)
    monkeypatch.setattr(gs.gc, "_pruefkarte", lambda: {p: {"freigabe": ["pruefung"]} for p in modelle})
    import modellkarte
    monkeypatch.setattr(modellkarte, "kategorie_quelle", lambda: gs.gc._pruefkarte())
    monkeypatch.setattr(gs.gn.eskalation, "_bau_freigabe_quelle", lambda: {
        p: {"pruefung"} for p in modelle})
    hinweise = [("fall%d" % i, 1, "BELEG: Nachpruefer=opencode/nach-%s; pruefung_id=n%d\n"
                 "BELEG: a.py:1\nEINWAND: Fehler" % ("A" if i % 2 == 0 else "B", i), False)
                for i in range(7)]
    faelle = []
    for pid, _, _, _ in hinweise:
        f = copy.deepcopy(fall)
        f["metadata"]["pruefung_id"] = pid
        faelle.append(f)
    werte, aufrufe, ordner, akte, datensaetze = [], [], [], [], []
    monkeypatch.setattr(gs.lb, "go_sichtung_liste", lambda: list(hinweise))

    def lesen(name):
        datensaetze.append(name)
        return faelle if name.endswith("audit") else []

    monkeypatch.setattr(experiment_backend, "beispiele_lesen", lesen)
    monkeypatch.setattr(gs.lb.spuren_backend, "huellen_zu_pruefung", lambda *a, **kw: ["Huelle"])
    monkeypatch.setattr(gs.lb, "_go_zielhuelle", lambda *a: {"extra": {"metadata": {"pruef_versuch": "2"}}})

    def basis(_id):
        p = tmp_path / str(len(ordner))
        p.mkdir()
        ordner.append(p)
        return p

    def export(commit, p):
        assert commit == "commit-stand"
        stand = p / "stand"
        stand.mkdir()
        return stand

    def adapter(cli, model, prompt, timeout, **kw):
        material = json.loads(Path(prompt).read_text(encoding="utf-8").split(
            "MATERIAL (JSON, ungekuerzt):\n")[1].split("\nENDE MATERIAL")[0])
        aufrufe.append((model, material, kw))
        assert timeout is None and cli == "opencode"
        assert kw["pruef_art"] == "go_sichtung"
        assert kw["effort"] == gn.eskalation.regel_denkstufe(cli, model)
        assert kw["wahl_grund"].startswith("Wahl go_sichtung: " + cli + "/" + model)
        assert len(kw["stand_ordner"]) == len(material)
        assert all(p.parent.parent.name == "faelle" for p in kw["stand_ordner"])
        assert all(m["Original-Prompt"] == fall["input"]["prompt"] for m in material)
        assert all("EINWAND: Fehler" in m["Nachpruefer-Hinweis"] for m in material)
        r = sauber()
        r["raw_output"] = "\n".join("SICHTUNG %s: trifft\nBELEG: a.py:1 trifft zu" % m["Hinweis"]
                                    for m in material)
        return r

    monkeypatch.setattr(gs.gc, "_blind_basis_anlegen", basis)
    monkeypatch.setattr(gs.gc, "_stand_exportieren", export)
    monkeypatch.setattr(gs.gc, "_blind_plugin_eintrag", lambda: {})
    monkeypatch.setattr(gs.gc, "run_adapter", adapter)
    monkeypatch.setattr(gs.lb, "go_vermerk", lambda *a, **kw: werte.append((a, kw)) or "geschrieben")
    monkeypatch.setattr(gs, "ausfall_ablegen", lambda *a: akte.append(a))
    return gs, hinweise, faelle, werte, aufrufe, ordner, akte, datensaetze


def test_sichtung_auftrag_echte_kennungen_ohne_lauf_metadaten(fall, tmp_path):
    import go_sichtung_lauf as gs
    kommentar = ("BELEG: scripts/a.py:12 Fehler\nEINWAND: bleibt erhalten\n"
                 "BELEG: Lauf-Metadaten Dauer=1; Nachpruefer=opencode/nach-A; pruefung_id=nX; Versuch=0")
    staende = [tmp_path / "eins" / "stand", tmp_path / "zwei" / "stand"]
    auftrag = gs.auftrag_bauen([("349c969f9c59", 1, kommentar, fall),
                               ("zweiter", 2, kommentar, fall)], staende)
    assert "SICHTUNG 349c969f9c59-1: trifft | trifft nicht | unentscheidbar" in auftrag
    assert "SICHTUNG zweiter-2: trifft | trifft nicht | unentscheidbar" in auftrag
    assert "pruefung_id=nX" not in auftrag
    assert "Lauf-Metadaten" not in auftrag
    material = json.loads(auftrag.split("MATERIAL (JSON, ungekuerzt):\n")[1].split("\nENDE MATERIAL")[0])
    assert all(m["Nachpruefer-Hinweis"] == "BELEG: scripts/a.py:12 Fehler\nEINWAND: bleibt erhalten"
               for m in material)
    assert "Stand-Dateien einzeln mit absolutem Pfad oeffnen" in auftrag
    assert "nicht den Ordner" in auftrag
    for m, stand in zip(material, staende):
        assert m["Stand-Datei-Beispiel"] == str(stand / "scripts" / "a.py")
        assert Path(m["Stand-Datei-Beispiel"]).is_absolute()


@pytest.mark.parametrize("kennung", ["nX-1", "fall0-1"])
def test_sichtung_fremde_kennung_ausfall_richtige_wert(sichtung, monkeypatch, kennung):
    gs, hinweise, _, werte, aufrufe, _, akte, _ = sichtung
    hinweise[:] = hinweise[:1]
    adapter = gs.gc.run_adapter

    def antwort(*a, **kw):
        res = adapter(*a, **kw)
        res["raw_output"] = "SICHTUNG %s: trifft\nBELEG: a.py:1 Fehler" % kennung
        return res

    monkeypatch.setattr(gs.gc, "run_adapter", antwort)
    gs.sichten("1510")
    if kennung == "nX-1":
        assert len(aufrufe) == 2 and not werte and len(akte) == 2
    else:
        assert len(aufrufe) == 1 and len(werte) == 1 and not akte


def test_sichtung_familiengruppen_fuenf_limit_und_drei_datensaetze(sichtung, monkeypatch, capsys):
    gs, _, _, werte, aufrufe, ordner, akte, datensaetze = sichtung
    kandidaten = gs.gn.eskalation.kandidaten
    ausschluesse = []

    def erfasst(rolle, ausschluss_familien=(), **kw):
        ausschluesse.append(ausschluss_familien)
        return kandidaten(rolle, ausschluss_familien=ausschluss_familien, **kw)

    monkeypatch.setattr(gs.gn.eskalation, "kandidaten", erfasst)
    gs.sichten("1510")
    assert ausschluesse == [("A",), ("B",)]
    assert len(aufrufe) == 2
    assert [len(a[1]) for a in aufrufe] == [3, 2]
    assert [a[0] for a in aufrufe] == ["sichter-C", "sichter-A"]
    assert {w[0][0] for w in werte} == {"fall%d" % i for i in range(5)}
    assert all(w[1] == {"sichtung": True, "versuch": 2} for w in werte)
    assert all(not p.exists() for p in ordner)
    assert not akte
    assert datensaetze == ["ks-pruefurteil-" + a for a in ("audit", "plan", "kontra")]
    text = capsys.readouterr().out
    assert "5 gesichtet (5 bestaetigt, 0 verworfen)" in text
    assert "2 offen gesamt" in text


def test_sichtung_kein_sichter_bleibt_offen_laut(sichtung, monkeypatch, capsys):
    gs, hinweise, _, werte, aufrufe, _, akte, _ = sichtung
    hinweise[:] = hinweise[:1]
    monkeypatch.setattr(gs.gn.eskalation, "_rufbare_modelle", lambda *a: [("opencode", "sichter-A")])
    gs.sichten("1510")
    assert not werte and not aufrufe and akte
    assert "Gruppe bleibt offen" in capsys.readouterr().out


@pytest.mark.parametrize("urteil,wert", [("trifft", "bestaetigt"), ("trifft nicht", "verworfen"),
                                        ("unentscheidbar", "unentscheidbar")])
def test_sichtung_urteil_zu_wert(sichtung, monkeypatch, urteil, wert):
    gs, hinweise, _, werte, _, _, _, _ = sichtung
    hinweise[:] = hinweise[:1]
    adapter = gs.gc.run_adapter

    def urteilen(*a, **kw):
        res = adapter(*a, **kw)
        res["raw_output"] = "SICHTUNG fall0-1: %s\nBELEG: a.py:1 Grund" % urteil
        return res

    monkeypatch.setattr(gs.gc, "run_adapter", urteilen)
    gs.sichten("1510")
    assert len(werte) == 1 and werte[0][0][:3] == ("fall0", 1, wert)
    assert "Sichter=opencode/sichter-C; pruefung_id=" in werte[0][0][3]


@pytest.mark.parametrize("fehler", ["schluss", "beleg", "lesen", "lauf"])
def test_sichtung_ausfall_wiederholt_ohne_wert(sichtung, monkeypatch, fehler, capsys):
    gs, hinweise, _, werte, aufrufe, _, akte, _ = sichtung
    hinweise[:] = hinweise[:1]
    adapter = gs.gc.run_adapter

    def ausfall(*a, **kw):
        res = adapter(*a, **kw)
        if fehler == "schluss":
            res["raw_output"] = "BELEG: a.py:1 ohne Schluss"
        elif fehler == "beleg":
            res["raw_output"] = "SICHTUNG fall0-1: trifft"
        elif fehler == "lesen":
            res["lese_nachweis"]["zustand"] = "kein_nachweis"
        else:
            res["returncode"] = 1
        return res

    monkeypatch.setattr(gs.gc, "run_adapter", ausfall)
    gs.sichten("1510")
    assert len(aufrufe) == 2 and not werte and akte
    assert "bleibt offen" in capsys.readouterr().out


def test_sichtung_teilantwort_wiederholt_nur_fehlenden_fall(sichtung, monkeypatch):
    gs, hinweise, _, werte, aufrufe, _, _, _ = sichtung
    hinweise[:] = [hinweise[0], hinweise[2]]
    adapter = gs.gc.run_adapter

    def teilantwort(*a, **kw):
        res = adapter(*a, **kw)
        if len(aufrufe) == 1:
            res["raw_output"] = "SICHTUNG fall0-1: trifft\nBELEG: a.py:1 Grund"
        return res

    monkeypatch.setattr(gs.gc, "run_adapter", teilantwort)
    gs.sichten("1510")
    assert [len(a[1]) for a in aufrufe] == [2, 1]
    assert [w[0][0] for w in werte] == ["fall0", "fall2"]


@pytest.mark.parametrize("fehler", ["fehlt", "doppelt", "nachpruefer", "uebersprungen"])
def test_sichtung_ungeeigneter_hinweis_kein_lauf(sichtung, fehler, capsys):
    gs, hinweise, faelle, werte, aufrufe, _, _, _ = sichtung
    hinweise[:] = hinweise[:1]
    if fehler == "fehlt":
        faelle.clear()
    elif fehler == "doppelt":
        faelle.append(copy.deepcopy(faelle[0]))
    elif fehler == "nachpruefer":
        hinweise[0] = ("fall0", 1, "BELEG: ohne Modell", False)
    else:
        hinweise[0] = (*hinweise[0][:3], True)
    gs.sichten("1510")
    assert not aufrufe and not werte
    if fehler != "uebersprungen":
        assert "bleibt offen" in capsys.readouterr().out


def test_pool_einmal_laedt_traege_und_genau_einmal(monkeypatch):
    """#3028 Runde 2: der Einmal-Halter liest die Datensaetze erst beim ersten
    Bedarf und genau einmal — auch bei mehreren Faellen."""
    pool_aufrufe, lese_aufrufe = [], []
    monkeypatch.setattr(gn.lb, "stichprobe_pool",
                        lambda eintraege, **kw: pool_aufrufe.append(len(eintraege)) or ([], 0, 0))
    monkeypatch.setattr(gn.lb, "_go_eintraege_lesen", lambda: lese_aufrufe.append(1) or [1])
    halter = gn._PoolEinmal()
    assert halter() == [] and halter() == []
    assert pool_aufrufe == [1] and lese_aufrufe == [1]


def test_nachpruefen_ein_halter_fuer_alle_faelle(fall, lauf, monkeypatch):
    _, _, werte = lauf
    # Basis-Anlage unter Sperre (wie test_parallelitaet_hoechstens_sechs):
    # bis zu drei Faelle laufen parallel und lesen denselben Zaehler.
    basis = gn.gc._blind_basis_anlegen
    basis_lock = threading.Lock()

    def sichere_basis(pid):
        with basis_lock:
            return basis(pid)

    monkeypatch.setattr(gn.gc, "_blind_basis_anlegen", sichere_basis)
    faelle = [copy.deepcopy(fall) for _ in range(3)]
    for i, f in enumerate(faelle):
        f["metadata"]["pruefung_id"] = "fall-%d" % i
    assert gn.nachpruefen(faelle) == 0
    halter = {w[1]["pool"] for w in werte}
    assert len(halter) == 1 and callable(next(iter(halter)))


# --- SYS-WORKER-01 P-DAEMON (#1846): Stand-Passung vor dem Modell-Lauf ---
# Ein Fall, dessen Commit-Stand offensichtlich zu einem Fremd-Repo gehoert, wird
# ohne Modell-Lauf `unentscheidbar` vermerkt (der Vermerk nimmt ihn aus der Ziehung).
# Eigene Fake-Welt: die `lauf`-/`_welt`-Exporte legen einen leeren `stand` an.

_SECHS_PFADE = ("scripts/a.py", "scripts/b.py", "tests/c.py", "docs/d.md",
                "regeln/e.py", "tools/f.py")


def _papier_mit_pfaden(pfade):
    return [{"name": "plan.md", "sha256": "hash",
             "text": "PAPIER-VOLLTEXT\n" + "\n".join("geprueft: `%s`" % p for p in pfade)}]


def _stand_welt(monkeypatch, tmp_path, dateien=()):
    """Basis, Export und Adapter lokal; der Export legt genau `dateien` in `stand` an."""
    ordner, aufrufe, werte = [], [], []

    def basis(_id):
        p = tmp_path / ("s%d" % len(ordner))
        p.mkdir()
        ordner.append(p)
        return p

    def export(commit, p):
        assert commit == "commit-stand"
        stand = p / "stand"
        stand.mkdir()
        for rel in dateien:
            ziel = stand / rel
            ziel.parent.mkdir(parents=True, exist_ok=True)
            ziel.write_text("stand", encoding="utf-8")
        return stand

    def adapter(cli, model, prompt, timeout, **kw):
        aufrufe.append((cli, model, Path(prompt).read_text(encoding="utf-8"), timeout, kw))
        return sauber()

    monkeypatch.setattr(gn.gc, "_blind_basis_anlegen", basis)
    monkeypatch.setattr(gn.gc, "_stand_exportieren", export)
    monkeypatch.setattr(gn.gc, "_blind_plugin_eintrag", lambda: {})
    monkeypatch.setattr(gn.gc, "run_adapter", adapter)
    monkeypatch.setattr(gn.lb, "go_vermerk", lambda *a, **kw: werte.append((a, kw)) or "geschrieben")
    return ordner, aufrufe, werte


def test_stand_ohne_genannte_pfade_nicht_pruefbar(fall, monkeypatch, tmp_path, capsys):
    # Kein Pfad des Papiers existiert im Stand: Fremd-Repo, kein Modell-Lauf.
    _zwei_fremde(monkeypatch)
    ordner, aufrufe, werte = _stand_welt(monkeypatch, tmp_path)
    fall["input"]["papier"] = _papier_mit_pfaden(_SECHS_PFADE)
    assert gn.nachpruefen([fall]) == 0
    assert not aufrufe
    assert len(werte) == 1
    args, kw = werte[0]
    assert args[:3] == ("original-id", 1, "unentscheidbar")
    # Versuch und Pool wie im Normalweg (Metadata der Ziehung, Einmal-Halter).
    assert set(kw) == {"versuch", "pool"} and kw["versuch"] == 2 and callable(kw["pool"])
    assert args[3].startswith("BELEG:")
    assert "NICHT PRUEFBAR" in args[3]
    assert "0 von 6" in args[3]
    assert "commit-stand" in args[3]
    text = capsys.readouterr().out
    assert "NICHT PRUEFBAR original-id/1: Stand gehoert nicht zum Fall" in text
    assert "Papier nennt 6 Pfade, 0 im Commit-Stand commit-stand" in text
    assert "kein Modell-Lauf" in text
    assert all(not p.exists() for p in ordner)


def test_stand_passt_laeuft_wie_bisher(fall, monkeypatch, tmp_path, capsys):
    # Drei der sechs genannten Pfade liegen im Stand: normaler Nachpruef-Lauf.
    _zwei_fremde(monkeypatch)
    ordner, aufrufe, werte = _stand_welt(monkeypatch, tmp_path,
                                         dateien=_SECHS_PFADE[:3])
    fall["input"]["papier"] = _papier_mit_pfaden(_SECHS_PFADE)
    assert gn.nachpruefen([fall]) == 0
    assert len(aufrufe) == 1
    assert len(werte) == 1 and werte[0][0][:3] == ("original-id", 1, "stimmte")
    assert "NICHT PRUEFBAR" not in capsys.readouterr().out
    assert all(not p.exists() for p in ordner)


def test_wenige_pfade_unter_schwelle_laeuft(fall, monkeypatch, tmp_path, capsys):
    # Vier genannte Pfade, keiner im Stand: unter der Schwelle, also wie bisher.
    _zwei_fremde(monkeypatch)
    _, aufrufe, werte = _stand_welt(monkeypatch, tmp_path)
    fall["input"]["papier"] = _papier_mit_pfaden(_SECHS_PFADE[:4])
    assert gn.nachpruefen([fall]) == 0
    assert len(aufrufe) == 1
    assert len(werte) == 1 and werte[0][0][2] == "stimmte"
    assert "NICHT PRUEFBAR" not in capsys.readouterr().out


def test_genau_schwelle_pfade_nicht_pruefbar(fall, monkeypatch, tmp_path, capsys):
    # Kante der Schwelle: genau STAND_PFADE_MIN genannte Pfade und keiner im Stand
    # sind schon nicht pruefbar (Vergleich >=, nicht >).
    _zwei_fremde(monkeypatch)
    ordner, aufrufe, werte = _stand_welt(monkeypatch, tmp_path)
    pfade = _SECHS_PFADE[:gn.STAND_PFADE_MIN]
    assert len(pfade) == gn.STAND_PFADE_MIN == 5
    fall["input"]["papier"] = _papier_mit_pfaden(pfade)
    assert gn.nachpruefen([fall]) == 0
    assert not aufrufe
    assert len(werte) == 1
    args, kw = werte[0]
    assert args[:3] == ("original-id", 1, "unentscheidbar")
    assert set(kw) == {"versuch", "pool"} and kw["versuch"] == 2 and callable(kw["pool"])
    assert args[3].startswith("BELEG:")
    assert "0 von 5" in args[3]
    text = capsys.readouterr().out
    assert "NICHT PRUEFBAR original-id/1: Stand gehoert nicht zum Fall" in text
    assert "Papier nennt 5 Pfade, 0 im Commit-Stand commit-stand" in text
    assert all(not p.exists() for p in ordner)


def test_pfad_normalisierung_und_ausschluss(fall, tmp_path):
    # Backslash-Pfad und Zeilenbereich zaehlen; Doppelnennung zaehlt einmal;
    # `..`-Ausbruch und Laufwerks-Pfad zaehlen nicht.
    stand = tmp_path / "stand"
    for rel in ("scripts/echt.py", "tests/mit.py"):
        ziel = stand / rel
        ziel.parent.mkdir(parents=True, exist_ok=True)
        ziel.write_text("stand", encoding="utf-8")
    fall["input"]["papier"] = _papier_mit_pfaden((
        r"scripts\echt.py", "scripts/echt.py:12" + chr(0x2013) + "20", "tests/mit.py:7",
        "../raus.py", r"C:\proj\absolut.py", "scripts/echt.py"))
    assert gn.stand_passung(fall, stand) == (2, 2)


def test_nicht_pruefbar_vermerk_schreibfehler_ist_laut(fall, monkeypatch, tmp_path, capsys):
    # Ein Backend-Fehler beim Vermerk ist kein erledigter Fall: laut, Exit 1.
    _zwei_fremde(monkeypatch)
    ordner, aufrufe, _ = _stand_welt(monkeypatch, tmp_path)

    def fehler(*a, **kw):
        raise gn.lb.spuren_backend.SpurenBackendFehler("Backend kaputt")

    monkeypatch.setattr(gn.lb, "go_vermerk", fehler)
    fall["input"]["papier"] = _papier_mit_pfaden(_SECHS_PFADE)
    assert gn.nachpruefen([fall]) == 1
    assert not aufrufe
    assert "Backend kaputt" in capsys.readouterr().out
    assert all(not p.exists() for p in ordner)


def test_nicht_pruefbar_kein_zweiter_versuch_kein_modellwechsel(fall, monkeypatch, tmp_path, capsys):
    # Ein zweites fremdes Modell waere zulaessig; der nicht pruefbare Fall waehlt
    # trotzdem nur einmal und startet keinen Lauf.
    _zwei_fremde(monkeypatch)
    _, aufrufe, werte = _stand_welt(monkeypatch, tmp_path)
    gerufen = []
    echt = gn.modell_waehlen

    def zaehlend(*a, **kw):
        gerufen.append(a)
        return echt(*a, **kw)

    monkeypatch.setattr(gn, "modell_waehlen", zaehlend)
    fall["input"]["papier"] = _papier_mit_pfaden(_SECHS_PFADE)
    assert gn.nachpruefen([fall]) == 0
    assert len(gerufen) == 1
    assert not aufrufe
    assert len(werte) == 1 and werte[0][0][2] == "unentscheidbar"
    assert "Modellwechsel" not in capsys.readouterr().out


# --- SYS-WORKER-01 Nachpruefung-Ersatz (#4497) ---
# Gefangener Fehler: provider-Ausfall wiederholt Konto/CLI; ohne Wert fehlen
# beide vollstaendigen Gruende. Naechste Alt-Tests pruefen nur Kontingent oder Exit.


def _ersatz_welt(monkeypatch, tmp_path, modelle, fehler):
    _konten_welt(monkeypatch, modelle)
    monkeypatch.setattr(gn.gc, "treue_faehig", lambda *a: (True, "Test-Profil"))
    ordner, aufrufe, werte = _welt(monkeypatch, tmp_path)
    # Rollen-Dateien sind eine Dateigrenze; kein echtes CLI-Profil erforderlich.
    monkeypatch.setattr(gn.gc, "_papier_rolle_anlegen", lambda *a, **kw: None)
    sperren = _sperren_fake(monkeypatch)
    merker = gn.KontoMerker()
    monkeypatch.setattr(gn, "KontoMerker", lambda: merker)

    def adapter(cli, model, prompt, timeout, **kw):
        aufrufe.append((cli, model))
        assert timeout is None
        assert kw["pruef_art"] == "go_nachpruefung"
        assert (kw["stille_max"], kw["anlauf_stille_max"]) == (900, 1800)
        res = sauber()
        if len(aufrufe) <= len(fehler):
            res = _ausfall_wert(model, "sonstiges")
            res["strukturierter_fehler_text"] = fehler[len(aufrufe) - 1]
        res.update(cli=cli, model=model)
        return res

    monkeypatch.setattr(gn.gc, "run_adapter", adapter)
    return ordner, aufrufe, werte, sperren, merker


def test_verbindungsfehler_zweiter_versuch_andere_cli_anderes_konto(
        fall, monkeypatch, tmp_path, capsys):
    modelle = [("pi", "kontoa/m1"), ("opencode", "kontoa/m2"),
               ("pi", "kontob/m3"), ("opencode", "kontob/m3")]
    ordner, aufrufe, werte, sperren, merker = _ersatz_welt(
        monkeypatch, tmp_path, modelle, ["Connection error."])
    assert gn.nachpruefen([fall]) == 0
    assert aufrufe == [("pi", "kontoa/m1"), ("opencode", "kontob/m3")]
    assert len(werte) == 1 and "Nachpruefer=opencode/kontob/m3" in werte[0][0][3]
    # #6084 W-MW-12c: Erfolg wird gemeldet, Verbindungsfehler setzt keinen Merker.
    assert _nur_erfolg(sperren) and not merker.konten()
    assert "OHNE WERT Fall" not in capsys.readouterr().out
    assert all(not p.exists() for p in ordner)


def test_verbindungsfehler_keine_andere_cli_dann_anderes_konto_gleiche_cli(
        fall, monkeypatch, tmp_path):
    modelle = [("pi", "kontoa/m1"), ("pi", "kontoa/m2"), ("pi", "kontob/m3")]
    _, aufrufe, werte, sperren, merker = _ersatz_welt(
        monkeypatch, tmp_path, modelle, ["Connection error."])
    assert gn.nachpruefen([fall]) == 0
    assert aufrufe == [("pi", "kontoa/m1"), ("pi", "kontob/m3")]
    # #6084 W-MW-12c: gemeinsamer Erfolgsweg statt fehlendem Schreibaufruf.
    assert len(werte) == 1 and _nur_erfolg(sperren) and not merker.konten()


@pytest.mark.parametrize("nur_ein_modell", [False, True])
def test_verbindungsfehler_nur_gleiches_konto_wie_heute(
        fall, monkeypatch, tmp_path, capsys, nur_ein_modell):
    modelle = [("pi", "kontoa/m1")]
    if not nur_ein_modell:
        modelle.append(("pi", "kontoa/m2"))
    _, aufrufe, werte, sperren, merker = _ersatz_welt(
        monkeypatch, tmp_path, modelle, ["Connection error."])
    assert gn.nachpruefen([fall]) == 0
    assert aufrufe == [modelle[0], modelle[-1]]
    assert "kein Pruefer auf anderem Konto; Wiederholung wie bisher" in capsys.readouterr().out
    # #6084 W-MW-12c: Erfolg wird auch auf demselben Konto gemeldet.
    assert len(werte) == 1 and _nur_erfolg(sperren) and not merker.konten()


@pytest.mark.parametrize("meldung", ["Anbieterfehler " + "vollstaendig " * 100,
                                    "Anbieterfehler\r\nzweite Zeile"])
def test_verbindungsfehler_beide_ausfall_ohne_wert_zeile(
        fall, monkeypatch, tmp_path, capsys, meldung):
    modelle = [("pi", "kontoa/m1"), ("opencode", "kontob/m3")]
    gruende = ["Connection error.", meldung]
    _, aufrufe, werte, sperren, merker = _ersatz_welt(monkeypatch, tmp_path, modelle, gruende)
    assert gn.nachpruefen([fall]) == 1
    assert aufrufe == modelle and not werte and not sperren and not merker.konten()
    text = capsys.readouterr().out
    zeilen = [z for z in text.splitlines() if z.startswith("OHNE WERT Fall")]
    assert zeilen == ["OHNE WERT Fall original-id: V1 cli=pi model=kontoa/m1 art=provider "
                      "meldung=" + gruende[0] + "; V2 cli=opencode model=kontob/m3 "
                      "art=provider meldung=" + meldung.replace("\r", r"\r").replace("\n", r"\n")]
    assert text.count("AUSFALL original-id/1 Versuch") == 2


def test_ausfall_grund_ohne_adapter_ergebnis(fall, monkeypatch, tmp_path, capsys):
    _, aufrufe, werte, _, _ = _ersatz_welt(
        monkeypatch, tmp_path, [("pi", "kontoa/m1"), ("opencode", "kontob/m3")], [])

    def export_fehler(*a):
        raise gn.gc.BlindFehler("Stand fehlt")

    monkeypatch.setattr(gn.gc, "_stand_exportieren", export_fehler)
    assert gn.nachpruefen([fall]) == 1
    assert not aufrufe and not werte
    zeilen = [z for z in capsys.readouterr().out.splitlines() if z.startswith("OHNE WERT Fall")]
    assert zeilen == [("OHNE WERT Fall original-id: V1 cli=pi model=kontoa/m1 "
                       "art=kein-adapter-ergebnis meldung=Stand fehlt; V2 cli=opencode "
                       "model=kontob/m3 art=kein-adapter-ergebnis meldung=Stand fehlt")]


def test_kontingent_fruehabbruch_hat_ohne_wert_zeile(fall, monkeypatch, tmp_path, capsys):
    _, aufrufe, werte, sperren, merker = _ersatz_welt(
        monkeypatch, tmp_path, [("pi", "kontoa/m1"), ("pi", "kontoa/m2")],
        ["insufficient credits insufficient_quota"])
    assert gn.fall_pruefen(fall, gn.gc._ProzessRegister(), konten=merker) is False
    assert aufrufe == [("pi", "kontoa/m1")] and not werte and len(sperren) == 1
    zeilen = [z for z in capsys.readouterr().out.splitlines() if z.startswith("OHNE WERT Fall")]
    assert zeilen == [("OHNE WERT Fall original-id: V1 cli=pi model=kontoa/m1 art=provider "
                       "meldung=insufficient credits insufficient_quota; "
                       "V2 nicht versucht (Konto kontoa leer, kein Pruefer auf anderem Konto)")]


@pytest.mark.parametrize("art", ["local", ""])
def test_art_local_ausfall_wie_heute(fall, monkeypatch, tmp_path, capsys, art):
    modelle = [("pi", "kontoa/m1"), ("pi", "kontoa/m2"), ("opencode", "kontob/m3")]
    _, aufrufe, werte, sperren, merker = _ersatz_welt(
        monkeypatch, tmp_path, modelle, ["internal error"])
    adapter = gn.gc.run_adapter

    def local(*a, **kw):
        res = adapter(*a, **kw)
        res["strukturierter_fehler_art"] = art
        return res

    monkeypatch.setattr(gn.gc, "run_adapter", local)
    assert gn.nachpruefen([fall]) == 0
    assert aufrufe == modelle[:2]
    # #6084 W-MW-12c: lokaler Ausfall setzt keinen Merker, der Erfolg raeumt auf.
    assert len(werte) == 1 and _nur_erfolg(sperren) and not merker.konten()
    assert "OHNE WERT Fall" not in capsys.readouterr().out


@pytest.mark.parametrize("rest_leer", [False, True])
def test_ausfall_grund_formatfehler_nach_rueckgabe(
        fall, monkeypatch, tmp_path, capsys, rest_leer):
    modelle = [("pi", "kontoa/m1"), ("opencode", "kontob/m3")]
    _, aufrufe, werte, _, _ = _ersatz_welt(monkeypatch, tmp_path, modelle, [])
    wahlen = []
    if rest_leer:
        # R7: A scheitert ohne Kontingent-Signal auf freiem Konto. Nur sein
        # Name ist Fall-Gedaechtnis; B ist laut Stand leer. Ein neuer Aufruf
        # kann A schon vor Bs Rueckkehr wieder versuchen.
        import kontingent_stand as ks
        monkeypatch.setattr(ks, "lies", lambda **kw: {"lesbar": True})
        monkeypatch.setattr(ks, "bewerte", lambda stand, cli, model, konto, **kw: dict(
            status="frei" if model == modelle[0][1] else "leer",
            bis="2099-01-01T00:00:00+00:00", konto=konto, quelle="Test",
            stand="2099-01-01T00:00:00+00:00", hinten=False))
        waehle = gn.eskalation.waehle

        def erfasst(*a, **kw):
            wahl = waehle(*a, **kw)
            wahlen.append(wahl)
            return wahl

        monkeypatch.setattr(gn.eskalation, "waehle", erfasst)
    adapter = gn.gc.run_adapter

    def ohne_schluss(*a, **kw):
        res = adapter(*a, **kw)
        res["raw_output"] = "BELEG: kein Urteil"
        return res

    monkeypatch.setattr(gn.gc, "run_adapter", ohne_schluss)
    assert gn.nachpruefen([fall]) == 1
    text = capsys.readouterr().out
    if rest_leer:
        assert aufrufe == [modelle[0], modelle[0]] and not werte
        assert wahlen[0].model == modelle[0][1]
        assert wahlen[-1].model is None
        assert wahlen[-1].kontingent_bis is not None
        assert wahlen[-1].kontingent_frueher_moeglich is True
        assert "bei einem neuen Aufruf frueher" in text
        assert "kein zweites zulaessiges Modell" in text
        return
    assert aufrufe == modelle and not werte
    zeilen = [z for z in text.splitlines() if z.startswith("OHNE WERT Fall")]
    assert zeilen == [("OHNE WERT Fall original-id: V1 cli=pi model=kontoa/m1 art=- "
                       "meldung=Formatfehler: fehlende oder ungueltige Schlusszeile; "
                       "V2 cli=opencode model=kontob/m3 art=- "
                       "meldung=Formatfehler: fehlende oder ungueltige Schlusszeile")]
    assert "kein-adapter-ergebnis" not in zeilen[0]


# --- SYS-WORKER-01 P-DAEMON (#1846): leeres Anbieter-Konto meiden ---
# Ein Kontingent-Signal trifft das KONTO (alle Modelle desselben Abos), nicht nur
# den Modellnamen. Ausfall-Dict wie gemessen (CLI pi); Familienfilter, Konto-Achse
# (`gc._ist_ersetzbar`) und Konto-Label bleiben echt, nur die Anbieter-Grenzen
# (Adapter, Basis, Export, Sperr-Datei) sind lokal ersetzt.

_KONTO_FAMILIEN = {"original": "A", "gleich": "A", "ohne-karte": "B",
                   "kontoa/m1": "B", "kontoa/m2": "B", "kontob/m3": "B",
                   "andere-cli": "C"}


def _konten_welt(monkeypatch, modelle=None):
    """Kandidaten auf zwei Konten (kontoa, kontob), alle in fremder Familie B."""
    modelle = modelle or [("opencode", "kontoa/m1"), ("opencode", "kontoa/m2"),
                          ("opencode", "kontob/m3")]
    _auswahl_setzen(monkeypatch, _KONTO_FAMILIEN, modelle,
                    ohne_freigabe=[("opencode", "ohne-karte")])
    # Konto = Anbieter-Praefix des Modellnamens (wie `gc.konto` fuer diese Namen).
    monkeypatch.setattr(gn.gc, "konto",
                        lambda model, cli=None: str(model).split("/", 1)[0]
                        if "/" in str(model) else "kein-praefix")


def _ausfall_wert(model, signal):
    """Ausfall-Dict wie gemessen (CLI pi): Kontingent, Modell-Zugang oder sonstiges."""
    texte = {
        "konto": "commandcode API error (429): insufficient credits ... insufficient_quota",
        "modell": "commandcode API error (403): this model does not yet include access",
        "sonstiges": "commandcode API error (500): internal error",
    }
    return {"cli": "opencode", "model": model, "adapter_exit": 1, "returncode": 0,
            "run_status": "run_error", "abbruch_grund": "pi_assistant_error",
            "abbruch_beleg": "", "stderr_tail": "", "strukturierter_fehler": True,
            "strukturierter_fehler_art": "provider",
            "strukturierter_fehler_text": texte[signal]}


def _sperren_fake(monkeypatch):
    """Die dauerhafte Sperr-Datei ist eine Datei-Grenze: hier nur ein Zaehler."""
    gerufen = []
    monkeypatch.setattr(gn.gc, "_merke_kontingent_sperren",
                        lambda findings, **kw: gerufen.append(list(findings)) or [])
    return gerufen


def _nur_erfolg(aufrufe):
    """#6084 W-MW-12c: genau ein Erfolgsbefund, keine Absage gemeldet."""
    return (len(aufrufe) == 1 and len(aufrufe[0]) == 1
            and aufrufe[0][0]["adapter_exit"] == 0
            and aufrufe[0][0]["returncode"] == 0
            and bool(aufrufe[0][0]["raw_output"]))


def test_kontingent_ausfall_zweiter_versuch_anderes_konto(fall, monkeypatch, tmp_path, capsys):
    _konten_welt(monkeypatch)
    ordner, aufrufe, werte = _welt(monkeypatch, tmp_path)
    sperren = _sperren_fake(monkeypatch)
    basis_adapter = gn.gc.run_adapter

    def erster_kontingent(cli, model, prompt, timeout, **kw):
        res = basis_adapter(cli, model, prompt, timeout, **kw)
        return _ausfall_wert(model, "konto") if len(aufrufe) == 1 else res

    monkeypatch.setattr(gn.gc, "run_adapter", erster_kontingent)
    assert gn.nachpruefen([fall]) == 0
    # kontoa/m2 steht VOR kontob/m3, wird aber wegen des Kontos uebersprungen.
    assert [m for _, m, _, _, _ in aufrufe] == ["kontoa/m1", "kontob/m3"]
    assert len(werte) == 1 and "Nachpruefer=opencode/kontob/m3" in werte[0][0][3]
    text = capsys.readouterr().out
    assert "KONTO LEER kontoa: Kontingent-Signal" in text
    assert "ausgeschlossen opencode/kontoa/m2: Konto kontoa leer" in text
    # Beleg geht an den vorhandenen Sperr-Merker (einmal, mit genau diesem Ausfall).
    # #6084 W-MW-12c: Absage und danach erfolgreicher Ersatz werden gemeldet.
    assert len(sperren) == 2 and [f["model"] for f in sperren[0]] == ["kontoa/m1"]
    assert _nur_erfolg(sperren[1:])
    assert all(not p.exists() for p in ordner)


def test_konto_merker_spaeterer_fall_waehlt_anderes_konto_zuerst(fall, monkeypatch, tmp_path, capsys):
    _konten_welt(monkeypatch)
    monkeypatch.setattr(gn, "PARALLEL_MAX", 1)  # Reihenfolge der Faelle festlegen
    ordner, aufrufe, werte = _welt(monkeypatch, tmp_path)
    sperren = _sperren_fake(monkeypatch)
    basis_adapter = gn.gc.run_adapter

    def erster_fall_kontingent(cli, model, prompt, timeout, **kw):
        res = basis_adapter(cli, model, prompt, timeout, **kw)
        return _ausfall_wert(model, "konto") if len(aufrufe) == 1 else res

    monkeypatch.setattr(gn.gc, "run_adapter", erster_fall_kontingent)
    zweiter = copy.deepcopy(fall)
    zweiter["metadata"]["pruefung_id"] = "zweiter-fall"
    assert gn.nachpruefen([fall, zweiter]) == 0
    # Fall 1: kontoa/m1 faellt aus, Ersatz auf kontob/m3. Fall 2 beginnt auf
    # kontob/m3, obwohl kontoa/m1 der erste Kandidat der Liste ist.
    assert [m for _, m, _, _, _ in aufrufe] == ["kontoa/m1", "kontob/m3", "kontob/m3"]
    assert "Nachpruefer=opencode/kontob/m3" in werte[-1][0][3]
    text = capsys.readouterr().out
    assert "zurueckgestellt opencode/kontoa/m1: Konto kontoa leer" in text
    # #6084 W-MW-12c: Absage plus zwei Erfolge in den beiden Faellen.
    assert len(sperren) == 3 and [f["model"] for f in sperren[0]] == ["kontoa/m1"]
    assert all(_nur_erfolg([aufruf]) for aufruf in sperren[1:])
    assert all(not p.exists() for p in ordner)


def test_ausfall_ohne_kontingent_signal_wie_heute(fall, monkeypatch, tmp_path, capsys):
    _konten_welt(monkeypatch)
    ordner, aufrufe, werte = _welt(monkeypatch, tmp_path)
    sperren = _sperren_fake(monkeypatch)
    basis_adapter = gn.gc.run_adapter

    def erster_ohne_limit(cli, model, prompt, timeout, **kw):
        res = basis_adapter(cli, model, prompt, timeout, **kw)
        if len(aufrufe) == 1:
            res = _ausfall_wert(model, "sonstiges")
            # Art local = kein Anbieter-Fehler; Weg wie heute, E1 greift nur bei Art provider, #4497.
            res["strukturierter_fehler_art"] = "local"
        return res

    monkeypatch.setattr(gn.gc, "run_adapter", erster_ohne_limit)
    assert gn.nachpruefen([fall]) == 0
    # Kein Kontingent-Signal: nur der Modellname wird ausgeschlossen, das Konto
    # bleibt nutzbar -> kontoa/m2 (nicht kontob/m3).
    assert [m for _, m, _, _, _ in aufrufe] == ["kontoa/m1", "kontoa/m2"]
    text = capsys.readouterr().out
    assert "KONTO LEER" not in text
    assert "ausgeschlossen opencode/kontoa/m1: im ersten Versuch schon verwendet" in text
    assert len(werte) == 1 and "Nachpruefer=opencode/kontoa/m2" in werte[0][0][3]
    # #6084 W-MW-12c: nur Erfolg, keine unbelegte Kontingent-Absage.
    assert _nur_erfolg(sperren)
    assert all(not p.exists() for p in ordner)


def test_alle_konten_leer_kein_zweiter_versuch(fall, monkeypatch, tmp_path, capsys):
    _konten_welt(monkeypatch, modelle=[("opencode", "kontoa/m1"), ("opencode", "kontoa/m2")])
    ordner, aufrufe, werte = _welt(monkeypatch, tmp_path)
    _sperren_fake(monkeypatch)
    basis_adapter = gn.gc.run_adapter

    def jeder_kontingent(cli, model, prompt, timeout, **kw):
        basis_adapter(cli, model, prompt, timeout, **kw)
        return _ausfall_wert(model, "konto")

    monkeypatch.setattr(gn.gc, "run_adapter", jeder_kontingent)
    assert gn.nachpruefen([fall]) == 1
    assert [m for _, m, _, _, _ in aufrufe] == ["kontoa/m1"]  # genau ein Adapter-Aufruf
    assert not werte
    text = capsys.readouterr().out
    assert "kein Pruefer auf anderem Konto" in text
    assert "Leerlauf auf leerem Konto" in text
    assert all(not p.exists() for p in ordner)


def test_modell_zugang_fehlt_sperrt_kein_konto(fall, monkeypatch, tmp_path, capsys):
    _konten_welt(monkeypatch)
    ordner, aufrufe, werte = _welt(monkeypatch, tmp_path)
    sperren = _sperren_fake(monkeypatch)
    basis_adapter = gn.gc.run_adapter

    def erster_zugang(cli, model, prompt, timeout, **kw):
        res = basis_adapter(cli, model, prompt, timeout, **kw)
        return _ausfall_wert(model, "modell") if len(aufrufe) == 1 else res

    monkeypatch.setattr(gn.gc, "run_adapter", erster_zugang)
    assert gn.nachpruefen([fall]) == 0
    # W-KONT-1: ein nicht im Abo enthaltenes Modell sperrt NIE das Konto.
    assert [m for _, m, _, _, _ in aufrufe] == ["kontoa/m1", "kontoa/m2"]
    text = capsys.readouterr().out
    assert "KONTO LEER" not in text
    assert "ausgeschlossen opencode/kontoa/m1: im ersten Versuch schon verwendet" in text
    assert len(werte) == 1 and "Nachpruefer=opencode/kontoa/m2" in werte[0][0][3]
    # #6084 W-MW-12c: Modell-Ausfall sperrt kein Konto; Erfolg wird gemeldet.
    assert _nur_erfolg(sperren)
    assert all(not p.exists() for p in ordner)


def test_konto_merker_ist_thread_sicher_und_ein_objekt_je_lauf(fall, monkeypatch, tmp_path):
    # Thread-Sicherheit: je Konto genau EIN True, auch bei gleichzeitigem Merken.
    merker = gn.KontoMerker()
    start = threading.Barrier(8)
    ergebnisse = []
    ergebnisse_lock = threading.Lock()

    def merken(i):
        start.wait(timeout=30)  # 30 s: Test-Synchronisation nach H2, kein Produktions-Limit.
        treffer = merker.merke("kontoa" if i % 2 == 0 else "kontob", "beleg-%d" % i)
        with ergebnisse_lock:
            ergebnisse.append((i, treffer))

    threads = [threading.Thread(target=merken, args=(i,)) for i in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    assert len(ergebnisse) == 8
    treffer = [i for i, neu in ergebnisse if neu]
    assert len(treffer) == 2 and {i % 2 for i in treffer} == {0, 1}
    assert merker.konten() == frozenset({"kontoa", "kontob"})
    assert merker.merke("kontoa") is False and merker.merke("kontob") is False

    # Ein Merker je `nachpruefen()`-Aufruf: zwei Laeufe teilen ihn nicht.
    _konten_welt(monkeypatch, modelle=[("opencode", "kontoa/m1"), ("opencode", "kontoa/m2")])
    monkeypatch.setattr(gn, "PARALLEL_MAX", 1)
    ordner, _, werte = _welt(monkeypatch, tmp_path)
    _sperren_fake(monkeypatch)
    gesehen = []
    echt = gn.kontingent_merken

    def erfassend(res, lauf_merker):
        gesehen.append(lauf_merker)
        return echt(res, lauf_merker)

    monkeypatch.setattr(gn, "kontingent_merken", erfassend)

    def jeder_kontingent(cli, model, prompt, timeout, **kw):
        return _ausfall_wert(model, "konto")

    monkeypatch.setattr(gn.gc, "run_adapter", jeder_kontingent)
    assert gn.nachpruefen([copy.deepcopy(fall)]) == 1
    assert gn.nachpruefen([copy.deepcopy(fall)]) == 1
    assert len(gesehen) == 2  # je Lauf genau ein Kontingent-Ausfall im ersten Versuch
    assert gesehen[0] is not gesehen[1]
    assert gesehen[0].konten() == gesehen[1].konten() == frozenset({"kontoa"})
    assert not werte
    assert all(not p.exists() for p in ordner)
