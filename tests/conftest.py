"""Pytest-conftest fuer die KS-Backend-Suite.

W-Gen-VidMulti-1 (2026-06-18, Test-Isolations-Heilung):

Wurzel-Ursache eines reihenfolge-abhaengigen Suite-Lecks lag in einem
Collection-Zeit-Seiteneffekt:

  - `tests/test_profile_overrides.py` (Z.26) und `tests/test_slot_params_runtime.py`
    (Z.31) importieren `routes_profile` auf MODUL-Ebene.
  - `routes_profile` ruft beim Import `_bootstrap_active_profile_overrides()`
    (routes_profile.py:253, Top-Level). Der Bootstrap liest das auf der Maschine
    AKTIVE Profil von Disk und BEFUELLT die prozess-weiten, fluechtigen
    Runtime-Slots:
      * model_resolver._GLOBAL_MODEL_OVERRIDES  (Modell-pro-Rolle, W-Set-3/4)
      * slot_params_runtime._TUNED_SLOT_PARAMS   (getunte Referenz-Slot-Werte, W-RT-1)
  - pytest sammelt ALLE Test-Module (auch `-k`-deselektierte), also laeuft dieser
    Bootstrap schon zur COLLECTION-Zeit -- BEVOR der erste Test startet. Der Slot
    traegt danach die lokale Profil-Modellwahl (z.B. specialist:video ->
    claude-sonnet-4-6 statt dem Code-Default gemini-3.1-pro-preview).

Folge: `test_specialist_model_map.py::test_video_resolves_to_gemini` (erwartet den
Code-Default) failt im vollen Suite-Lauf, ist isoliert aber gruen -- ein klassisches
reihenfolge-/umgebungs-abhaengiges Leck. Im echten Server-Start ist der Bootstrap
GEWOLLT (persistierte Modellwahl ueberlebt Neustart); im Test-Prozess macht er die
Suite vom lokalen Entwickler-Profil abhaengig -- das ist die zu heilende Wurzel.

Heilung (kein Test-spezifisches Pflaster, kein skip, kein Verhaltens-Eingriff in
den Produktions-Bootstrap):

  1. Session-Start (autouse, scope=session): den Collection-Zeit-Bootstrap-Artefakt
     EINMAL entfernen -- die prozess-weiten Slots auf ihren Code-Default
     (leer = ROLE_DEFAULTS / _DEFAULT_SLOT_PARAMS greifen) zuruecksetzen. So
     startet der Test-Prozess mit einem DEFINIERTEN Zustand, unabhaengig vom
     lokal aktiven Disk-Profil.
  2. Pro Test (autouse, function): Snapshot vor dem Test, exakte Wiederherstellung
     danach. Tests, die die Slots absichtlich befuellen (test_model_resolver /
     test_profile_overrides / test_slot_params_runtime), bleiben unberuehrt -- ihr
     Vor-Test-Zustand (typisch leer nach Schritt 1) wird identisch wiederhergestellt;
     ein Test, der einen Slot befuellt und NICHT aufraeumt, kann den naechsten Test
     nicht mehr verschmutzen.

Beides zusammen macht die Suite reihenfolge- UND umgebungs-unabhaengig gruen.
"""
from __future__ import annotations

import atexit
import gc
import os
import shutil
import site
import sqlite3
import sys
import tempfile
import warnings
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def _keine_echte_job_zusammenfassung(monkeypatch):
    # W13-C1b E3/E5, Hans 2026-12-29: Tests schreiben nur in eigene Summary-Dateien.
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)


# GL11-E2 Einlass-Bremse: die Tests der Bremse rechnen mit festen 24 Kernen (Haupt-PC-Werte,
# Vorgriffe 70/24 usw.), unabhaengig vom Rechner (CI-Runner 4 vCPU, Razer 12). Das ist ein
# benanntes Festsetzen der Kernzahl, KEIN Hochluegen der Bremse im Betrieb: nur der Test-Prozess
# und seine Kindprozesse (erben die Umgebung) sehen KS_KERNE_GESAMT=24 (scripts/startkoordination.py
# _kerne_lesen). Tests der Rechnerabhaengigkeit (6/8/10/12/24) loeschen die Variable selbst.
# Zuweisung statt setdefault: eine fremde Variable im Aufrufer darf die Erwartungen nicht kippen.
os.environ["KS_KERNE_GESAMT"] = "24"

# #5324 Startbremse je Rechner: die Einlass-Grenze kommt aus config/rechner.json je Rechnername
# (scripts/startkoordination.py _grenze_lesen). Die Bestandstests rechnen mit dem Grundwert 80;
# darum sehen alle Tests (und ihre Kindprozesse) einen neutralen Namen OHNE Eintrag in der Datei,
# unabhaengig vom echten Rechner (hans-mini steht dort auf 90). Tests der Grenze je Rechner setzen
# den Namen selbst. Zuweisung statt setdefault, wie bei KS_KERNE_GESAMT.
os.environ["KS_RECHNER_NAME"] = "test-neutral"

# #5810: KS_PAPIER_ROOT entfernen; Quelle: scripts/wurzeln.py papier_basis
# und graph_starter._STEUER_ENV. Folge: der neu durchgereichte Sitzungs-Papier-Ort
# lenkt die Test-Welten nicht um. Tests mit eigenem Papier-Ort setzen ihn selbst.
# Alle weiteren Orts-Variablen bleiben unveraendert.
# Der Wert wird nur fuer die Erzeugnisse in `pytest_sessionstart` gemerkt (M3).
_PAPIER_ORT_AUFRUFER = os.environ.pop("KS_PAPIER_ROOT", None)
# Wie oben: Worker-Module binden die Werkstatt schon beim Import, eine gesetzte Variable schluege REPO_ROOT.
os.environ.pop("KS_AUFTRAG_ORT", None)

# SYS-FENSTER-01 E3: Fenster-Schutz-Logik in `_fenster_schutz.py`; Import GANZ OBEN, damit die Signatur des
# ORIGINAL-`Popen.__init__` (`ORIG_POPEN_SIG`) vor jedem Patch erfasst ist.
# Geladen ueber den eigenen Ordner (nicht ueber `sys.path`): Kind-Projekte laden diese Datei aus einem anderen
# Ordner (test_testbau_w3b_beispiele), dort liegt `tests/` nicht auf `sys.path`. Der Eintrag in `sys.modules`
# bleibt, damit `import _fenster_schutz` (tests/test_fenster_schutz.py) DASSELBE Modulobjekt trifft.
import importlib.util as _ilu

_FS_NAME = "_fenster_schutz"
if _FS_NAME in sys.modules:
    _fenster_schutz = sys.modules[_FS_NAME]
else:
    _fs_spec = _ilu.spec_from_file_location(_FS_NAME, Path(__file__).resolve().with_name("_fenster_schutz.py"))
    _fenster_schutz = _ilu.module_from_spec(_fs_spec)
    sys.modules[_FS_NAME] = _fenster_schutz
    _fs_spec.loader.exec_module(_fenster_schutz)

# #5982: eigener Ordner wie beim Fenster-Schutz, auch fuer Kind-conftest-Lader.
_OS_NAME = "_orca_sperre"
if _OS_NAME not in sys.modules:
    _os_spec = _ilu.spec_from_file_location(_OS_NAME, Path(__file__).resolve().with_name("_orca_sperre.py"))
    _orca_sperre = _ilu.module_from_spec(_os_spec)
    sys.modules[_OS_NAME] = _orca_sperre
    _os_spec.loader.exec_module(_orca_sperre)
else:
    _orca_sperre = sys.modules[_OS_NAME]


def pytest_configure(config):
    config._ks_orca_sperre, config._ks_orca_abbau = _orca_sperre.einrichten()
    config._ks_orca_sitzungsfunde = []


def pytest_unconfigure(config):
    if hasattr(config, "_ks_orca_abbau"):
        config._ks_orca_abbau()


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_collection_finish(session):
    yield
    session.config._ks_orca_sitzungsfunde.extend(session.config._ks_orca_sperre.pruefen())


@pytest.hookimpl(hookwrapper=True, trylast=True)
def pytest_sessionfinish(session, exitstatus):
    # Innen vor xdist.workerfinished auswerten: der Controller bekommt auch
    # Funde aus Collection und nach dem letzten Test-Abbau jedes Arbeiters.
    yield
    config = session.config
    config._ks_orca_sitzungsfunde.extend(config._ks_orca_sperre.pruefen())
    meldungen = config._ks_orca_sitzungsfunde
    if hasattr(config, "workeroutput"):
        config.workeroutput["ks_orca_sitzungsfunde"] = meldungen
    if meldungen:
        session.exitstatus = pytest.ExitCode.TESTS_FAILED
        if hasattr(config, "workeroutput"):
            config.workeroutput["exitstatus"] = int(session.exitstatus)
        terminal = config.pluginmanager.getplugin("terminalreporter")
        if terminal is not None:
            for meldung in meldungen:
                terminal.write_line(meldung, red=True)


@pytest.hookimpl(optionalhook=True)
def pytest_testnodedown(node, error):
    # xdist setzt workeroutput nur bei workerfinished, nicht bei errordown.
    # Den harten Absturz meldet anschliessend der Controller selbst.
    if hasattr(node, "workeroutput"):
        node.config._ks_orca_sitzungsfunde.extend(
            node.workeroutput.get("ks_orca_sitzungsfunde", []))


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    ergebnis = yield
    if call.when == "teardown":
        # Erst nach ALLEN Fixture-Abbauten pruefen: auch ein dort verschluckter
        # Startversuch gehoert noch zum verursachenden Test, nicht zum naechsten.
        meldungen = item.config._ks_orca_sperre.pruefen()
        eigene = [m for m in meldungen if "Test=" + item.nodeid + " (" in m]
        # Verzoegerte Kind-Eintraege tragen ihren Ursprung schon im Journal.
        # Nicht den zufaellig naechsten Test dafuer verantwortlich machen.
        item.config._ks_orca_sitzungsfunde.extend(m for m in meldungen if m not in eigene)
        if eigene:
            bericht = ergebnis.get_result()
            bericht.outcome = "failed"
            bericht.longrepr = str(bericht.longrepr or "") + "\n" + "\n".join(eigene)


# Repo-Root in sys.path, damit `import model_resolver` etc. die Projekt-Module
# treffen (gespiegelt zu den per-Datei sys.path-Inserts der Tests).
_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))
#: `scripts/` zusaetzlich, damit die Fixturen unten `model_registry` /
#: `pruefer_rotation` treffen — dieselben per-Datei sys.path-Inserts wie in den
#: Test-Modulen, nur einmal zentral.
_SCRIPTS = _REPO_ROOT / "scripts"


# #3236 E9, Runde 13: nur die alten Vertragswelten, NICHT die E9-Tests.
# Explizite Auswahl statt pauschaler Freistellung der gesamten Testsuite.
_E9_ALTWELTEN = {
    "test_pruef_mass_w3", "test_ticket_sitzung_fremd",
    "test_ticket_sitzung_fremd_gehostet", "test_ticket_sitzung_nurpruefen",
    "test_ticketweg_e2", "test_landen_beispiele_tafel_t3177",
    "test_schlank_w3_landen", "test_ticket_sitzung_l5",
    "test_ticket_sitzung_ksbau_probe", "test_wksbau6_b4_landung",
    "test_t2304_w11b_beispiele", "test_testbau_w2_beispiele",
    "test_t2304_w14_beispiele", "test_w_haerte_a_papiere_umzug",
    "test_w_haerte_b_pruef_runden", "test_w_abbau_11_sets",
    "test_w3_kopf_zustand", "test_praxis_probe_projekt_marke",
    "test_fuetterung_verweis_beispiele",
    "test_w5_pruef_kommentar_wege",
}


