"""W-DELEGATOR-PI-1 E1 bis E3: Sitzungswerkzeuge fuer Pi GUI und Fuellstand-Melder.

Gegenstand: .pi/extensions/ks_sitzung.js (ks_sitzung_start/-zeigen/-melden, ks_pi_fassung) und
.pi/extensions/ks_kontext_melder.js (ks_fuellstand, Melde-/Halte-Zeile). Plan:
Plan BAUPLAN_SYS-DELEGATOR-START-01_W-DELEGATOR-PI-1.md im Ordner des Vorhabens 891 (B2 bis B6, Beispiele 1 bis 9).

Naht fuer Electron (V4, Systemgrenze): tests/fixtures/pi_gui_lauf/sitzung_treiber.mjs ersetzt nur `electron`
und `window.piApp`. Das Renderer-Skript aus ks_sitzung.js laeuft echt in einem vm-Kontext gegen diese
Attrappe; die Erweiterungen laufen unveraendert. Der echte App-Lauf gehoert nicht in die Pruefsuite
(Rezept README.md im Fixture-Ordner). Beispiel 6 (Chef-Abbruch) ist ohne App nur als "Erweiterung
fasst den Mini nicht an" pruefbar; der Lauf-Beleg steht im Bericht des Baus (E0 M3, E1-Lauf).
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from _ort_hilfe import PROBE_HAUPT  # noqa: E402
from start_hilfe import verborgen_kwargs  # noqa: E402

_REPO = Path(__file__).resolve().parents[1]
_EXT = _REPO / ".pi" / "extensions"
_TREIBER = _REPO / "tests" / "fixtures" / "pi_gui_lauf" / "sitzung_treiber.mjs"

pytestmark = [
    pytest.mark.skipif(shutil.which("node") is None, reason="node fehlt"),
    pytest.mark.schwer(
        warum_nicht_leichter="fährt die Pi-Erweiterungen in Node, weil sie JavaScript sind",
        zustaendig="SYS-DELEGATOR-START-01",
    ),
]


def _arbeitsordner(tmp_path):
    ext = tmp_path / ".pi" / "extensions"
    ext.mkdir(parents=True)
    for name in ("ks_sitzung.js", "ks_kontext_melder.js"):
        shutil.copy(_EXT / name, ext / name)
    (tmp_path / "package.json").write_text('{"type":"module"}', encoding="utf-8")
    shutil.copy(_TREIBER, tmp_path / "treiber.mjs")
    return tmp_path


def _umgebung():
    """Die Stille-Marke eines Fremd-CLI-Laufs darf den Melder im Treiber nicht stumm schalten."""
    env = dict(os.environ)
    env.pop("KS_SELBSTLAUF_STILL", None)
    env["PATH"] = os.path.dirname(sys.executable) + os.pathsep + env.get("PATH", "")   # die Plugins rufen `python` (W5 L4)
    return env


def _fahre(tmp_path, szenario, **opt):
    ordner = _arbeitsordner(tmp_path)
    # E1e: Ohne explizite Rolle wird der echte Treiber-Default geprueft.
    p = subprocess.run(["node", "treiber.mjs", json.dumps(dict(opt, szenario=szenario))], cwd=ordner,
                       capture_output=True, text=True, encoding="utf-8", timeout=120, env=_umgebung(),
                       stdin=subprocess.DEVNULL, **verborgen_kwargs())
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout.strip().splitlines()[-1])


def test_e1e_t7_treiber_default_startet_planer(tmp_path):
    """E1e T7/Fixture-Absatz: kein verdeckter Alt-Wert im Standard-Aufruf."""
    r = _fahre(tmp_path, "start")
    assert r["r"]["ok"], r["r"]
    assert r["r"]["details"]["rolle"] == "planer"
    assert r["startThread"] == 1


def test_e1e_t7_gui_rezepte_senden_planer():
    """E1e T7/Fixture-Absatz: echte Rezept-Ausgabe statt nur expliziter Testparameter."""
    p = subprocess.run(
        ["node", "-e", """
const {decide} = require('./tests/fixtures/pi_gui_lauf/rules.js');
const namen = ['chefB1', 'chefB2', 'chefB3', 'chefB5', 'chefB6', 'chefZeit', 'chefB4'];
console.log(JSON.stringify(namen.map(name => ({name, antwort: decide({
  tools: [{name: 'ks_sitzung_start'}],
  messages: [{role: 'user', content: `[[S:${name}]]`}]
}, null, 'C:/probe')}))));
"""], cwd=_REPO, capture_output=True, text=True, encoding="utf-8",
        stdin=subprocess.DEVNULL, timeout=120, env=_umgebung(),
        **verborgen_kwargs(),
    )
    assert p.returncode == 0, p.stderr
    for rezept in json.loads(p.stdout):
        aufrufe = rezept["antwort"]["tool_calls"]
        assert aufrufe, rezept
        for aufruf in aufrufe:
            assert aufruf["name"] == "ks_sitzung_start", rezept
            assert aufruf["args"]["rolle"] == "planer", rezept


def test_werkzeugtexte_nennen_manager_statt_chef(tmp_path):
    """E1b/A4: Auch gebeugte Rollennamen in registrierten Tool-Texten verschwinden."""
    ordner = _arbeitsordner(tmp_path)
    p = subprocess.run(
        ["node", "--input-type=module", "-e", """