@pytest.fixture(autouse=True)
def _kontingent_lesen_aus(monkeypatch):
    """Keine echten Orca-Aufrufe, auch nicht aus erbenden Test-Kindprozessen."""
    monkeypatch.setenv("KS_KONTINGENT_LESEN", "aus")


@pytest.fixture(autouse=True)
def _e9_altwelt_eingaben(request):
    """Liefert Audit-Eingaben nur dort, wo ein anderer Vertrag geprueft wird."""
    if request.module.__name__.split(".")[-1] not in _E9_ALTWELTEN:
        yield
        return
    from _e9_testwelt import ticket_vorgabe, gegencheck_vorgabe
    import importlib.machinery
    import types
    import ticket_sitzung
    import gegencheck

    # Eigener Rueckbau: monkeypatch.undo() in Mehrphasen-Tests darf nicht auch
    # ihre Grundwelt entfernen. Beide Importwege (auch nicht registrierte
    # spec_from_file_location-Module) erhalten dieselben Eingaben.
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("KS_E9_TESTWELT", "1")

        def belegen(modul):
            if not isinstance(modul, types.ModuleType):
                return
            datei = getattr(modul, "__file__", None)
            if datei is None:
                return
            if Path(datei).resolve() == _SCRIPTS / "ticket_sitzung.py":
                ticket_vorgabe(modul, patch)
            elif Path(datei).resolve() == _SCRIPTS / "gegencheck.py":
                gegencheck_vorgabe(modul, patch)

        for modul in {ticket_sitzung, gegencheck, *(
                m for m in request.module.__dict__.values() if isinstance(m, types.ModuleType))}:
            belegen(modul)
        laden = importlib.machinery.SourceFileLoader.exec_module

        def mit_eingaben(loader, modul):
            laden(loader, modul)
            belegen(modul)

        patch.setattr(importlib.machinery.SourceFileLoader, "exec_module", mit_eingaben)
        yield


# #5464 N12: Diese Funktions-Tests brauchen Zeitplan-Eingaben, nicht das echte Papier.
_5115_WERKSTATT_MODULE = {
    "test_5115_beispiele", "test_5115_audit_r4", "test_5115_audit_r6",
}


@pytest.fixture(autouse=True)
def _5115_wegwerf_werkstatt(request, tmp_path, monkeypatch):
    """Nur die drei benannten Module lesen einen eigenen, echten JSON-Zeitplan."""
    if request.module.__name__.split(".")[-1] not in _5115_WERKSTATT_MODULE:
        return
    import json
    from _ort_hilfe import _WERKSTATT_KONSTANTEN

    werkstatt = tmp_path / "werkstatt_5115"
    zeitplan = werkstatt / "docs/worker/zeitplan.json"
    zeitplan.parent.mkdir(parents=True)
    # 240 min: bestehende Eingabe wie test_worker_ablage_reparatur::_wegwerf_werkstatt;
    # keine neue Wartezeit. Nur Namen, die Reparatur/Beispiele tatsaechlich lesen.
    zeitplan.write_text(json.dumps({
        "zeitzone": "Europe/Berlin", "lauf_frist_min": 240,
        # Tafel-Schema wie der synthetische Plan in test_5115_audit_r4:
        # 120 min Toleranz, Tages-Soll 05:00, Erneuerung Mo/Mi/Fr 08:00.
        # Nur Eingabedaten fuer Statuszeilen, kein gestarteter Dienst/Wecker.
        "chats": {gruppe: {"ticket": None} for gruppe in ("system", "newsfeed")},
        "toleranz_min": 120, "erneuern": "0 8 * * 1,3,5",
        "routinen": [{"routine": name, "gruppe": "system", "cron": "0 5 * * *",
                      "befehl": "x", "lang": False, "seit": "2026-11-16", "aktiv": True}
                     for name in ("newsfeed", "pakete", "neuerungen", "langfuse-sicherung",
                                  "go-nachpruefung", "langfuse-preise")],
    }), encoding="utf-8")
    # _skript_env erbt os.environ; der abgekoppelte Starter benutzt dagegen
    # clean_child_env. Nur diese Testwelt gibt ihm die harmlose Orts-Naht mit.
    import clean_child_env
    monkeypatch.setenv("REPO_ROOT", str(werkstatt))
    monkeypatch.delenv("KS_AUFTRAG_ORT", raising=False)     # schluege REPO_ROOT
    monkeypatch.setattr(clean_child_env, "_ALLOW_UPPER",
                        clean_child_env._ALLOW_UPPER | {"REPO_ROOT"})
    for modul, konstante in _WERKSTATT_KONSTANTEN:
        if modul in sys.modules:
            # setitem erhaelt auch das Fehlen eines lazy __getattr__-Attributs.
            monkeypatch.setitem(vars(sys.modules[modul]), konstante, werkstatt)


#: Testdateien, die Werkstatt-Daten (`docs/worker/*`) ueber die Werkstatt-Wurzel der Worker-Skripte lesen.
_WERKSTATT_TESTS = ("test_worker_",)


@pytest.fixture(autouse=True)
def _werkstatt_eigener_baum(request, monkeypatch):
    """#3544, 2.5: Werkstatt-Tests pruefen den Baum, in dem sie liegen (`REPO_ROOT` = eigener Baum, vor dem
    Test gesetzt), nicht den Stand des Hauptordners; Tests der Ort-Regel nehmen die Variable per
    `ohne_orte` wieder heraus."""
    if os.path.basename(str(request.node.fspath)).startswith(_WERKSTATT_TESTS):
        sys.path.insert(0, str(_REPO_ROOT / "tests"))
        try:
            import _ort_hilfe
        finally:
            sys.path.remove(str(_REPO_ROOT / "tests"))
        _ort_hilfe.eigener_baum(monkeypatch)
    yield


@pytest.fixture(autouse=True)
def _rot_tor_isoliert(request):
    """#3236: andere Ablauf-Tests pruefen nicht das externe reprocheck-Tor.

    Nur rot_tor_echt laesst die echte Pruefung zu. Beide Konsumenten verwenden
    dieselbe Funktion; eigene Attrappen eines Tests haben danach Vorrang.
    """
    if request.node.get_closest_marker("rot_tor_echt") is not None:
        yield
        return
    # Eigener Rueckbau: monkeypatch.undo() eines Mehrphasen-Tests darf die
    # zentrale Isolation nicht versehentlich entfernen.
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(_SCRIPTS))
        import rot_tor

        patch.setattr(rot_tor, "rot_tor_pruefen",
                      lambda *a, **k: (0, "Rot-Tor: im Test ersetzt"))
        yield


# #5815: Nur diese beiden Tests behaupten den echten Produkt-Pfad; sie schreiben
# nichts. Keine pauschale Modul-Ausnahme, alle Bau-Laeufe bleiben umgelenkt.
_BUILD_ROHAUSGABE_ECHTER_PFAD = {
    "tests/test_build_rohausgabe.py::test_pfad_ist_cwd_unabhaengig_und_gitignore_konform",
    "tests/test_graph_stufe2_e1_bauausgabe.py::test_echter_sicherungspfad_traegt_wirklich_einen_zeitstempel",
}


@pytest.fixture(autouse=True)
def _build_rohausgabe_isoliert(request, tmp_path):
    """Kunst-Berichte bleiben im Test, auch bei erst spaeter geladenem build.py.

    Nur die Pfad-Funktion wird ersetzt, kein Produktcode und keine Schreiblogik.
    Der Unterordner entsteht erst durch sichere_rohausgabe beim Schreiben.
    Grenze: eigenstaendige build.py-Kindprozesse sehen diesen Patch nicht.
    """
    if request.node.nodeid.replace("\\", "/") in _BUILD_ROHAUSGABE_ECHTER_PFAD:
        yield
        return
    import importlib.machinery
    import types

    with pytest.MonkeyPatch.context() as patch:
        def umleiten(modul):
            if not isinstance(modul, types.ModuleType):
                return
            datei = vars(modul).get("__file__")
            if (datei is None or Path(datei).name != "build.py"
                    or Path(datei).resolve() != _SCRIPTS / "build.py"):
                return
            original = modul._rohausgabe_pfad

            def pfad(stempel=None):
                # Original liefert Namen und Stempel unveraendert; kein mkdir.
                # Geschwister-Ort: Tests duerfen ihren eigenen out_dir weiter
                # auf Leerheit pruefen; pytest raeumt beide unter basetemp auf.
                return (tmp_path.with_name(tmp_path.name + "_build_rohausgabe")
                        / "_runtime" / original(stempel).name)

            patch.setattr(modul, "_rohausgabe_pfad", pfad)

        for modul in set(sys.modules.values()) | {
                m for m in request.module.__dict__.values() if isinstance(m, types.ModuleType)}:
            umleiten(modul)
        laden = importlib.machinery.SourceFileLoader.exec_module

        def mit_umleitung(loader, modul):
            laden(loader, modul)
            umleiten(modul)

        patch.setattr(importlib.machinery.SourceFileLoader, "exec_module", mit_umleitung)
        yield


@pytest.fixture
def monkeypatch(_rot_tor_isoliert, _build_rohausgabe_isoliert, _e9_altwelt_eingaben,
                _e3_auftrag_mit_diff_hermetisch, _spuren_umgebung_je_test,
                _isolate_sys_path, _isolate_process_wide_profile_slots,
                _graph_checkpoint_je_test, _papier_ort_repo_vorgabe, monkeypatch):
    """#5385/#5852: `monkeypatch` entsteht NACH jeder eigenen Isolation.

    Warum die Reihenfolge zaehlt: pytest baut in umgekehrter Reihenfolge ab.
    Stand der Aufbau von `monkeypatch` vor der zentralen Isolation (viele
    autouse-Fixtures hier fordern `monkeypatch` an), merkte sich monkeypatch
    beim Ersetzen von `rot_tor_pruefen` die zentrale Attrappe als "alten" Wert
    und schrieb sie beim eigenen Rueckbau zurueck -- nachdem der Kontext von
    `_rot_tor_isoliert` schon das Original wiederhergestellt hatte. Tests mit
    der Marke `rot_tor_echt` sahen dann die Attrappe. Mit dieser Reihenfolge
    baut `monkeypatch` zuerst ab und `_rot_tor_isoliert` stellt danach das
    Original her.

    Dasselbe gilt fuer Audit-Altwelt, hermetischen Auftrag und
    Checkpoint- und Repo-Papier-Vorgabe mit eigenen MonkeyPatch-Kontexten.
    Auch die manuellen Snapshots von Umgebung,
    Suchpfad und Profil-Slots muessen zuletzt abbauen: sonst koennte undo()
    einen vom Test vor seiner Ersetzung veraenderten Wert zurueckschreiben.
    Fixtures, die selbst monkeypatch brauchen, sind keine Vorgaenger (Kreis).
    #5815: dieselbe Rueckbau-Reihenfolge gilt fuer die Bau-Ausgaben-Isolation;
    auch monkeypatch.undo() darf deren Grundwelt nicht vorzeitig entfernen.
    Rueckgabe ist unveraendert das eingebaute Objekt.
    """
    return monkeypatch


@pytest.fixture(autouse=True)
def _halte_tafel_nie_echtes_gh(monkeypatch):
    """T3056: Tafel-Tests muessen gh explizit faelschen.

    CLAUDECODE entfernen: sonst gilt in Claude Code die Tafel und Tests
    koennten echte Tickets lesen/schreiben statt ihre Attrappen zu verwenden.
    Ebenso ORCA_AGENT_SESSION_ID: sonst ruft tafel_gilt echt `orca agent show`.
    """
    if str(_SCRIPTS) not in sys.path:
        sys.path.insert(0, str(_SCRIPTS))
    import halte_tafel

    echt = halte_tafel._gh

    def gesperrt(*args, **kwargs):
        # KS_GH_BIN ist die eine gh-Naht (welle_merge._gh_befehl): ist sie gesetzt,
        # spricht _gh mit der Attrappe des Tests (z. B. fake_gh der Landetests),
        # nie mit dem echten gh. Nur ohne Naht gilt die Sperre.
        if os.environ.get("KS_GH_BIN"):
            return echt(*args, **kwargs)
        return None, "Test-Sperre: kein echtes halte_tafel._gh; Attrappe fehlt"

    monkeypatch.delenv("CLAUDECODE", raising=False)
    # Literal gleich orca_ticket.SESSION_VAR (scripts/orca_ticket.py:1281); kein Import des grossen Moduls.
    monkeypatch.delenv("ORCA_AGENT_SESSION_ID", raising=False)
    monkeypatch.setattr(halte_tafel, "_gh", gesperrt)


# --- #5594 L1a: weder geerbte Helfer-Marken noch die echte Orca-Datenbank ---------------------------------------
# Ein Testlauf startet oft selbst aus einem Helfer; `nachzug._helferlauf` bliebe dann still. Die Datenbank liegt
# unter %APPDATA% (`ereignis.journal_pfad`), Unterprozesse erben die Umleitung. PYTHONUSERBASE haelt dabei die
# Benutzer-Pakete auffindbar, die sonst an APPDATA haengen. Ein Test, der eine Marke oder APPDATA selbst setzt,
# gewinnt.
_APPDATA_TMP = tempfile.mkdtemp(prefix="ks_appdata_test_")
atexit.register(shutil.rmtree, _APPDATA_TMP, ignore_errors=True)
# Leere Datenbank in der Form, die `nachzug._orca_frage` liest: "unbekannt" statt "nicht lesbar". Wer den Ausfall
# prueft, setzt APPDATA selbst.
os.makedirs(os.path.join(_APPDATA_TMP, "orca"))
_leer = sqlite3.connect(os.path.join(_APPDATA_TMP, "orca", "agent-session-domain.db"))
_leer.executescript(
    "CREATE TABLE agent_session_records (session_id TEXT PRIMARY KEY, record_json TEXT, adopted_native_id TEXT);"
    "CREATE TABLE agent_session_past_conversations (session_id TEXT, provider TEXT, native_id TEXT);"
    "PRAGMA user_version = 2;")
_leer.close()
_PYTHONUSERBASE = site.getuserbase()