import ksSitzung from './.pi/extensions/ks_sitzung.js';
const werkzeuge = [];
ksSitzung({on: () => {}, registerTool: (tool) => werkzeuge.push({name: tool.name, description: tool.description})});
console.log(JSON.stringify(werkzeuge));
"""],
        cwd=ordner, capture_output=True, text=True, encoding="utf-8",
        stdin=subprocess.DEVNULL, timeout=120, env=_umgebung(),
        **verborgen_kwargs(),
    )
    assert p.returncode == 0, p.stderr
    werkzeuge = {tool["name"]: tool["description"] for tool in json.loads(p.stdout)}
    assert "Erster Schritt des Managers." in werkzeuge["ks_pi_fassung"]
    for name, text in werkzeuge.items():
        assert "Chef" not in text and "Mini" not in text, (name, text)


# ---------------------------------------------------------------- Beispiel 1
def test_b1_start_traegt_ordner_ein_und_startet_mit_genau_dem_modell(tmp_path):
    # E1e: Alt-Wert entfernt; Negativfaelle in T7 unten.
    r = _fahre(tmp_path, "start", ticket=900, rolle="planer", modell="mock/mock-a")
    assert r["r"]["ok"], r["r"]
    assert r["aufrufe"] == ["addWorkspacePath", "startThread"]  # nur Schreib-/Startaufrufe sind protokolliert
    assert r["addPfad"]["p"].endswith("900") and "Bau.worktrees" in r["addPfad"]["p"]
    eing = r["startEingabe"]["inp"]
    assert (eing["provider"], eing["modelId"], eing["environment"]) == ("mock", "mock-a", "local")
    assert "Rolle `ks-steuer`" in eing["prompt"] and "Auftrag.md" in eing["prompt"]
    text = r["r"]["text"]
    assert "Sitzung sid-" in text and "Modell mock/mock-a" in text and "Laufbeleg: ja" in text


def test_t12_planer_und_mini_starten_gleichen_auftrag(tmp_path):
    """E1e: Alt-Wert entfernt, Gegentest T7: mini abgelehnt, planer startet unveraendert."""
    planer = _fahre(tmp_path / "a", "start", ticket=900, rolle="planer", modell="mock/mock-a")
    mini = _fahre(tmp_path / "b", "start", ticket=900, rolle="mini", modell="mock/mock-a")
    assert planer["r"]["ok"], planer["r"]
    assert not mini["r"]["ok"], mini["r"]
    assert "rolle ist Pflicht: planer oder ticket" in mini["r"]["fehler"]
    assert mini["startThread"] == 0 and mini["addWorkspace"] == 0
    assert "Rolle `ks-steuer`" in planer["startEingabe"]["inp"]["prompt"]
    assert planer["r"]["details"]["rolle"] == "planer"
    assert "Rolle planer" in planer["r"]["text"] and "Rolle mini" not in planer["r"]["text"]
    quelle = (_REPO / ".pi/extensions/ks_sitzung.js").read_text(encoding="utf-8")
    assert 'enum: ["planer", "ticket"]' in quelle
    assert '"mini"' not in quelle


@pytest.mark.parametrize("rolle", ["mini", "chef", "manager"])
def test_t12_chef_und_manager_werden_abgelehnt(tmp_path, rolle):
    """E1d T12/B5: das Werkzeug startet keinen Manager; kein stiller Ersatz, nichts wird gestartet."""
    r = _fahre(tmp_path, "start", ticket=900, rolle=rolle, modell="mock/mock-a")
    assert not r["r"]["ok"]
    assert "rolle ist Pflicht: planer oder ticket" in r["r"]["fehler"]
    assert r["startThread"] == 0 and r["addWorkspace"] == 0


def test_b1_ordner_steht_schon_in_der_seitenleiste_ohne_sitzung(tmp_path):
    r = _fahre(tmp_path, "start", vorhanden=[{"ticket": 900, "sessions": []}])
    assert r["r"]["ok"] and r["addWorkspace"] == 0 and r["startThread"] == 1


def test_b1_rolle_ticket_nimmt_den_kurzen_auftrag(tmp_path):
    r = _fahre(tmp_path, "start", rolle="ticket")
    assert r["startEingabe"]["inp"]["prompt"] == "Lies Auftrag.md im Ordner."


# ---------------------------------------------------------------- Beispiel 2
def test_b2_vorhandene_sitzung_blockt_den_start(tmp_path):
    r = _fahre(tmp_path, "start", vorhanden=[{"ticket": 900, "sessions": [{"status": "idle"}]}])
    assert not r["r"]["ok"]
    assert r["startThread"] == 0 and r["addWorkspace"] == 0
    assert "alt-900-0" in r["r"]["fehler"] and "ks_sitzung_melden" in r["r"]["fehler"]


def test_b2_nur_archivierte_sitzung_blockt_nicht(tmp_path):
    r = _fahre(tmp_path, "start", vorhanden=[{"ticket": 900, "sessions": [{"archivedAt": "2026-11-01"}]}])
    assert r["r"]["ok"] and r["startThread"] == 1


# ---------------------------------------------------------------- Beispiel 3
def test_b3_unbekanntes_modell_meldet_app_fehler_wortlich_ohne_ersatz(tmp_path):
    r = _fahre(tmp_path, "start", modell="mock/nope")
    assert not r["r"]["ok"]
    assert "Unknown model mock:nope" in r["r"]["fehler"]
    assert r["startThread"] == 1  # kein zweiter Versuch, auch nicht mit Standardmodell


def test_b3_modell_ist_pflicht_und_kein_standardmodell(tmp_path):
    r = _fahre(tmp_path, "eingaben", faelle={
        "ohne": {"ticket": 900, "rolle": "planer"},
        "leer": {"ticket": 900, "rolle": "planer", "modell": ""},
        "ohne_id": {"ticket": 900, "rolle": "planer", "modell": "mock/"},
        "ohne_rolle": {"ticket": 900, "modell": "mock/mock-a"},
    })
    for k, v in r["out"].items():
        assert not v["ok"], k
    assert "kein Standardmodell" in r["out"]["ohne"]["fehler"]
    assert r["startThread"] == 0


def test_b3_fehler_von_addworkspacepath_ist_laut_und_startet_nichts(tmp_path):
    r = _fahre(tmp_path, "start", addFehler="ENOENT kaputt")
    assert not r["r"]["ok"] and "addWorkspacePath: ENOENT kaputt" in r["r"]["fehler"]
    assert r["startThread"] == 0


def test_b3_modell_abweichung_im_neuen_thread_wird_gemeldet(tmp_path):
    r = _fahre(tmp_path, "start", modell="mock/mock-a", istModell="mock/mock-b")
    assert r["r"]["ok"]
    assert "WARNUNG" in r["r"]["text"] and "Soll mock/mock-a" in r["r"]["text"] and "Ist mock/mock-b" in r["r"]["text"]


# ---------------------------------------------------------------- Beispiel 4 und A2
def _a2_behauptungen(r):
    """Fassung 9.9.9: das Werkzeug verweigert mit Fassung, ruft aber nie startThread auf."""
    assert not r["r"]["ok"], "Werkzeug startet auf einer ungeprüften Fassung"
    assert "9.9.9" in r["r"]["fehler"] and "1.0.1" in r["r"]["fehler"]
    assert r["startThread"] == 0 and r["addWorkspace"] == 0, "Start trotz falscher Fassung"


def test_a2_fassung_999_verweigert(tmp_path):
    _a2_behauptungen(_fahre(tmp_path, "start", version="9.9.9"))


def test_a2_gegenprobe_ohne_fassungspruefung_ist_der_test_rot(tmp_path):
    """Die Pruefung ist der Grund der Verweigerung: ohne sie startet das Werkzeug auf Fassung 9.9.9."""
    ordner = _arbeitsordner(tmp_path)
    datei = ordner / ".pi" / "extensions" / "ks_sitzung.js"
    text = datei.read_text(encoding="utf-8")
    marke = "if (!fassung.ok) throw new Error(fassung.text); // FASSUNGS-PRUEFUNG"
    assert marke in text, "Pruef-Zeile fehlt oder wurde umbenannt"
    datei.write_text(text.replace(marke, "// Pruefung entfernt (Gegenprobe)"), encoding="utf-8")
    p = subprocess.run(["node", "treiber.mjs", json.dumps({"szenario": "start", "version": "9.9.9", "rolle": "planer"})], cwd=ordner,
                       capture_output=True, text=True, encoding="utf-8", timeout=120, env=_umgebung(),
                       **verborgen_kwargs())
    assert p.returncode == 0, p.stderr
    r = json.loads(p.stdout.strip().splitlines()[-1])
    assert r["startThread"] == 1  # der Start passiert wirklich
    with pytest.raises(AssertionError):
        _a2_behauptungen(r)


def test_b4_fehlender_piapp_name_wird_wortlich_genannt(tmp_path):
    r = _fahre(tmp_path, "start", fehlt=["startThread"])
    assert not r["r"]["ok"]
    assert "window.piApp.startThread" in r["r"]["fehler"]
    assert r["aufrufe"] == []  # nichts an der App versucht, kein anderer Startweg


def test_b4_alle_drei_werkzeuge_verweigern_bei_falscher_fassung(tmp_path):
    r = _fahre(tmp_path, "verweigert", version="9.9.9")
    for k in ("start", "zeigen", "melden"):
        assert not r[k]["ok"] and "9.9.9" in r[k]["fehler"], k
    assert r["aufrufe"] == []


def test_b4_ohne_fenster_und_ohne_electron_laut(tmp_path):
    r = _fahre(tmp_path, "start", keinFenster=True)
    assert not r["r"]["ok"] and "kein Pi-GUI-Fenster" in r["r"]["fehler"]
    r = _fahre(tmp_path / "cli", "cli")
    assert not r["r"]["ok"] and "nur in Pi GUI" in r["r"]["fehler"]
    assert not r["z"]["ok"] and "nur in Pi GUI" in r["z"]["fehler"]
    assert set(r["werkzeuge"]) == {"ks_sitzung_start", "ks_sitzung_zeigen", "ks_sitzung_melden", "ks_pi_fassung"}
    assert r["notify"] == []  # Laden im CLI ist still


# ---------------------------------------------------------------- Beispiel 5
def test_b5_zwei_starts_im_selben_zug_laufen_nacheinander_mit_beleg(tmp_path):
    r = _fahre(tmp_path, "parallel")
    assert r["a"]["ok"] and r["b"]["ok"]
    assert "Laufbeleg: ja" in r["a"]["text"] and "Laufbeleg: ja" in r["b"]["text"]
    ev = [e for e in r["ereignisse"] if e.startswith(("startThread", "turn_start"))]
    assert ev == ["startThread:900", "turn_start:900", "startThread:901", "turn_start:901"], ev


def test_b5_ausbleibender_beleg_heisst_unbestaetigt_und_der_naechste_start_folgt(tmp_path):
    # V3: Wartegrenze als Naht (belegWarteMs), kein Warten auf die 60 s des Produkts.
    r = _fahre(tmp_path, "parallel", beleg=False, belegWarteMs=200)
    assert r["a"]["ok"] and "unbestätigt" in r["a"]["text"] and "kein zweiter Start" in r["a"]["text"]
    assert "unbestätigt" in r["b"]["text"]
    assert r["aufrufe"].count("startThread") == 2  # je Ordner genau ein Start


# ---------------------------------------------------------------- Beispiel 6
def test_b6_ende_des_chefs_beruehrt_den_mini_nicht(tmp_path):
    r = _fahre(tmp_path, "chef_ende")
    assert r["r"]["ok"]
    assert r["neueAufrufe"] == []  # kein Abbruch, kein Archiv, kein Lauf-Eingriff an der App
    assert r["miniPi"] is True and r["miniBeleg"] is True  # der Mini bleibt vollstaendig im Register, nichts wird geloest
    assert r["chefImRegister"] is False                    # der Chef raeumt sich selbst auf
    # Echtes Weiterlaufen des Minis ist die Lauf-Probe (E0 M3, E1-Lauf), nicht dieser Test.


# ---------------------------------------------------------------- Beispiel 7
def test_b7_child_ende_weckt_den_mini_mit_ticket_und_stand_abruf(tmp_path):
    r = _fahre(tmp_path, "child")
    assert r["c"]["ok"] and r["kindOrdner"] == "901"
    assert len(r["miniNach"]) == 1
    nach = r["miniNach"][0]
    assert nach["x"] == "ticket-901 hat einen Lauf beendet. Stand: `gh issue view 901 --comments`."
    assert nach["o"] == {"deliverAs": "followUp"}
    assert r["chefNach"] == []  # das Ende des Minis selbst wird nicht an den Chef gemeldet (Rolle mini)


def test_b7_child_der_vor_rueckkehr_des_starts_endet_wird_trotzdem_gemeldet(tmp_path):
    # E1-Lauf (Attrappe): der Child-Lauf endete 0,6 s vor der Rueckkehr des Werkzeugs; die Rueckmeldung haengt am Ordner.
    r = _fahre(tmp_path, "child", frueh=True)
    zeilen = [n["x"] for n in r["miniNach"]]
    assert zeilen and zeilen[0] == "ticket-901 hat einen Lauf beendet. Stand: `gh issue view 901 --comments`."


def test_rueckmeldung_gilt_fuer_eine_meldung_keine_kaskade_kein_pingpong(tmp_path):
    r = _fahre(tmp_path, "child", zweimal=True)
    assert len(r["miniNach"]) == 1   # drei Turn-Enden des Childs ergeben eine Zeile
    assert r["chefNach"] == []       # Chef-Lauf nach der Zeile und Mini-Ende loesen nichts zurueck


def test_modell_fehlt_oder_unbekannt_verweist_auf_zeigen_statt_konfig_dateien(tmp_path):
    r = _fahre(tmp_path, "eingaben", faelle={"ohne": {"ticket": 900, "rolle": "planer"},
                                             "falsch": {"ticket": 900, "rolle": "planer", "modell": "mock/nope"}})
    for k in ("ohne", "falsch"):
        assert not r["out"][k]["ok"]
        assert "ks_sitzung_zeigen" in r["out"][k]["fehler"] and "nie Konfig-Dateien lesen" in r["out"][k]["fehler"]
    assert "Unknown model mock:nope" in r["out"]["falsch"]["fehler"]  # App-Fehler bleibt wörtlich


def test_b7_helfer_hand_sitzung_und_veraltete_zuordnung_melden_nicht(tmp_path):
    r = _fahre(tmp_path, "child_helfer")
    assert r["nachHelfer"] == 0    # Helfer im Child-Ordner endet vor dem Child: keine Zeile
    assert r["nachChild"] == 1     # nur die gebundene Child-Sitzung meldet
    assert r["nachHand"] == 1      # spaetere Hand-Sitzung im selben Ordner meldet nicht
    assert r["nachVeraltet"] == 1  # nach Ende des Childs ist die Zuordnung weg
    assert r["meldeAn"] == []


def test_register_raeumt_beim_shutdown_vollstaendig_auf(tmp_path):
    r = _fahre(tmp_path, "aufraeumen")
    assert r["vorher"] == {"beleg": True, "meldeAn": 1, "sessions": True}
    assert r["nachher"] == {"beleg": False, "warter": False, "meldeAn": 0, "sessions": False}


def test_shutdown_waehrend_des_wartens_beendet_den_start_als_unbestaetigt(tmp_path):
    # V3: Wartegrenze als Naht (5 s); das Ende kommt durch den Shutdown, nicht durch den Ablauf.
    r = _fahre(tmp_path, "warten_shutdown", beleg=False, belegWarteMs=5000)
    assert r["r"]["ok"] and "unbestätigt" in r["r"]["text"]
    assert r["dauerMs"] < 4000 and r["warter"] == 0


def test_kanonisch_junction_auf_fremden_ort_wird_verweigert(tmp_path):
    r = _fahre(tmp_path, "start", junction="900")
    assert not r["r"]["ok"] and "nicht direkt im Ticket-Dach" in r["r"]["fehler"]
    assert r["startThread"] == 0 and r["addWorkspace"] == 0
    r = _fahre(tmp_path / "ok", "start")
    assert r["r"]["ok"]  # Gegenprobe: ein echter Geschwister-Ordner passiert


def test_alter_lasterror_gilt_nicht_als_neuer_neuer_fehler_schon(tmp_path):
    r = _fahre(tmp_path, "start", alterFehler="Unknown model mock:nope", bleibtAlt=True)
    assert r["r"]["ok"], r["r"]  # alter Fehler bleibt im Zustand stehen, Start gelingt trotzdem
    r = _fahre(tmp_path / "zwei", "start", alterFehler="alt", addFehler="neu kaputt")
    assert not r["r"]["ok"] and "addWorkspacePath: neu kaputt" in r["r"]["fehler"]


def test_modellfehler_dann_neuer_ordner_startet(tmp_path):
    r = _fahre(tmp_path, "modellfehler_dann_ordner")
    assert not r["a"]["ok"] and "Unknown model mock:nope" in r["a"]["fehler"]
    assert r["b"]["ok"]  # alter Modellfehler blockiert den naechsten, neuen Ordner nicht
    assert not r["c"]["ok"] and "startThread: Unknown model" in r["c"]["fehler"]
    assert not r["d"]["ok"] and "Unknown model mock:nope" in r["d"]["fehler"]  # gleicher Fehler zweimal bleibt laut


def test_b7_mini_nicht_geladen_ist_laut_nicht_still(tmp_path):
    r = _fahre(tmp_path, "child", miniGeschlossen=True)
    assert r["miniNach"] == []
    kind = r["c"]["details"]["sitzung"]
    assert any(s == kind and "nicht möglich (nicht geladen)" in m for s, m in r["notify"])


# ---------------------------------------------------------------- Weitergabe und Zeigen (B2)
def test_melden_gibt_an_geladene_sitzung_weiter_und_verweigert_den_rest_laut(tmp_path):
    r = _fahre(tmp_path, "melden")
    assert r["nachTicket"]["ok"] and r["nachSitzung"]["ok"]
    assert [n["o"] for n in r["miniNach"]] == [{"deliverAs": "followUp"}] * 2
    assert "Hans sagt: weiter" in r["miniNach"][0]["x"] and "chef-1" in r["miniNach"][0]["x"]
    assert not r["unbekannt"]["ok"] and "nicht geladen" in r["unbekannt"]["fehler"]
    assert not r["fremd"]["ok"] and "nicht in einem Ticket-Ordner" in r["fremd"]["fehler"]
    assert not r["leer"]["ok"]


def test_melden_nach_neustart_sagt_laut_nicht_geladen(tmp_path):
    r = _fahre(tmp_path, "melden", miniGeschlossen=True)
    assert not r["geschlossen"]["ok"]
    assert "nicht geladen" in r["geschlossen"]["fehler"] and "Hans stößt den Planer an" in r["geschlossen"]["fehler"]


def test_zeigen_nennt_sitzung_zustand_modell(tmp_path):
    r = _fahre(tmp_path, "zeigen")
    assert "ticket 900 | sid-" in r["alle"]["text"] and "running" in r["alle"]["text"] and "mock/mock-a" in r["alle"]["text"]
    assert r["eins"]["text"].count("\n") == 2  # zwei Modellzeilen + eine Sitzungszeile
    kopf = r["alle"]["text"].splitlines()[:2]
    assert kopf == ["Eigenes Modell: mock/mock-a", "Verfügbare Modelle (<anbieter>/<id>): mock/mock-a, mock/mock-b"]
    assert "mock-x" not in r["alle"]["text"]  # nicht verfuegbares Modell wird nicht genannt
    assert "keine Sitzung" in r["leer"]["text"]


def test_nur_ticket_nummern_keine_freien_pfade_und_auftrag_pflicht(tmp_path):
    r = _fahre(tmp_path, "eingaben", ohneAuftrag=["902"], faelle={
        "pfad": {"ticket": "..\\..\\Bau_System", "rolle": "planer", "modell": "mock/mock-a"},
        "hauptordner": {"ticket": PROBE_HAUPT, "rolle": "planer", "modell": "mock/mock-a"},
        "wort": {"ticket": "abc", "rolle": "planer", "modell": "mock/mock-a"},
        "ohne_auftrag": {"ticket": 902, "rolle": "planer", "modell": "mock/mock-a"},
        "fehlt": {"ticket": 12345, "rolle": "planer", "modell": "mock/mock-a"},
    })
    for k, v in r["out"].items():
        assert not v["ok"], k
    assert "nur Ziffern" in r["out"]["pfad"]["fehler"]
    assert "erst `auf 902`" in r["out"]["ohne_auftrag"]["fehler"]
    assert "erst `auf 12345`" in r["out"]["fehlt"]["fehler"]
    assert r["startThread"] == 0


# ---------------------------------------------------------------- Beispiel 9 (E3)
_GH_NEU = json.dumps({"tag_name": "v1.1.0", "published_at": "2026-12-01T00:00:00Z", "body": "NEU: Ordner-uebergreifende Nachrichten (#302)"})


def test_b9_neuere_fassung_nennt_drei_staende_notizen_und_erst_pruefen(tmp_path):
    r = _fahre(tmp_path, "fassung", ghAntwort=_GH_NEU)["r"]
    assert r["ok"]
    t = r["text"]
    assert "Installierte Fassung: 1.0.1" in t and "Geprüfte Fassung: 1.0.1" in t and "Neueste Fassung: 1.1.0" in t
    assert "NEU: Ordner-uebergreifende Nachrichten (#302)" in t
    assert "Erst prüfen" in t and "dann einspielen" in t


def test_b9_gleiche_fassung_hat_keinen_pruefhinweis(tmp_path):
    gh = json.dumps({"tag_name": "v1.0.1", "published_at": "2026-09-26", "body": "alt"})
    t = _fahre(tmp_path, "fassung", ghAntwort=gh)["r"]["text"]
    assert "Neueste Fassung: 1.0.1" in t and "Erst prüfen" not in t


def test_b9_installierte_abweichung_und_netzfehler_sind_laut(tmp_path):
    t = _fahre(tmp_path, "fassung", version="9.9.9", ghFehler="kein Netz")["r"]["text"]
    assert "Installierte Fassung: 9.9.9" in t and "nicht geprüft, Ursache: kein Netz" in t
    assert "verweigert" in t


# ---------------------------------------------------------------- E2 Fuellstand
def _repo_mit_zeigen(tmp_path, kontext=None):
    """Attrappen-Repo: Stamm-Marke `scripts/wurzeln.py` (W-RG-9) und eine Attrappe von
    `scripts/kontext_fuellstand.py`, die `--schwellen --json` beantwortet (ohne `kontext`: keine Schwellen)."""
    (tmp_path / "AGENTS.md").write_text("x", encoding="utf-8")
    (tmp_path / "scripts").mkdir(exist_ok=True)
    (tmp_path / "scripts" / "wurzeln.py").write_text("", encoding="utf-8")
    d = {"kennung": "ticket-971"}
    if kontext is not None:
        d.update(kontext)
    (tmp_path / "scripts" / "kontext_fuellstand.py").write_text("print(%r)\n" % json.dumps(d), encoding="utf-8")


def _usage(tokens, fenster=100000):
    return {"tokens": tokens, "contextWindow": fenster, "percent": None if tokens is None else tokens * 100 / fenster}


def test_b8_nach_verdichtung_ist_nicht_messbar_mit_ursache_ohne_schaetzung(tmp_path):
    r = _fahre(tmp_path, "melder", usages=[],
               werkzeugUsages=[{"tokens": None, "contextWindow": 100000, "percent": None}, None,
                               _usage(0), _usage(120000), {"tokens": 5, "contextWindow": 0}, _usage(55000), _usage(70001)],
               einordnung=[{"tokens": None, "contextWindow": 100000}])
    w = r["werkzeug"]
    assert w["0"] == "nicht messbar: nach Verdichtung bis zur nächsten Antwort"
    assert w["1"] == "nicht messbar: Modell-Fenster fehlt"
    assert w["2"] == "nicht messbar: noch keine Antwort"
    assert w["3"] == "nicht messbar: Wert über der Bezugsgröße"
    assert w["4"] == "nicht messbar: Modell-Fenster fehlt"
    assert w["5"].startswith("55000 von 100000 = 55 %") and "getContextUsage" in w["5"]
    assert w["6"].startswith("70001 von 100000 = 70 %")
    assert r["einordnung"][0]["messbar"] is False and "tokens" not in r["einordnung"][0]
    assert "ks_fuellstand" in r["werkzeuge"]


def test_e2_melde_und_halte_zeile_je_wechsel_eine_zeile_mit_ruecksetzen(tmp_path):
    _repo_mit_zeigen(tmp_path, kontext={"melden": 50, "halten": 65})
    u = [_usage(40000), _usage(55000), _usage(56000), _usage(70000), _usage(71000),
         _usage(40000), _usage(55000), _usage(None), _usage(55000)]
    s = _fahre(tmp_path, "melder", usages=u)["schritte"]
    assert s[0] is None and s[2] is None and s[4] is None
    assert s[1] == ["Kontext ticket-971: 55000 von 100000 (55 %) - Melde-Schwelle erreicht"]
    # Abweichung (#4033, E7, T7.3): feste Zeile ohne Anweisung (die kommt aus nachzug.py, eine Textquelle).
    assert len(s[3]) == 1 and s[3][0].endswith("- Schwelle erreicht") and "70 %" in s[3][0]
    assert s[5] is None                       # Unterschreiten setzt zurueck, keine Zeile
    assert len(s[6]) == 1 and "Melde-Schwelle" in s[6][0]  # neue Ueberschreitung meldet wieder
    assert s[7] is None                       # nach Verdichtung: nicht messbar, Melder schweigt
    assert len(s[8]) == 1 and "Melde-Schwelle" in s[8][0]  # Verdichtung hat zurueckgesetzt


def test_e2_schwellen_nur_aus_dem_schwellen_modus(tmp_path):
    _repo_mit_zeigen(tmp_path, kontext={"melden": 20, "halten": 30})
    s = _fahre(tmp_path, "melder", usages=[_usage(25000), _usage(35000)])["schritte"]
    # Abweichung (#4033, E7, T7.3): die feste Halte-Zeile trägt keine Anweisung mehr („Halt…“ steht in nachzug.py).
    assert "Melde-Schwelle" in s[0][0] and s[1][0].endswith("- Schwelle erreicht")


_LAUT_OHNE_SCHWELLEN = ("Kontext ticket-971: Schwellen nicht lesbar (Schwellen fehlen oder sind ungueltig)"
                        " - Fuellstand selbst messen: python scripts/kontext_fuellstand.py")


def test_e2_ohne_schwellen_in_der_antwort_laute_zeile_und_nicht_messbar_schweigt(tmp_path):
    _repo_mit_zeigen(tmp_path, kontext=None)
    s = _fahre(tmp_path, "melder", usages=[_usage(90000), _usage(90000)])["schritte"]
    assert s[0] == [_LAUT_OHNE_SCHWELLEN] and s[1] is None      # laut, eine Zeile je Fehlerlauf, keine Ersatz-Zahl
    (tmp_path / "zwei").mkdir()
    _repo_mit_zeigen(tmp_path / "zwei", kontext={"melden": 50, "halten": 65})
    s = _fahre(tmp_path / "zwei", "melder", usages=[None, _usage(0), _usage(None), _usage(200000)])["schritte"]
    assert s == [None, None, None, None]


def test_e2_schwellen_abruf_scheitert_laute_zeile_mit_grund_ohne_ersatzzahl(tmp_path):
    """Audit-Einwand W-RG-9: Scheitert der Kindprozess oder ist die Ausgabe ungueltig, meldet der Melder
    das laut (Grund + Weg zur Selbstmessung), einmal je Fehlerlauf, und nennt nie eine Ersatz-Zahl."""
    _repo_mit_zeigen(tmp_path, kontext={"melden": 50, "halten": 65})
    skript = tmp_path / "scripts" / "kontext_fuellstand.py"
    skript.write_text("import sys\nsys.exit(3)\n", encoding="utf-8")
    s = _fahre(tmp_path, "melder", usages=[_usage(70000), _usage(70000)])["schritte"]
    assert len(s[0]) == 1 and s[0][0].startswith("Kontext <unbekannt>: Schwellen nicht lesbar (Kindprozess scheiterte")
    assert s[0][0].endswith("Fuellstand selbst messen: python scripts/kontext_fuellstand.py")
    assert "70000" not in s[0][0] and "%" not in s[0][0] and s[1] is None
    (tmp_path / "zwei").mkdir()
    _repo_mit_zeigen(tmp_path / "zwei", kontext={"melden": 50, "halten": 65})
    (tmp_path / "zwei" / "scripts" / "kontext_fuellstand.py").write_text("print('kein json')\n", encoding="utf-8")
    s = _fahre(tmp_path / "zwei", "melder", usages=[_usage(70000)])["schritte"]
    assert s == [["Kontext <unbekannt>: Schwellen nicht lesbar (Ausgabe ist kein gueltiges JSON)"
                  " - Fuellstand selbst messen: python scripts/kontext_fuellstand.py"]]


def test_e2_keine_stellungs_zeile_nur_die_fuellstands_zeile(tmp_path):
    _repo_mit_zeigen(tmp_path, kontext={"melden": 50, "halten": 65})
    s = _fahre(tmp_path, "melder", usages=[_usage(70000), _usage(70000)])["schritte"]
    # Abweichung (#4033, E7, T7.3): die feste Halte-Zeile trägt keine Anweisung mehr („Halt…“ steht in nachzug.py).
    assert len(s[0]) == 1 and s[0][0].startswith("Kontext ticket-971: ") and s[0][0].endswith("- Schwelle erreicht")
    assert not any("Selbstlauf" in z for z in s[0])
    assert s[1] is None


# ---------------------------------------------------------------- Ticket-Ordner neuer Form (<Ort>/ks-bau/<nr>)
_DACH_SKRIPT = """
import { baueSitzung } from "./.pi/extensions/ks_sitzung.js";
const P = JSON.parse(process.argv[1]);
const ws = [];
const piApp = {
  getState: async () => ({ runtimeByWorkspace: {}, workspaces: ws }),
  selectSession: async () => ({}),
  addWorkspacePath: async (p) => { ws.push({ id: "ws" + ws.length, path: p, sessions: [] }); return { workspaces: ws }; },
  startThread: async (inp) => {
    const w = ws.find((x) => x.id === inp.rootWorkspaceId);
    const sid = "sid" + w.id;
    w.sessions.push({ id: sid, status: "running", config: { provider: "mock", modelId: "a" } });
    return { selectedSessionId: sid, workspaces: ws };
  },
};
const electron = { app: { getVersion: () => "1.0.1" }, BrowserWindow: { getAllWindows: () => [{ webContents: {
  executeJavaScript: async (js) => await (new Function("window", "return " + js))({ piApp }) } }] } };