@pytest.fixture(autouse=True)
def _keine_geerbten_helfer_zeichen(monkeypatch):
    for name in ("KS_OC_SITZUNG_ART", "KS_AGY_PRUEFER", "KS_HAKEN_WERKZEUG", "ORCA_AGENT_SESSION_ID"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("PYTHONUSERBASE", _PYTHONUSERBASE)
    monkeypatch.setenv("APPDATA", _APPDATA_TMP)


@pytest.fixture(autouse=True)
def _isolate_sys_path():
    """Undo per-test search-path leaks from in-process loaders (R4).

    Only sys.path is restored; sys.modules isolation (R4b) is not needed here.
    """
    saved = list(sys.path)
    try:
        yield
    finally:
        sys.path[:] = saved


@pytest.fixture(autouse=True)
def _claude_json_umleiten(tmp_path_factory, monkeypatch):
    """SYS-TRUST-AUTO-01 (E4): frueher schrieb `ticket_sitzung auf|weg` den Vertrauens-Haken in
    `~/.claude.json`; seit E7.11d ist dieser Code archiviert. Die Umleitung bleibt als Wache:
    kein Testlauf darf je die echte Datei beruehren; KS_CLAUDE_JSON zeigt auf eine Wegwerf-Datei in
    tmp_path (vererbt sich an Unterprozesse der Tests)."""
    ziel = tmp_path_factory.mktemp("claude_json") / ".claude.json"   # eigener Ordner: stoert kein tmp_path-Listing
    ziel.write_text('{"projects": {}}', encoding="utf-8")
    monkeypatch.setenv("KS_CLAUDE_JSON", str(ziel))
    yield ziel


# --- W-KONT-5: die Testsuite darf die versionierte Ausfall-Akte NICHT beschreiben ---
# build.py zaehlt seit W-KONT-5 (SYS-KONTINGENT-ROBUST-01) still endende Bau-Laeufe
# automatisch in die Befund-Akte MEMO_Pruefer-Ausfaelle.md ueber befunde.fuege_ausfall.
# Viele cmd_build-Tests (test_build, test_build_rohausgabe, test_w_kont4_integ, die
# Graph-Tests) und der e2e-Subprozess loesen genau diese Automatik aus. Ohne
# Umlenkung landeten Test-Zeilen in der versionierten Datei. Deshalb wird die
# Akten-Ablage SESSION-WEIT auf einen Wegwerf-Ordner mit KOPIEN der echten Akten
# umgelenkt (befunde liest KS_BEFUNDE_DIR beim Import): Lesen/`check` sehen weiter
# gueltige Akten, jeder Schreibzugriff trifft nur die Kopie. Auf Modul-Ebene (nicht
# in einer Fixture), damit die Variable schon vor der Collection-Zeit-Import-Kette
# und fuer alle Subprozesse gesetzt ist.
# Sorte A (T5-E6): die Saat kommt aus eingefrorenen Kopien statt den Live-
# Akten der Befund-Ablage — die Schreib-Umlenkung selbst (KS_BEFUNDE_DIR →
# _BEFUNDE_TMP) ist davon unberuehrt, nur die Quelle der Ausgangs-Kopie
# aendert sich. Herkunft in tests/fixtures/t5e6_doc_kopien/HERKUNFT.md.
# "ARCHIV_Pruefer-Ausfaelle.md" existiert heute (wie zuvor) in keiner der
# beiden Quellen und bleibt deshalb ungekopiert (exists()-Wächter greift).
_BEFUNDE_TMP = Path(tempfile.mkdtemp(prefix="ks_befunde_test_"))
_T5E6_BEFUNDE_FIXTURES = _REPO_ROOT / "tests" / "fixtures" / "t5e6_doc_kopien"
for _akte in ("MEMO_Pruefer-Ausfaelle.md", "MEMO_Bau-Fehlerbilder.md",
              "MEMO_Graph-Betriebsbefunde.md", "MEMO_Ticketweg-Befunde.md",
              "MEMO_Fremdrepo-Befunde.md",
              "ARCHIV_Pruefer-Ausfaelle.md"):
    _quelle = _T5E6_BEFUNDE_FIXTURES / _akte
    if _quelle.exists():
        shutil.copy2(_quelle, _BEFUNDE_TMP / _akte)
os.environ["KS_BEFUNDE_DIR"] = str(_BEFUNDE_TMP)
# W-TESTBAU-RICHTLINIE-1 T1: Abbau am Prozessende (je Prozess, der conftest laedt,
# also auch je xdist-Worker). ignore_errors=True: Windows sperrt Dateien manchmal
# kurz (Virenscanner, Index) — ein Aufraeum-Fehler faerbt keinen Lauf rot.
# Bleibt liegen nur bei hartem Abbruch (os._exit, Kill) — bewusst (Bauplan T1).
atexit.register(shutil.rmtree, _BEFUNDE_TMP, ignore_errors=True)


# --- W-TESTGATE-T6-MON-7: die Testsuite darf den echten Tor-Messordner NICHT
# beschreiben. scripts/tor_metrik.py schreibt (``ks_last_<set>.prom``: Start-Zaehler,
# CPU, RAM) nach $KS_TOR_TEXTFILE_DIR; steht die Variable systemweit (User) auf
# C:\prometheus\textfile, landeten Schein-Starts der Tests dort und
# verfaelschten die Last-Statistik aller Sets. Deshalb UNBEDINGT ueberschreiben
# (nicht setdefault — der echte Wert ist ja gesetzt). Gleiche Modul-Eben-
# Umlenkung wie oben, Subprozesse erben sie; ein Test, der die Naht selbst
# setzt (monkeypatch.setenv/delenv), gewinnt weiterhin.
_TOR_TEXTFILE_TMP = Path(tempfile.mkdtemp(prefix="ks_tor_textfile_test_"))
os.environ["KS_TOR_TEXTFILE_DIR"] = str(_TOR_TEXTFILE_TMP)
atexit.register(shutil.rmtree, _TOR_TEXTFILE_TMP, ignore_errors=True)  # T1, wie oben
# GL-18 (SYS-PCLAST-01): Tests, die main() eines angeschlossenen Werkzeugs aufrufen,
# duerfen den Pytest-Prozess nicht unwiderruflich in ein Job Object setzen und die
# Marke KS_CPU_JOB nicht in die Test-Umgebung schreiben. UNBEDINGT (nicht setdefault);
# die Tests von tests/test_pclast_gl18.py schalten die Messung im Kind selbst ein.
os.environ["KS_CPU_MESSUNG"] = "aus"


# --- SYS-PCLAST-01 W7 E3 (#1670): die Testsuite darf den echten Einlass-Ordner
# NICHT beschreiben. Seit die schweren Startstellen scripts/startkoordination.py
# anfragen, wuerden Tests, die cmd_run/cmd_build/cmd_check/_tests_laufen/test_node
# echt fahren, Nummern-Dateien und Ereignis-Zeilen nach
# C:\ProgramData\ks_startkoordination schreiben und die Statistik verfaelschen.
# Unbedingt ueberschreiben (Muster KS_TOR_TEXTFILE_DIR, nicht setdefault); Subprozesse
# erben es, ein Test mit eigener monkeypatch-Naht gewinnt weiterhin.
_START_DIR_TMP = Path(tempfile.mkdtemp(prefix="ks_start_test_"))
os.environ["KS_START_DIR"] = str(_START_DIR_TMP)
atexit.register(shutil.rmtree, _START_DIR_TMP, ignore_errors=True)  # T1, wie oben
# KS_START_KOORDINATION=aus (Quelle: Landen-Testlauf #1670, test_build_c5_beispiele.py: der Einlass
# fragte Prometheus 127.0.0.1:9090 an, der Test verbietet Netz). Folge: die Suite fragt weder
# Prometheus noch den Einlass; Tests der Koordination heben es mit monkeypatch.delenv auf.
os.environ["KS_START_KOORDINATION"] = "aus"


# --- W-ZIELFADEN-W3H-FEST E2 (Test-Naht): der Abschluss-Schritt HOLDOUT-PROBE
# startet sonst echte Modelle (Fall-Schreiber, Ausfuehrer, Bestaetiger). Mit
# KS_HOLDOUT_PROBE=aus meldet scripts/holdout_probe.fuehre_probe nur
# "nicht anwendbar · Test-Naht" — ohne Modell, Kopie oder Datei. Damit fahren
# die 18 Testdateien mit cmd_abschluss kein Modell. Unbedingt gesetzt (Muster
# KS_TOR_TEXTFILE_DIR, nicht setdefault): ein systemweiter anderer Wert darf
# die Suite nicht an echte Modelle haengen. Subprozesse erben sie; Probe-Tests
# heben sie mit monkeypatch.delenv auf.
os.environ["KS_HOLDOUT_PROBE"] = "aus"


TRACE_SCHALTER = (
    "LANGSMITH_TRACING", "LANGCHAIN_TRACING",
    "LANGSMITH_TRACING_V2", "LANGCHAIN_TRACING_V2",
)
"""Alle Umgebungs-Schalter, die LangSmith/LangGraph auf "mitschreiben" stellen.

Wert: vier Namen · Quelle: **am installierten SDK abgelesen**, nicht geraten —
`langsmith.utils.get_env_var` sucht die Kurznamen `TRACING` und `TRACING_V2` in
den Namensraeumen `("LANGSMITH", "LANGCHAIN")`; das Kreuzprodukt sind genau diese
vier. Konsequenz, wenn einer fehlte: die Testsitzung schriebe weiter mit.

NICHT entfernt wird `LANGSMITH_API_KEY` — ohne Trace-Schalter ist er wirkungslos,
und ein Test darf ihn legitim brauchen (Aufraeum-Skripte, Abnahme-Proben)."""

KS_SPUREN_SCHALTER = "KS_SPUREN_AN"
"""Der neutrale Mitschrift-Schalter der eigenen Huelle (W-LANGFUSE-UMSTIEG-1 E6a).

Wert: "KS_SPUREN_AN" · Quelle: `cli_adapter.TRACE_SCHALTER_VAR` (das Tor, das
Huelle, Urteil-Anhaengen und Wellen-Werte liest) · Konsequenz: ohne den Riegel
schriebe die Testsitzung mit, sobald Hans den Schalter in seiner
Benutzer-Umgebung gesetzt hat. Er wird deshalb wie die vier SDK-Namen entfernt
und am Ende zurückgestellt."""

LANGFUSE_SCHALTER = ("LANGFUSE_TRACING_ENABLED", "false")
"""Langfuse-Riegel (Board-Bitte, W-LANGFUSE-GRAPH-1-TEIL2 E8).

Wert: `LANGFUSE_TRACING_ENABLED=false` · Quelle: am installierten SDK (5.0.2)
abgelesen — `langfuse/_client/client.py:348-351` liest beim Bau des Clients
`os.environ.get("LANGFUSE_TRACING_ENABLED", "true").lower() != "false"`; Standard
ist also "an", sobald der Client Schluessel hat. Anders als bei LangSmith wird der
Schalter deshalb **gesetzt**, nicht entfernt. · Konsequenz: ohne ihn schrieben
Graph-Tests ins Produktiv-Langfuse (781 Test-Spuren gemessen). Subprozesse erben
den Wert ueber `os.environ`; ein Test, der Langfuse pruefen will, setzt ihn mit
`monkeypatch.setenv` selbst um."""


@pytest.fixture(scope="session", autouse=True)
def _kein_langsmith_trace_aus_der_testsuite():
    """Die Testsitzung schreibt NICHT in das echte Trace-Konto (SYS-SICHTBARKEIT-01).

    **Belegter Anlass** (2026-08-06, Folgepunkt aus `W-S1A-1-TRACE`): Nach dem Bau
    der Trace-Huelle standen `fake/x` und `dummy/modell` als *echte* Eintraege im
    Projekt `ks-bau` — erzeugt von `test_cli_adapter.py` und `test_build.py`. Die
    Graph-Tests schreiben ueber `StateGraph` ohnehin direkt mit (86+ Wurzel-Laeufe
    an einem Vormittag gemessen).

    **Zwei Schaeden.** Der gemeinsame Gratis-Rahmen wird von Attrappen verbraucht;
    und — schwerer — Stufe S4 soll aus diesen Laeufen ableiten, welches Modell
    wofuer taugt. Ein `fake/x`-Lauf in dieser Grundlage ist keine Messung, sondern
    Rauschen.

    **Kein Widerspruch zu Hans' Entscheid "laufen lassen" (Konzept §8 Frage 7):**
    der galt dem Betrieb. Hier faellt nur weg, was ohnehin keine echten Daten
    liefert — genau das "spaeter beschneiden", das der Entscheid vorsah.

    Ein Test, der die Huelle pruefen will, setzt den Schalter selbst und legt eine
    Attrappe an die Stelle des SDK (`test_cli_adapter_trace.py`) — der bleibt
    unberuehrt, weil er gar nicht nach aussen spricht.

    **Geprueffte Grenze** (Audit-Befund B2): Der Riegel wirkt ueber die
    Umgebungs-Schalter. **Programmatische** Opt-ins des SDK — `@traceable(
    enabled=True)`, `tracing_context(enabled=True)`, `langsmith.configure(
    tracing_enabled=True)` — umgeht er bewusst NICHT; wer sie schreibt, will
    ausdruecklich tracen. Heute nutzt sie kein Test (repo-weit gegruept). Wuerde
    ein kuenftiger Test sie nutzen, schriebe er ins echte Konto — dann gehoert
    dort eine Attrappe hin, nicht eine Erweiterung dieses Riegels.
    """
    vorher = {name: os.environ.pop(name, None)
              for name in TRACE_SCHALTER + (KS_SPUREN_SCHALTER,)}
    # Langfuse: Wert SETZEN (Standard des SDK ist "an"); Rueckbau am Ende (H4).
    lf_name, lf_wert = LANGFUSE_SCHALTER
    lf_vorher = os.environ.get(lf_name)
    os.environ[lf_name] = lf_wert
    # `langsmith.utils.get_env_var` ist `lru_cache`-gepuffert: haette ein
    # Modul-Import den Schalter schon gelesen, bliebe der alte Wert gueltig.
    # Gefangen und lazy — die Suite muss auch ohne installiertes SDK laufen.
    try:
        from langsmith import utils as _ls_utils
        _ls_utils.get_env_var.cache_clear()
    except Exception:
        pass
    try:
        yield
    finally:
        for name, wert in vorher.items():
            if wert is not None:
                os.environ[name] = wert
        if lf_vorher is None:
            os.environ.pop(lf_name, None)
        else:
            os.environ[lf_name] = lf_vorher
        try:
            from langsmith import utils as _ls_utils
            _ls_utils.get_env_var.cache_clear()
        except Exception:
            pass


@pytest.fixture(autouse=True)
def _spuren_umgebung_je_test():
    """Direkte Spuren-Aenderungen eines Tests duerfen keinen Folgetest erreichen.

    Eigener Rueckbau ohne monkeypatch: dessen undo() in Mehrphasen-Tests darf
    die Isolation nicht vorzeitig aufheben. Ausdrueckliche Aufrufer-Werte
    bleiben waehrend des Tests unangetastet.
    """
    namen = TRACE_SCHALTER + (
        "LANGSMITH_TRACING_MODE",
        "OTEL_EXPORTER_OTLP_ENDPOINT",
        "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT",
    )
    vorher = {name: os.environ.get(name) for name in namen}
    try:
        yield
    finally:
        for name, wert in vorher.items():
            if wert is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = wert
        # Bereits gelesene SDK-Schalter duerfen den Rueckbau nicht ueberleben.
        # Kein zusaetzlicher Import: auch Tests ohne SDK bleiben unabhaengig.
        try:
            _ls_utils = sys.modules.get("langsmith.utils")
            if _ls_utils is not None:
                _ls_utils.get_env_var.cache_clear()
        except Exception:
            pass


#: Die Kandidaten-Liste, die der Testsuite als "Zugangsliste beider Werkzeuge"
#: vorgesetzt wird (W5/S5.1). Wert + Quelle + Konsequenz:
#:   * WERT: drei zur Pruefung freigegebene Kandidaten aus drei Herstellerfamilien —
#:     mehr braucht kein Test, und weniger koennte nicht fuer jeden Native-Key
#:     ein fremdes Paar bilden.
#:   * QUELLE: Modell-Kategorien-v0, Tabelle A/B (GPT-6.1 Sol,
#:     DeepSeek V4.1 Flash, Claude Opus 5.5).
#:   * KONSEQUENZ: die Suite prueft die AUSWAHL-MECHANIK, nicht den Inhalt der
#:     echten Zugangsliste. Ein Test, der die echte Liste braucht, hebt die
#:     Fixture per `monkeypatch` selbst wieder auf.
W5_TEST_KANDIDATEN = (
    {"cli": "opencode", "model": "openai/gpt-6.1-sol", "hersteller": "openai",
     "quelle": "test-fixture"},
    {"cli": "opencode", "model": "opencode-go/deepseek-v4.1-flash", "hersteller": "deepseek",
     "quelle": "test-fixture"},
    {"cli": "claude", "model": "claude-sonnet-5-6", "hersteller": "anthropic",
     "quelle": "test-fixture"},
)


@pytest.fixture(autouse=True)
def _isolate_pruefer_auswahl(tmp_path, monkeypatch):
    """Die Pruefer-Wahl des Gegenchecks laeuft im Test hermetisch (W5).

    ZWEI Lecks, beide mit dem Bau von W5 entstanden und hier an der Wurzel
    geschlossen — nicht per skip und ohne Eingriff ins Produktionsverhalten:

      1. REIHUM-VERMERK: `pruefer_rotation` schreibt den "zuletzt gezogen"-Stand
         bewusst MASCHINENWEIT (das Anbieter-Kontingent ist maschinenweit, nicht
         pro Arbeitsbaum). Ein Testlauf wuerde damit den Vermerk des ECHTEN
         Betriebs beschreiben — und, schlimmer, waere selbst reihenfolge-
         abhaengig: der zweite `cmd_check` derselben Sitzung zoege andere Pruefer
         als der erste. Die Fixture legt den Vermerk je Test in ein frisches
         tmp-Verzeichnis (dieselbe Naht, die der Betrieb ueber
         `KS_PRUEFER_ROTATION` hat).
      2. ZUGANGSLISTE: `model_registry.alle_kandidaten` fragt die echte
         OpenCode-Zugangsliste ab. Was dort steht, aendert sich mit dem Konto —
         eine Testzusicherung darf davon nicht abhaengen.

    Beides zusammen macht die abgeleitete Auswahl im Test deterministisch.
    """
    if str(_SCRIPTS) not in sys.path:
        sys.path.insert(0, str(_SCRIPTS))
    try:
        import model_registry
        import pruefer_rotation
    except Exception:
        # Die Suite muss auch dort laufen, wo diese Module gar nicht gebraucht
        # werden — ohne sie gibt es auch kein Leck zu schliessen.
        yield
        return
    monkeypatch.setenv(pruefer_rotation.SPEICHER_ENV,
                       str(tmp_path / "pruefer_rotation.json"))
    monkeypatch.setattr(model_registry, "alle_kandidaten",
                        lambda *a, **k: [dict(e) for e in W5_TEST_KANDIDATEN])
    # 3. SPERR-ZUSTAND (#575): ob eine CLI auf DIESEM Rechner bewusst gesperrt ist
    #    (`opencode.cmd.gesperrt-575` im echten PATH), darf keine Pruefer-Wahl im Test
    #    kippen. Seit #3839 gibt es EINE Quelle: `model_registry._gesperrt_grund`;
    #    `adapter_smoke` und `gegencheck` greifen per Modulzugriff darauf zu (kein
    #    `from ... import`), deshalb genuegt dieser eine Patch fuer alle Stellen.
    #    Tests der Sperr-Erkennung setzen die echte Funktion selbst zurueck (sie
    #    halten sie zur Import-Zeit fest).
    #    `raising=False`: auf dem Vor-#3839-Stand liegt die Quelle noch in
    #    `adapter_smoke`; der Patch legt sie dann neu an, statt zu scheitern.
    monkeypatch.setattr(model_registry, "_gesperrt_grund", lambda name: None,
                        raising=False)
    yield


def _clear_process_wide_profile_slots():
    """Setzt beide prozess-weiten Profil-Runtime-Slots auf den Code-Default (leer).

    In-place-clear (nicht Neuzuweisung), damit alle gebundenen Modul-Attribut-
    Referenzen gueltig bleiben -- beide Slots werden ueberall ueber das
    Modul-Attribut gelesen, also ist in-place korrekt + ausreichend.
    """
    try:
        import model_resolver
        import slot_params_runtime
    except ImportError:  # Bau-Ausduennung: App-Slot-Module entfernt - hier gibt es keine App-Slot-Tests
        return
    model_resolver._GLOBAL_MODEL_OVERRIDES.clear()
    slot_params_runtime._TUNED_SLOT_PARAMS.clear()


@pytest.fixture(scope="session", autouse=True)
def _reset_profile_slots_at_session_start():
    """Entfernt den Collection-Zeit-Bootstrap-Artefakt EINMAL beim Session-Start.

    Ohne diesen Reset traegt der Slot bereits beim allerersten Test die lokale
    Profil-Modellwahl (siehe Modul-Docstring). Der Reset stellt den Code-Default
    her, sodass Tests nicht vom Disk-Profil der Maschine abhaengen.
    """
    _clear_process_wide_profile_slots()
    yield


@pytest.fixture(autouse=True)
def _isolate_process_wide_profile_slots():
    """Snapshot/Restore der prozess-weiten Profil-Runtime-Slots um jeden Test.

    Verhindert, dass ein Test, der die Slots befuellt (Bootstrap-Reimport,
    set_global_override etc.), den naechsten Test verschmutzt -- reihenfolge-
    unabhaengig.

    Lazy-Import in der Fixture (nicht Top-Level): die Module ziehen beim Import
    Backend-Abhaengigkeiten; ein Top-Level-Import im conftest wuerde sie fuer die
    GANZE Suite erzwingen. Sobald ein Test sie braucht, sind sie ohnehin
    importiert -- der Import hier ist dann nur ein Cache-Hit.
    """
    try:
        import model_resolver
        import slot_params_runtime
    except ImportError:  # Bau-Ausduennung: App-Slot-Module entfernt - hier gibt es keine App-Slot-Tests
        # Ohne Module gibt es nichts zu snapshotten/restaurieren.
        yield
        return

    overrides_before = dict(model_resolver._GLOBAL_MODEL_OVERRIDES)
    slot_params_before = {k: dict(v) for k, v in slot_params_runtime._TUNED_SLOT_PARAMS.items()}
    try:
        yield
    finally:
        # Exakte Wiederherstellung in-place (Begruendung siehe
        # _clear_process_wide_profile_slots).
        model_resolver._GLOBAL_MODEL_OVERRIDES.clear()
        model_resolver._GLOBAL_MODEL_OVERRIDES.update(overrides_before)
        slot_params_runtime._TUNED_SLOT_PARAMS.clear()
        slot_params_runtime._TUNED_SLOT_PARAMS.update(slot_params_before)


# --- SYS-TESTBAU-01 W3 E3: Git-Welt-Vorlage einmal je Test-Prozess -------------
# Nicht autouse. Hier statt in tests/test_schlank_w2_landung.py, weil die drei
# Familien-Dateien (test_schlank_w2_landung, _w2b, _w2c) EINE Fixture-Definition
# teilen muessen: eine
# in jede Datei importierte session-Fixture waere je Datei eine eigene
# Definition und baute die Vorlage je Datei neu (Beispiel 7). Bau-Logik und
# Kopierweg: tests/test_schlank_w2_landung.py (`vorlage_bauen`, `WeltVorlage`).
# Ort: unter dem pytest-Basisordner (tmp_path_factory; unter xdist je Worker),
# Aufraeumen wie jeder Basisordner durch pytest.

@pytest.fixture(scope="session")
def welt_vorlage(tmp_path_factory):
    import test_schlank_w2_landung as w2

    # H6: die autouse-Sperre `_git_nie_interaktiv` (function-Scope) greift beim
    # Bau in dieser session-Fixture noch nicht -> dieselben Variablen hier fuer
    # die Dauer des Baus (alle Git-Kinder des Baus erben sie), danach Rueckbau.
    with pytest.MonkeyPatch.context() as mp:
        for name, sperr_wert in GIT_NIE_INTERAKTIV.items():
            mp.setenv(name, sperr_wert)
        return w2.vorlage_bauen(tmp_path_factory.mktemp("welt_vorlage"))


# --- SYS-TESTBAU-01 E5: Git (und jedes andere Kind) im Test nie interaktiv ----
# Anlass (Bauplan SYS-TESTBAU-01, IST/E5, Richtlinien-Entwurf H6): der Helfer
# git() in tests/test_schlank_w3_beispiele.py erbte keinen GIT_EDITOR;
# `git rebase --continue` (tests/test_schlank_w3_landen.py:189, :236) startete
# vim ohne Fenster und Tastatur, der Test hing 2026-10-23 03:16 bis >= 05:09.
# Werte (Git-Doku-Variablen; `true` bestaetigt die vorgeschlagene Nachricht,
# Nachstellung 2026-10-23: mit GIT_EDITOR=true gruen in 19 s):
#   GIT_EDITOR / GIT_SEQUENCE_EDITOR / EDITOR = true  -> kein Editor
#   GIT_TERMINAL_PROMPT = 0                           -> keine Passwort-Abfrage
#   GIT_PAGER = cat                                   -> kein Seiten-Anzeiger
# Folge: jeder Kindprozess mit `dict(os.environ, ...)` oder geerbter Umgebung
# erbt die Sperre; function-Scope ueber `monkeypatch`, Rueckbau je Test.
# Grenze: Kinder mit eigener, ersetzter Umgebung (ohne os.environ, oder mit
# entfernten GIT_*-Namen) erben nichts — dort bleibt nur die Zeitgrenze des
# Helfers, und die faengt auf Windows keinen haengenden Enkel (Editor) ab
# (GIT_ZEITGRENZE_S in tests/test_schlank_w3_beispiele.py). Kein Test erwartet einen echten Editor/Pager (Suche
# tests/ + scripts/ 2026-10-23). Reissleine: braucht ein Test einen echten
# Editor, setzt er die Variable selbst per `monkeypatch.delenv` mit Begruendung
# zurueck — die Fixture wird nicht entschaerft.
GIT_NIE_INTERAKTIV = {
    "GIT_EDITOR": "true",
    "GIT_SEQUENCE_EDITOR": "true",
    "EDITOR": "true",
    "GIT_TERMINAL_PROMPT": "0",
    "GIT_PAGER": "cat",
}


@pytest.fixture(autouse=True)
def _git_nie_interaktiv(monkeypatch):
    """Setzt `GIT_NIE_INTERAKTIV` fuer jeden Test (E5a)."""
    for name, wert in GIT_NIE_INTERAKTIV.items():
        monkeypatch.setenv(name, wert)


_GRAPH_TESTDATEIEN = {}


@pytest.fixture(autouse=True)
def _papier_ort_repo_vorgabe(request):
    # #6346: Graph-Repo-Papier wie in der Warteschlange, ohne Git bei run-Fakes.
    # Andere Testdateien und fremde Ordner suchen ihr Papier weiterhin echt.
    import types

    def nennt_graph(modul):
        datei = vars(modul).get("__file__")
        if datei is None:
            return False
        if datei not in _GRAPH_TESTDATEIEN:
            _GRAPH_TESTDATEIEN[datei] = (
                "graph_prototype_w_graph2" in Path(datei).read_text(encoding="utf-8"))
        return _GRAPH_TESTDATEIEN[datei]

    betroffen = nennt_graph(request.module)
    if not betroffen:
        for wert in request.module.__dict__.values():
            modul = (wert if isinstance(wert, types.ModuleType)
                     else sys.modules.get(getattr(wert, "__module__", None)))
            if (isinstance(modul, types.ModuleType)
                    and modul.__name__.split(".")[-1].startswith("test_")
                    and nennt_graph(modul)):
                betroffen = True
                break
    if not betroffen:
        yield
        return

    def vergleich(pfad):
        return os.path.normcase(os.path.realpath(str(pfad).replace("\\", "/")))

    repo = vergleich(_REPO_ROOT)
    quelle = vergleich(_SCRIPTS / "wurzeln.py")

    def vorgabe(echt):
        def papier(workspace_root, *args, **kwargs):
            if vergleich(workspace_root) == repo:
                return None
            return echt(workspace_root, *args, **kwargs)
        return papier

    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(_SCRIPTS))
        import wurzeln

        module = {m for m in sys.modules.values() if isinstance(m, types.ModuleType)}
        # regeln_index laedt pfadgenaue Kopien unter demselben sys.modules-Key;
        # beide Besitzer behalten trotzdem ihre eigene wurzeln-Referenz.
        for name in ("regeln_index", "scripts.regeln_index"):
            if name in sys.modules:
                module.add(sys.modules[name].wurzeln)
        for modul in module | {wurzeln}:
            datei = vars(modul).get("__file__")
            if (datei is not None and Path(datei).name == "graph_prototype_w_graph2.py"
                    and vergleich(datei) == vergleich(_SCRIPTS / "graph_prototype_w_graph2.py")):
                patch.setattr(modul, "_PLAN_WURZEL_CACHE", {})
            if (datei is None or Path(datei).name != "wurzeln.py"
                    or vergleich(datei) != quelle):
                continue
            patch.setattr(modul, "ticket_papier_ordner", vorgabe(modul.ticket_papier_ordner))
        yield


# --- SYS-GRAPH-PFLEGE-01 E3: hermetischer Pruef-Auftrag --------------------
# `pruefen_node` haengt den Diff jetzt in JEDER Audit-Runde an und liest dafuer
# Auftrag und git. Alt-Tests nutzen Scheinnamen (`prompt.md`) ohne Datei; sie
# pruefen Pruefer-Auswertung, nicht den Diff-Anhang. Wert: Fake nur fuer das
# Modul `graph_prototype_w_graph2`, nur wenn es schon importiert ist. Quelle:
# Pruefer-Befund Runde 1 (28 rote Alt-Tests). Folge: der echte Diff-/Prompt-
# Pfad wird in den `test_fk2_*`-Tests und in
# tests/test_graph_pflege01_e3_beispiele.py ohne Fake geprueft (dort aus).
_E3_OHNE_FAKE_MODULE = ("test_graph_pflege01_e3_beispiele",
                        "test_auftrag_mit_rueckverfolgung_3646",
                        "test_pruef_unterlagen")


@pytest.fixture(autouse=True)
def _e3_auftrag_mit_diff_hermetisch(request, tmp_path_factory):
    if (request.node.name.startswith("test_fk2_")
            or request.module.__name__.split(".")[-1] in _E3_OHNE_FAKE_MODULE):
        yield
        return
    gp = sys.modules.get("graph_prototype_w_graph2")
    if gp is None or not hasattr(gp, "_auftrag_mit_diff"):
        yield
        return

    # EIN stabiler Pfad je Test: Tests vergleichen argv-Listen byte-genau.
    pfad = tmp_path_factory.mktemp("auftrag") / "pruef_auftrag.md"
    pfad.write_text("AUFTRAG (Test-Ersatz)\n", encoding="utf-8")

    def fake(prompt_file, wurzel, beispiele_text="", rueckverfolgung_text="",
             bau_bericht=""):
        # pruefen_node loescht die Temp-Datei nach dem Lauf: neu anlegen.
        pfad.write_text("AUFTRAG (Test-Ersatz)\n", encoding="utf-8")
        return str(pfad)

    # #3236: Mehrphasen-Tests rufen monkeypatch.undo(); ihre Grundwelt bleibt
    # dennoch bis zum Testende hermetisch (wie beim vorhandenen Rot-Tor).
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(gp, "_auftrag_mit_diff", fake)
        # #6303: derselbe hermetische Unterlagen-Ersatz umfasst den neuen
        # Einlass; echte Bericht-/Diff-Suche wird gezielt separat getestet.
        patch.setattr(gp, "_bau_bericht_pruefen", lambda *a: ("", None))
        patch.setattr(gp, "e3_beispiele_block", lambda state: "")
        yield