const tools = {};
baueSitzung({ electron: () => electron, belegWarteMs: 10 })({ on: () => {}, registerTool: (d) => { tools[d.name] = d; } });
const aus = [];
for (const [werkzeug, cwd, params] of P) {
  const ctx = { cwd, sessionManager: { getSessionId: () => "chef" }, ui: { notify: () => {} } };
  try {
    const r = await tools[werkzeug].execute("id", params, null, null, ctx);
    aus.push({ ok: true, text: r.content[0].text, details: r.details });
  } catch (e) { aus.push({ ok: false, fehler: String(e.message) }); }
}
console.log(JSON.stringify(aus));
"""


def test_ticket_dach_neue_form(tmp_path):
    """Faengt Verweigern im neuen Ordner und uebersehene Geschwister am anderen Ort, nicht die echte App."""
    ordner = _arbeitsordner(tmp_path / "ext")
    ort = (tmp_path / "ort").resolve()
    alt, neu, papier = ort / "Bau_System.worktrees", ort / "ks-bau", ort / "Bau_System.fremd" / "ks-bau"
    for pfad in (neu / "971", neu / "971" / "unter", alt / "971", papier / "971", alt / "900", neu / "901",
                 alt / "902", neu / "902"):
        pfad.mkdir(parents=True, exist_ok=True)
        (pfad / "Auftrag.md").write_text("Auftrag", encoding="utf-8")
    fern = tmp_path / "woanders" / "903"
    fern.mkdir(parents=True)
    (fern / "Auftrag.md").write_text("Auftrag", encoding="utf-8")
    if os.name == "nt":
        import _winapi
        _winapi.CreateJunction(str(fern), str(neu / "903"))
    else:
        os.symlink(fern, neu / "903", target_is_directory=True)

    def start(cwd, nr):
        return ["ks_sitzung_start", str(cwd), {"ticket": nr, "rolle": "planer", "modell": "mock/a"}]

    def lauf(aufrufe, mit_ort=True):
        env = _umgebung()
        env.pop("KS_SYSTEM_ORT", None)
        if mit_ort:
            env["KS_SYSTEM_ORT"] = str(ort)
        p = subprocess.run(["node", "--input-type=module", "-e", _DACH_SKRIPT, json.dumps(aufrufe)], cwd=ordner,
                           capture_output=True, text=True, encoding="utf-8", timeout=120, env=env,
                           stdin=subprocess.DEVNULL, **verborgen_kwargs())
        assert p.returncode == 0, p.stderr
        return json.loads(p.stdout.strip().splitlines()[-1])

    anderer, eigen, rueck, doppelt, junction, zeigen, fremd = lauf([
        start(neu / "971", 900), start(neu / "971" / "unter", 901), start(alt / "971", 901),
        start(neu / "971", 902), start(neu / "971", 903),
        ["ks_sitzung_zeigen", str(neu / "971"), {}], start(papier / "971", 900)])
    assert anderer["ok"], anderer
    assert Path(anderer["details"]["ordner"]) == alt / "900"
    assert eigen["ok"] and Path(eigen["details"]["ordner"]) == neu / "901", eigen
    assert "schon eine Sitzung" in rueck["fehler"]                    # vom alten Ordner aus am neuen gefunden
    assert not doppelt["ok"] and "beiden Orten" in doppelt["fehler"]
    assert not junction["ok"] and "nicht direkt im Ticket-Dach" in junction["fehler"]
    assert "ticket 900 |" in zeigen["text"] and "ticket 901 |" in zeigen["text"]
    assert not fremd["ok"] and "Ticket-Ordner" in fremd["fehler"]
    ohne, = lauf([start(neu / "971", 900)], mit_ort=False)
    assert not ohne["ok"] and "Ticket-Ordner" in ohne["fehler"]
    # Eigene Basis in einem Ticket-Ordner: der Ordner 901 am neuen Ort gehoert nicht zu ihr.
    probe = alt / "971" / "_runtime" / "probe" / "haupt.worktrees" / "971"
    probe.mkdir(parents=True)
    isoliert, = lauf([start(probe, 901)])
    assert not isoliert["ok"] and str(probe.parent / "901") in isoliert["fehler"], isoliert
    # Kein Ticket-Ordner direkt unter dem alten Dach (Name keine Ziffernfolge): nur das alte Dach zaehlt.
    (alt / "Schaufenster").mkdir()
    nur_alt, = lauf([start(alt / "Schaufenster", 902)])
    assert nur_alt["ok"] and Path(nur_alt["details"]["ordner"]) == alt / "902", nur_alt


# Zugriffsfehler an der Betriebssystem-Grenze von Node: lstat und stat scheitern mit EACCES, existsSync
# meldet dabei wie das echte "fehlt".
_SPERRE = """
import nodeFs from "node:fs";
import { syncBuiltinESMExports } from "node:module";
import nodePath from "node:path";
const gesperrt = nodePath.resolve(process.env.KS_PROBE_SPERRE).toLowerCase();
const trifft = (p) => { const r = nodePath.resolve(String(p)).toLowerCase();
  return r === gesperrt || r.startsWith(gesperrt + nodePath.sep); };