# --- #5852: Checkpoint-Vorgabe je Test statt je Repository -----------------
_RMTREE = shutil.rmtree  # Original binden, bevor Tests shutil.rmtree ersetzen.


@pytest.fixture(autouse=True)
def _graph_checkpoint_je_test():
    """Wie #3639: eigene Checkpoint-Vorgabe je Test und pytest-Prozess.

    Nur das bereits geladene Standardmodul wird umgelenkt; eigene Vorgaben
    bleiben erhalten. Ein eigener Kontext ueberlebt monkeypatch.undo() im
    Test und stellt nach dessen Patch-Rueckbau den produktiven Wert wieder her.
    Wer den Graphen erst im Testkoerper oder als eigene Kopie laedt, setzt
    seinen Speicher selbst.
    Grenze: Bleibt eine offene Verbindung ueber das Testende hinaus
    referenziert, haelt Windows ihren Ordner fest; geloescht wird er dann
    fruehestens am Prozessende, sonst bleibt er unter _runtime/_pytest
    liegen. Die Trennung beruehrt das nicht: Jeder Test hat seinen Ordner.
    """
    gp = sys.modules.get("graph_prototype_w_graph2")
    if (gp is None or gp.CHECKPOINT_DB_VORGABE != gp._wurzeln.runtime_pfad(
            gp.REPO_ROOT, "graph_checkpoints.sqlite")):
        yield
        return

    basis = Path(gp.REPO_ROOT) / "_runtime" / "_pytest"
    basis.mkdir(parents=True, exist_ok=True)
    ordner = Path(tempfile.mkdtemp(prefix="checkpoint-", dir=basis))
    try:
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(gp, "CHECKPOINT_DB_VORGABE",
                          ordner / "graph_checkpoints.sqlite")
            yield
    finally:
        # SQLite -wal/-shm mitnehmen; Windows haelt offene Verbindungen fest.
        _RMTREE(ordner, ignore_errors=True)
        if ordner.exists():
            # Nur bei blockiertem Loeschen: Referenz-Kreise samt SQLite freigeben.
            gc.collect()
            _RMTREE(ordner, ignore_errors=True)
            if ordner.exists():
                atexit.register(_RMTREE, ordner, ignore_errors=True)


# --- SYS-TESTBAU-01 T3-1: Temp-Reste nicht liegen lassen (nicht autouse) ------
# Anlass (Bauplan SYS-TESTBAU-01, Karte T3): Tests mit `tempfile.mkdtemp(...)`
# ohne `dir=` liessen ihre Ordner im Temp-Wurzelordner liegen (Git-Objekte
# schreibgeschuetzt, `shutil.rmtree` scheitert still auf Windows).
# Wert: `tempfile.tempdir` zeigt waehrend des Tests auf `tmp_path` (Quelle:
# Python-Doku `tempfile.tempdir`); danach wird der alte Wert wiederhergestellt.
# Folge: pytest raeumt `tmp_path` nach seiner Standard-Aufbewahrung (die letzten
# 3 Sitzungsordner, `tmp_path_retention_count`), also bleibt je Datei hoechstens
# das, was pytest selbst haelt. Grenze: wirkt nur auf `mkdtemp` ohne eigenes
# `dir=` im Test-Prozess, nicht auf Kindprozesse. Einschalten je Datei mit
# `pytestmark = pytest.mark.usefixtures("temp_aufgeraeumt")`.
@pytest.fixture
def temp_aufgeraeumt(tmp_path):
    """Lenkt `tempfile.tempdir` waehrend des Tests unter `tmp_path` um."""
    alt = tempfile.tempdir
    tempfile.tempdir = str(tmp_path)
    try:
        yield tmp_path
    finally:
        tempfile.tempdir = alt


# --- W-SCHLANK-W3B-E3b5b-1: Quarantaene-Liste -> xfail(strict=False) ----------
# Anlass: Hans 2026-10-25 — ein wackelnder Test ("auf demselben Stand einmal rot,
# beim Neustart gruen") geht ohne Rueckfrage in die eine Quarantaene-Liste
# (`scripts/testgate_ausnahmen.txt`, Test-Zeile `pfad::testname | Grund | wieder
# rein, wenn | zustaendig | bis JJJJ-MM-TT`), laeuft weiter mit, blockiert aber bis
# zur Frist nicht; nach der Frist zaehlt er wieder voll (C2).
#
# Warum HIER und nicht im Job: `tests/conftest.py` laedt pytest in JEDEM Lauf, der
# die Repo-Tests sammelt — lokal, im Schnell-Lauf "leicht" und auf GitHub
# (Auswahl aus `scripts/testgate_klassen.py auswahl`, W-TESTGATE-KLASSEN-1). Damit gilt an allen Orten DIESELBE Liste
# (Beispiel 9); es gibt keinen zweiten Eintrag in `testgate.LEICHT_AUSSCHLUSS`.
#
# Wert + Quelle + Konsequenz:
#   * Marker `xfail(strict=False)` — Quelle: pytest-Doku "How to use skip and
#     xfail" ("Both XFAIL and XPASS don't fail the test suite by default").
#     Konsequenz: ein Fehlschlag blockiert nicht (XFAIL), ein gruener Quarantaene-
#     Test bleibt gruen (XPASS); beide stehen mit `-ra` in der Zusammenfassung.
#   * Frist `bis >= heute` — Quelle: Hans 2026-10-25 (Bei Dir Nr. 2, C2; 7 Tage).
#     Konsequenz: der Randtag selbst ist noch Quarantaene; ab dem Folgetag zaehlt
#     der Test wieder voll (rot = roter Lauf).
#   * "heute" = `datetime.date.today()` des laufenden Prozesses (Systemuhr).
#     Konsequenz: ein Rechner in einer Zeitzone oestlich von hier sieht den
#     Fristwechsel bis zu einen Tag frueher — der Runner ist derselbe PC.
#   * Listen-Kennungen werden mit `\` -> `/` normalisiert — der gemeinsame Parser
#     (`_zeilen` in `scripts/testgate_klassen.py`) tut das fuer jede Listen-Zeile,
#     und der Hook bringt beim Abgleich die Schluessel noch einmal auf dieselbe
#     Form; `item.nodeid` traegt unter Windows ohnehin `/`. Pruefung ist exakt
#     (auch `[...]`-Parameter-IDs muessen vollstaendig dastehen) — keine stille
#     Teil-Treffer-Regel.
#
# Grenzen (im Bau-Bericht genannt, kein stiller Fallback):
#   * Eine Test-Zeile, deren Kennung keinen gesammelten Test trifft (Tippfehler
#     oder umbenannt), wirkt nicht und wird hier NICHT gemeldet — bei Teilläufen
#     (`-k`, einzelne Datei) waere eine Warnung falsch. Der Listen-Waechter
#     prueft die Datei-Existenz und die Zugehoerigkeit zum Tor (Befund e).
#   * Eine ungueltige Zeile (fehlende Spalte, unlesbares Datum) macht den Lauf
#     hier NICHT rot, sondern erscheint als Warnung in der Zusammenfassung; rot
#     macht sie der Listen-Waechter (`scripts/testgate_klassen.py`, Exit 2).
#   * Fehlt `scripts/testgate_klassen.py` oder die Liste, warnt der Hook und
#     wendet keine Quarantaene an (ein fehlender Waechter darf keinen Test still
#     freistellen).
QUARANTAENE_DATEI = _REPO_ROOT / "scripts" / "testgate_ausnahmen.txt"
_KLASSEN_DATEI = _SCRIPTS / "testgate_klassen.py"


def _waechter_modul():
    """`scripts/testgate_klassen.py` als Modul laden — EIN Parser fuer Waechter + Hook.

    `importlib` aus der Datei (statt `sys.path.insert`) und nur fuer die Dauer des
    Ladens in `sys.modules` (H4): die Hook-Zeit veraendert den Suchpfad der Sitzung
    nicht und laesst keinen Modul-Eintrag zurueck. Der Eintrag ist beim Laden
    noetig, weil `@dataclass` sein Modul in `sys.modules` nachschlaegt
    (`dataclasses._is_type`) — ohne ihn bricht der Import mit AttributeError ab.
    """
    import importlib.util
    name = "_ks_testgate_klassen"
    spec = importlib.util.spec_from_file_location(name, _KLASSEN_DATEI)
    if spec is None or spec.loader is None:
        raise ImportError("kein Loader fuer %s" % _KLASSEN_DATEI)
    modul = importlib.util.module_from_spec(spec)
    sys.modules[name] = modul
    try:
        spec.loader.exec_module(modul)
    finally:
        sys.modules.pop(name, None)
    return modul


def pytest_sessionstart(session):
    """W2-E2 (#2304): die nicht eingecheckten Erzeugnisse einmal je Testsitzung bereitstellen.

    Nach einem Rebase fehlen `regeln/MEMORY.md`, die Regelkarten-Uebersicht und `scripts/regeln_lagen.json`
    auf der Platte; der Pflicht-Testlauf von `ticket_sitzung.py landen` laeuft genau dann. Die Funktion ist
    idempotent (Stempel). Unter xdist nur im Steuerprozess (Arbeiter tragen `workerinput`); die Arbeiter
    starten erst danach. Nur das echte Repo, Wegwerf-Welten der Tests bekommen ihre Erzeugnisse selbst.
    Ein Fehler wird laut als Warnung gemeldet, nie still.

    Papier-Ort nur fuer diesen Aufruf: der gemerkte `KS_PAPIER_ROOT` des Aufrufers, sonst abgeleitet aus
    diesem Repo, nie aus dem Arbeitsordner (sonst landet die Regelkarte im Hauptordner des Systems).
    """
    for zeile in _VORLADE_AUSFAELLE:
        warnings.warn(zeile, UserWarning)
    if hasattr(session.config, "workerinput"):
        return
    try:
        if str(_SCRIPTS) not in sys.path:
            sys.path.insert(0, str(_SCRIPTS))
        import regeln_index
        os.environ["KS_PAPIER_ROOT"] = ((_PAPIER_ORT_AUFRUFER or "").strip()
                                        or regeln_index.wurzeln.papier_basis(workspace_root=str(_REPO_ROOT)))
        try:
            regeln_index.stelle_erzeugnisse_bereit()
        finally:
            os.environ.pop("KS_PAPIER_ROOT", None)  # #5810: fuer alle Tests bleibt sie entfernt
    except Exception as exc:  # noqa: BLE001 - jede Ursache laut melden, die Sitzung nicht abbrechen
        warnings.warn("Erzeugnisse (W2-E2) nicht bereitgestellt: %s: %s - Tests, die Regelkarte/Lagen/"
                      "MEMORY.md lesen, koennen scheitern." % (type(exc).__name__, exc), UserWarning)


def pytest_collection_modifyitems(session, config, items):
    """Setzt `xfail(strict=False)` auf jede Test-Zeile der Quarantaene-Liste.

    Die Frist entscheidet: bis einschliesslich `bis` xfail (laeuft mit, blockiert
    nicht); danach kein Marker mehr (der Test zaehlt wieder voll) — dann nennt
    eine Warnung Test, Zustaendigen und Datum.
    """
    from datetime import date

    if os.environ.get("GITHUB_ACTIONS") == "true" or os.environ.get("KS_NUR_LOKAL") == "1":
        for item in items:
            marke = item.get_closest_marker("nur_lokal")
            if marke is not None:
                grund = marke.args[0] if marke.args else marke.kwargs.get("grund", "Benutzerkonto")
                item.add_marker(pytest.mark.skip(reason=f"bewusst: nur_lokal {grund}"))

    try:
        waechter = _waechter_modul()
    except (ImportError, OSError) as exc:
        warnings.warn("Quarantaene-Liste nicht anwendbar: Waechter-Modul %s nicht "
                      "ladbar (%s) — in diesem Lauf blockiert jeder Test voll."
                      % (_KLASSEN_DATEI, exc), UserWarning)
        return
    try:
        aktiv, abgelaufen, defekt = waechter.lies_quarantaene(QUARANTAENE_DATEI, date.today())
    except (waechter.ListenFehler, OSError, UnicodeDecodeError) as exc:
        warnings.warn("Quarantaene-Liste %s nicht lesbar (%s) — in diesem Lauf "
                      "blockiert jeder Test voll." % (QUARANTAENE_DATEI, exc), UserWarning)
        return

    for kennung, grund in defekt:
        warnings.warn("Quarantaene-Liste: ungueltige Zeile %s — %s (der Listen-Waechter "
                      "meldet das als Befund)" % (kennung or "(ohne Kennung)", grund),
                      UserWarning)
    for zeile in abgelaufen:
        warnings.warn("Quarantaene abgelaufen: %s (zustaendig %s, bis %s) — der Test "
                      "zaehlt wieder voll" % (zeile.kennung, zeile.zustaendig,
                                              zeile.bis.isoformat()), UserWarning)

    # Audit-R2 (Befund 2): die Schluessel aus der Liste genauso auf `/` bringen wie
    # `item.nodeid` — die Zusage dieses Hooks gilt damit aus sich selbst, auch wenn
    # der gemeinsame Parser (`_zeilen`) schon normalisiert hat.
    aktiv = {kennung.replace("\\", "/"): zeile for kennung, zeile in aktiv.items()}
    for item in items:
        zeile = aktiv.get(item.nodeid.replace("\\", "/"))
        if zeile is None:
            continue
        item.add_marker(pytest.mark.xfail(
            strict=False,
            reason="%s · %s · bis %s" % (zeile.grund, zeile.zustaendig,
                                         zeile.bis.isoformat())))


def pytest_terminal_summary(terminalreporter):
    anzahl = sum("bewusst: nur_lokal" in str(bericht.longrepr)
                 for bericht in terminalreporter.stats.get("skipped", []))
    if anzahl:
        terminalreporter.write_line(f"nur_lokal: {anzahl} Tests bewusst übersprungen")


# --- Board-Abgleich-Sperre (Ticket #970) --------------------------------------------------------------
# Kein Testlauf darf den echten Board-Abgleich (Project 5, fest verdrahtet) erreichen - auch nicht ueber
# Unterprozesse, die `ticket_sitzung.py` starten, und auch kuenftige Tests nicht. Die Sperre ist eine
# Umgebungsvariable, die Unterprozesse erben; `board_abgleich.abgleichen` endet mit ihr laut, bevor `gh` ruft.
# Wer den Abgleich testet, holt ihn gezielt zurueck: Fixture `board_abgleich_frei` (gh dann nur als Attrappe!).
_BOARD_SPERRE = "KS_BOARD_ABGLEICH_GESPERRT"
os.environ[_BOARD_SPERRE] = "1"      # Import-Zeit: gilt auch fuer Fixtures/Sammlung und xdist-Worker


@pytest.fixture(autouse=True)
def _board_abgleich_gesperrt(monkeypatch):
    monkeypatch.setenv(_BOARD_SPERRE, "1")


@pytest.fixture
def board_abgleich_frei(monkeypatch):
    """Hebt die Sperre nur fuer diesen Test auf. Pflicht: `gh` ist dabei eine Attrappe, nie das echte."""
    monkeypatch.delenv(_BOARD_SPERRE, raising=False)
    # gh bleibt auch bei freigegebenem Abgleich von GitHub getrennt (ungueltiger Host, Attrappen-Token).
    monkeypatch.setenv("GH_HOST", "blocked.invalid")
    monkeypatch.setenv("GH_TOKEN", "gesperrt-im-test")


@pytest.fixture(autouse=True)
def _worker_ticket_kommentar_gesperrt(monkeypatch):
    """W4 (#2670): vergessene Kommentar-Attrappen duerfen niemals echt senden.

    Tests der echten Aussenmethode muessen subprocess.run selbst ersetzen;
    alle anderen verwenden die aufzeichnende AblageAussen-Attrappe.
    """
    import worker_start as ws

    kommentar = ws.Aussen.ticket_kommentieren
    echtes_run_modul = ws.subprocess.run.__module__  # Kennung des echten Laufs, ohne den Lauf als Wert zu halten

    def gesperrt(self, nr, text):
        if getattr(ws.subprocess.run, "__module__", None) == echtes_run_modul:
            raise AssertionError("Test-Sperre: kein echter Worker-Ticket-Kommentar; Attrappe fehlt")
        return kommentar(self, nr, text)

    monkeypatch.setattr(ws.Aussen, "ticket_kommentieren", gesperrt)


@pytest.fixture(autouse=True)
def _graph_ticket_schreibweg_gesperrt(request, monkeypatch):
    """SYS-GRAPH-PFLEGE-01 E6 (#2225): Graph-Halte schreiben ihre Spur ueber
    `ticket_sitzung._gh` (`gh issue view/edit/comment`). Graph-Tests (test_graph_*) duerfen
    dafuer nie das echte `gh` rufen: der Schreibweg ist zentral ersetzt, ein Aufruf endet laut
    mit RuntimeError (die Spur-Funktionen melden das als `Halt-Spur fehlt` im Log). Tests, die
    die Spur pruefen, setzen ihre eigene Attrappe spaeter und gewinnen."""
    if not request.module.__name__.split(".")[-1].startswith("test_graph_"):
        return
    import subprocess
    import ticket_sitzung as ts

    echtes_gh = ts._gh
    echtes_popen = subprocess.Popen   # Stand VOR dem Test: ein Test mit eigenem Popen-Fake ersetzt es spaeter

    def _gesperrt(*args, **kwargs):
        # Hat ein Test `subprocess.Popen` selbst umgelenkt (fake_gh.py), hat dieser Fake Vorrang:
        # das echte `gh` wird dann ohnehin nie gestartet.
        if subprocess.Popen is not echtes_popen:
            return echtes_gh(*args, **kwargs)
        raise RuntimeError("Test-Sperre: kein echtes gh aus test_graph_* (%s)" % (args[:2],))

    monkeypatch.setattr(ts, "_gh", _gesperrt)


@pytest.fixture(autouse=True)
def _graph_zugangsliste_isoliert(request, monkeypatch):
    """SYS-GRAPH-PFLEGE-02 E4: der Starter prueft den Modellnamen im Vorflug gegen die
    Zugangsliste. Graph-Tests (test_graph_*) rufen den Starter mit Festnamen auf und duerfen
    dafuer keinen Anbieterabruf ausloesen. Nur diese Module; Tests, die die Pruefung selbst
    pruefen, setzen ihre eigene Attrappe spaeter und gewinnen."""
    if not request.module.__name__.split(".")[-1].startswith("test_graph_"):
        return
    try:
        import model_registry
    except ImportError:
        return
    monkeypatch.setattr(model_registry, "pruefe_modellname", lambda cli, model, *a, **k: (True, ""))


# --- Wartet-Marken-Sperre (Ticket #1083) --------------------------------------------------------------
# Gleiches Muster wie die Board-Sperre: kein Testlauf darf ueber `ticket_sitzung._board_abgleich` oder
# `scripts/wartet_marke.py` echte Marken setzen oder nehmen, auch nicht in Unterprozessen.
# Wer den Abgleich testet, holt ihn gezielt zurueck: Fixture `wartet_marke_frei` (gh dann nur als Attrappe!).
_WARTET_SPERRE = "KS_WARTET_MARKE_GESPERRT"
os.environ[_WARTET_SPERRE] = "1"     # Import-Zeit: gilt auch fuer Fixtures/Sammlung und xdist-Worker


@pytest.fixture(autouse=True)
def _wartet_marke_gesperrt(monkeypatch):
    monkeypatch.setenv(_WARTET_SPERRE, "1")


# --- Zu-Hans-Sperre (Ticket #1348, W-RG-3b) -------------------------------------------------------------
# Gleiches Muster: kein Testlauf darf ueber `ticket_sitzung._board_abgleich` die Zu-Hans-Zaehlung oder den Filter-Lauf
# (`scripts/zu_hans.py taeglich`) starten und echtes gh rufen, auch nicht in Unterprozessen. Wer `taeglich` testet,
# holt sie gezielt zurueck (monkeypatch.delenv) und setzt gh nur als Attrappe.
_ZU_HANS_SPERRE = "KS_ZU_HANS_GESPERRT"
os.environ[_ZU_HANS_SPERRE] = "1"    # Import-Zeit: gilt auch fuer Fixtures/Sammlung und xdist-Worker

# #5852: Erstimport-Abfragen einmal vor Test-Sperren, nach allen Umleitungen.
# Mini-Projekte ohne scripts/wurzeln.py haben keine Repo-Module vorzuladen;
# im echten Repo bleibt eine fehlende _vorladen.py dagegen ein Ladefehler.
_VORLADE_AUSFAELLE = []
if (_REPO_ROOT / "scripts" / "wurzeln.py").is_file():
    _VL_NAME = "_vorladen"
    if _VL_NAME in sys.modules:
        _vorladen = sys.modules[_VL_NAME]
    else:
        _vl_spec = _ilu.spec_from_file_location(_VL_NAME, Path(__file__).resolve().with_name("_vorladen.py"))
        _vorladen = _ilu.module_from_spec(_vl_spec)
        sys.modules[_VL_NAME] = _vorladen
        _vl_spec.loader.exec_module(_vorladen)
    _VORLADE_AUSFAELLE = _vorladen.vorladen()