for (const name of ["lstatSync", "statSync"]) {
  const echt = nodeFs[name];
  nodeFs[name] = (p, ...rest) => {
    if (trifft(p)) throw Object.assign(new Error("EACCES: " + p), { code: "EACCES" });
    return echt(p, ...rest);
  };
}
const echtDa = nodeFs.existsSync;
nodeFs.existsSync = (p) => !trifft(p) && echtDa(p);
syncBuiltinESMExports();
"""


@pytest.mark.parametrize("gesperrt_neu", [True, False], ids=["neu-unlesbar", "alt-unlesbar"])
def test_unlesbarer_zweiter_ort_startet_keine_sitzung(tmp_path, gesperrt_neu):
    """Faengt stille Ortswahl bei unlesbarem Ort, nicht die echte App."""
    ordner = _arbeitsordner(tmp_path / "ext")
    ort = (tmp_path / "ort").resolve()
    alt, neu = ort / "Bau_System.worktrees", ort / "ks-bau"
    lesbar, gesperrt = (alt, neu) if gesperrt_neu else (neu, alt)
    for pfad in (alt / "971", lesbar / "900"):
        pfad.mkdir(parents=True, exist_ok=True)
        (pfad / "Auftrag.md").write_text("Auftrag", encoding="utf-8")
    cwd = str(alt / "971") if gesperrt_neu else str(neu / "971")
    Path(cwd).mkdir(parents=True, exist_ok=True)
    aufrufe = [["ks_sitzung_start", cwd, {"ticket": 900, "rolle": "planer", "modell": "mock/a"}],
               ["ks_sitzung_zeigen", cwd, {"ticket": 900}],
               ["ks_sitzung_melden", cwd, {"ticket": 900, "text": "hallo"}]]
    env = dict(_umgebung(), KS_SYSTEM_ORT=str(ort), KS_PROBE_SPERRE=str(gesperrt / "900"))
    p = subprocess.run(["node", "--input-type=module", "-e", _SPERRE + _DACH_SKRIPT, json.dumps(aufrufe)],
                       cwd=ordner, capture_output=True, text=True, encoding="utf-8", timeout=120, env=env,
                       stdin=subprocess.DEVNULL, **verborgen_kwargs())
    assert p.returncode == 0, p.stderr
    for antwort in json.loads(p.stdout.strip().splitlines()[-1]):
        assert not antwort["ok"] and str(gesperrt / "900") in antwort["fehler"], antwort