@pytest.fixture(autouse=True)
def _zu_hans_gesperrt(monkeypatch):
    monkeypatch.setenv(_ZU_HANS_SPERRE, "1")


@pytest.fixture
def wartet_marke_frei(monkeypatch):
    """Hebt die Sperre nur fuer diesen Test auf. Pflicht: `gh` ist dabei eine Attrappe, nie das echte."""
    monkeypatch.delenv(_WARTET_SPERRE, raising=False)
    monkeypatch.setenv("GH_HOST", "blocked.invalid")
    monkeypatch.setenv("GH_TOKEN", "gesperrt-im-test")


# --- W8-E1/E2: Ablage-Dateien (Nachlese-Merker, Modell-Liste) je Test in tmp_path -------------------------
# Ohne diese Umleitung schriebe jeder Test in `%LOCALAPPDATA%/ks-bau/` der echten Maschine und waere vom
# Stand eines frueheren Tests abhaengig. Dieselbe Naht hat der Betrieb ueber `KS_ABLAGE_ORDNER`.
# Waechter (deterministisch, im Prozess, kein Blick auf fremde Programme): `ablage_zustand.ordner` ist die
# einzige Stelle, die den Zielordner aufloest (`pfad`, `lies`, `aendere` gehen darueber). Die Umhuellung
# (einmal beim Laden, nicht per monkeypatch, damit `monkeypatch.undo()` sie nicht mit zuruecknimmt) prueft:
# liegt der aufgeloeste Ordner ausserhalb des Test-Ordners dieses Tests -> `pytest.fail` mit Pfad.
# Grenze: Kindprozesse mit eigenem Python sehen die Umhuellung nicht (sie erben nur `KS_ABLAGE_ORDNER`).
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))
import ablage_zustand as _ablage_zustand  # noqa: E402

_ABLAGE_ERLAUBT = {"ordner": None}
_ABLAGE_ORDNER_ORIGINAL = _ablage_zustand.ordner


def _ablage_ordner_geprueft():
    ziel = _ABLAGE_ORDNER_ORIGINAL()
    erlaubt = _ABLAGE_ERLAUBT["ordner"]
    if erlaubt is not None:
        z, e = _pfad_norm(ziel), _pfad_norm(erlaubt)
        if z != e and not z.startswith(e + os.sep):
            pytest.fail(f"Test greift auf die Ablage ausserhalb des Test-Ordners zu: {ziel} (erlaubt: {erlaubt})",
                        pytrace=False)
    return ziel


_ablage_zustand.ordner = _ablage_ordner_geprueft


@pytest.fixture(autouse=True)
def _ablage_ordner_isoliert(tmp_path, monkeypatch):
    ordner = str(tmp_path / "ablage_zustand")
    monkeypatch.setenv("KS_ABLAGE_ORDNER", ordner)
    _ABLAGE_ERLAUBT["ordner"] = ordner
    try:
        yield
    finally:
        _ABLAGE_ERLAUBT["ordner"] = None


# --- W8-E3: gitleaks nur in Tests mit Zweck; Zaehler am Prozessstart --------------------------------------
# Tests ohne gitleaks-Zweck, die eine Git-Welt (`welt`) benutzen, starten das echte Programm nicht: die
# Attrappe (vorher `tests/test_ticket_sitzung_nurpruefen.py`) liegt vor dem echten Programm im `PATH` der
# Welt. Ausnahme: Marke `echt_gitleaks` (pytest.ini). Gezaehlt werden ECHTE Programmstarts (Umhuellung von
# `subprocess.Popen.__init__`, `run` ruft es auf), nur mit dem Programmpfad des echten `gitleaks.exe`, der
# einmal zu Sitzungsbeginn mit dem Original-`PATH` bestimmt wird. Starts der Attrappe zaehlen nicht. Grenze:
# Kindprozesse mit eigenem Python sehen die Umhuellung nicht (dort gilt die vererbte Attrappe im `PATH`).
# Erfuellungsregel (Plan W8 „Werte und Grenzen“): Zahl echter Starts = Zahl der markierten Tests; ein
# unmarkierter Test mit echtem Start schlaegt im Abbau fehl.
_GITLEAKS_ECHT = {"pfad": None, "starts": 0}
_WHICH = shutil.which


def _pfad_norm(pfad):
    return os.path.normcase(os.path.abspath(str(pfad)))


def _programm_von(args, env):
    import shlex
    if isinstance(args, (list, tuple)):
        prog = args[0] if args else None
    elif isinstance(args, str):
        try:
            teile = shlex.split(args, posix=False)
        except ValueError:
            return None
        prog = teile[0].strip('"') if teile else None
    else:
        prog = None
    if prog is not None and hasattr(prog, "__fspath__"):
        prog = os.fspath(prog)
    if not isinstance(prog, str):
        return None
    if not os.path.basename(prog).lower().startswith("gitleaks"):
        return None                                    # nur gitleaks ist von Interesse (billiger Vorfilter)
    if os.sep not in prog and "/" not in prog:
        # Original-`which`: Tests ersetzen `shutil.which` (z. B. ticket_sitzung.shutil) mit Attrappen.
        prog = _WHICH(prog, path=(env or os.environ).get("PATH")) or prog
    return prog


@pytest.fixture(scope="session", autouse=True)
def _fenster_still():
    yield from _fenster_schutz.fenster_schutz_einrichten()


@pytest.fixture(scope="session", autouse=True)
def _gitleaks_startzaehler(_fenster_still):
    import subprocess
    echt = _WHICH("gitleaks")                          # Original-`PATH`, vor jeder Test-Welt
    _GITLEAKS_ECHT["pfad"] = _pfad_norm(echt) if echt else None
    original = subprocess.Popen.__init__

    def init(self, *a, **k):
        if _GITLEAKS_ECHT["pfad"] is not None:
            prog = _programm_von(a[0] if a else k.get("args"), k.get("env"))
            if prog and _pfad_norm(prog) == _GITLEAKS_ECHT["pfad"]:
                _GITLEAKS_ECHT["starts"] += 1
        return original(self, *a, **k)

    subprocess.Popen.__init__ = init
    try:
        yield
    finally:
        subprocess.Popen.__init__ = original


@pytest.fixture
def gitleaks_echt_starts():
    """Aufrufbar: Zahl echter `gitleaks.exe`-Starts im Test-Prozess seit Sitzungsbeginn."""
    return lambda: _GITLEAKS_ECHT["starts"]


def gitleaks_attrappe_anlegen(ordner):
    """Legt die gitleaks-Attrappe (Systemgrenze Fremd-CLI, deterministisch, auch ohne gitleaks) in
    `ordner/gitleaks_bin` an und liefert diesen Ordner (die Skriptdatei liegt als `ordner/gitleaks.py`). Exit steuert `KS_FAKE_LEAK_EXIT` (Standard 0)."""
    fake = Path(ordner) / "gitleaks.py"
    fake.write_text(
        "import json, os, sys\n"
        "from pathlib import Path\n"
        "a = sys.argv[1:]\n"
        "assert '--redact' in a and a[a.index('--exit-code') + 1] == '3'\n"
        "Path(a[a.index('--report-path') + 1]).write_text(json.dumps(["
        "{'File': 'probe.txt', 'StartLine': 7, 'RuleID': 'generic-api-key',"
        " 'Match': 'DARF_NICHT_ERSCHEINEN', 'Secret': 'DARF_NICHT_ERSCHEINEN'}]))\n"
        "print('DARF_NICHT_ERSCHEINEN')\n"
        "sys.exit(int(os.environ.get('KS_FAKE_LEAK_EXIT', '0')))\n", encoding="utf-8")
    bin_ordner = Path(ordner) / "gitleaks_bin"      # nicht `bin`: Tests legen dort eigene Attrappen an
    bin_ordner.mkdir(exist_ok=True)
    if os.name == "nt":
        (bin_ordner / "gitleaks.cmd").write_text(
            '@"%s" "%s" %%*\n' % (sys.executable, fake), encoding="utf-8")
    else:
        wrapper = bin_ordner / "gitleaks"
        wrapper.write_text('#!%s\nexec(compile(open(%r).read(), %r, "exec"))\n'
                           % (sys.executable, str(fake), str(fake)), encoding="utf-8")
        wrapper.chmod(0o755)
    return bin_ordner


@pytest.fixture
def gitleaks_attrappe_ordner(tmp_path_factory):
    """Eigener Ordner je Test (nicht `tmp_path`: Tests listen ihren `tmp_path`); die Skriptdatei der
    Attrappe liegt als `gitleaks.py` darin (`ordner / "gitleaks.py"`), `gitleaks_bin` daneben."""
    return tmp_path_factory.mktemp("gitleaks_attrappe")


@pytest.fixture(autouse=True)
def _gitleaks_attrappe_fuer_welten(request, monkeypatch, gitleaks_attrappe_ordner):
    """Jeder Test ohne Marke `echt_gitleaks` bekommt die Attrappe vor dem echten Programm im `PATH`
    des Test-Prozesses; alle Test-Welten (`welt`, `pw`, `ticket`, Kindprozesse mit geerbter Umgebung)
    erben sie, ohne vom Fixture-Namen abzuhaengen. Ein unmarkierter Test mit echtem Start im
    Test-Prozess schlaegt fehl (Erfuellungsregel E3)."""
    markiert = request.node.get_closest_marker("echt_gitleaks") is not None
    if not markiert:
        monkeypatch.setenv("PATH", str(gitleaks_attrappe_anlegen(gitleaks_attrappe_ordner)) + os.pathsep + os.environ.get("PATH", ""))
    vorher = _GITLEAKS_ECHT["starts"]
    yield
    if not markiert and _GITLEAKS_ECHT["starts"] > vorher:
        pytest.fail("W8-E3: Test ohne Marke `echt_gitleaks` startete das echte gitleaks (%d Start/s)"
                    % (_GITLEAKS_ECHT["starts"] - vorher), pytrace=False)


@pytest.fixture(scope="session")
def repo_bestand_neuerungen():
    """Der echte Repo-Lauf von `worker_neuerungen.repo_zeilen` (Schluessel-Pruefung jeder Zeile) wird je
    Sitzung nur einmal gelesen; die Pruefung selbst bleibt unveraendert (Archiv-Regel testbau.md V2)."""
    scripts = str(Path(__file__).resolve().parents[1] / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import worker_neuerungen
    repo = Path(__file__).resolve().parents[1]
    return repo, worker_neuerungen.repo_zeilen(repo)


@pytest.fixture
def repo_zeilen_gemerkt(monkeypatch, repo_bestand_neuerungen):
    """Je Test: `repo_zeilen(<dieses Repo>)` liefert den einmal gelesenen Bestand, jeder andere Ordner
    den echten Lauf; monkeypatch baut nach dem Test zurueck (testbau.md H4)."""
    import worker_neuerungen as modul
    repo, bestand = repo_bestand_neuerungen
    echt = modul.repo_zeilen

    def gemerkt(root):
        return bestand if Path(root).resolve() == repo else echt(root)
    monkeypatch.setattr(modul, "repo_zeilen", gemerkt)
