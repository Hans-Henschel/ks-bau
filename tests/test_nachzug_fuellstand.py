"""E7.12g: echter Versand-Automat, nur Orca/Systemgrenzen ersetzt.

V1: Prozess-Tests sind nötig für die OS-Sperre und den Abbruch mitten im Versand.
Test-Zeitgrenzen 30 s: großzügiger H6-Hängeschutz, keine Produkt-Grenzen.
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from scripts import nachzug
from scripts.start_hilfe import verborgen_kwargs

ROOT = Path(__file__).resolve().parents[1]

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Echter Prozess mit OS-Sperre (zwei Prozesse, Abbruch mitten im Versand); "
                         "ein Thread-Ersatz würde die Sperre zwischen Prozessen nicht prüfen",
    zustaendig="ticket-2678",
)
ORCA_SENDEN = nachzug._orca_senden


@pytest.fixture
def welt(tmp_path, monkeypatch):
    cwd = tmp_path / "999999"
    cwd.mkdir()
    (cwd / "Auftrag.md").write_text(
        "## Rolle\nTicket-Sitzung: Test\n\n## Erster Schritt\nx\nStarter: orca_session_id:mini\n",
        encoding="utf-8")
    monkeypatch.setenv(nachzug.MERK_ORDNER_ENV, str(tmp_path / "merker"))
    monkeypatch.delenv(nachzug.STILL_ENV, raising=False)
    # Eltern-Abfrage an der Systemgrenze ersetzen, auch fuer die Prozess-Proben unten.
    gh = tmp_path / "gh_fake.py"
    gh.write_text('''import json, sys
if sys.argv[1:3] == ["repo", "view"]:
    print(json.dumps({"nameWithOwner": "test/repo"}))
    sys.exit(0)
# V-1: fehlende Planer-Zeile auch im Issue bestaetigen (gilt fuer Kindprozesse).
if sys.argv[1:3] == ["issue", "view"] and sys.argv[-1] == "body":
    print(json.dumps({"body": ""}))
    sys.exit(0)
if sys.argv[1] == "api" and sys.argv[2].endswith("/parent"):
    print(json.dumps({"message": "No parent issue found", "status": "404"}))
    sys.exit(1)
sys.exit(2)
''', encoding="utf-8")
    monkeypatch.setenv("KS_GH_BIN", json.dumps([sys.executable, str(gh)]))
    monkeypatch.setattr(nachzug, "_melde_ziel", lambda *a: (None, "kein GitHub-Eltern", None))
    aufrufe = []
    monkeypatch.setattr(nachzug, "_orca_senden", lambda *a: aufrufe.append(a))
    return cwd, aufrufe


def messen(welt, prozent=70, zeit=1000, **extra):
    cwd, _ = welt
    daten = dict(cwd=str(cwd), session_id="probe", last_assistant_message="ZWISCHENSTAND: Test", **extra)
    nachzug._fuellstand_verarbeiten(daten, (prozent * 10, 1000, prozent, zeit))


def fuellstand_zeilen():
    zeilen = Path(nachzug.merk_ordner(), nachzug.MESS_LOG).read_text().splitlines()
    return [z for z in zeilen if json.loads(z)["ereignis"] == "fuellstand"]


def stand(welt):
    return json.loads(Path(nachzug._fuellstand_pfad("probe", str(welt[0]))).read_text())


def test_einmal_ruecksetzen_aelterer_wert_und_benannte_grenze(welt, capsys):
    messen(welt)
    messen(welt, zeit=1100)
    assert len(welt[1]) == 1
    vorher = stand(welt)
    messen(welt, 20, 1050)  # spätere hohe Messung wurde zuerst verarbeitet
    assert stand(welt) == vorher
    assert "älterer Messwert verworfen" in capsys.readouterr().err
    messen(welt, zeit=1200)
    assert len(welt[1]) == 1  # keine erfundene Nachholung
    messen(welt, 20, 1300)
    assert stand(welt)["lage"] == "unter"
    messen(welt, zeit=1400)
    assert len(welt[1]) == 2
    assert stand(welt)["wiederholt"] == "nein"


def test_gleicher_zeitstempel_vertauscht_erster_gewinnt(welt, capsys):
    messen(welt, 70, 1000)
    assert len(welt[1]) == 1
    vorher = stand(welt)
    messen(welt, 20, 1000)  # gleiche Millisekunde, früher gemessen, später verarbeitet
    assert stand(welt) == vorher
    assert "älterer Messwert verworfen" in capsys.readouterr().err
    messen(welt, 70, 1000)
    assert len(welt[1]) == 1


@pytest.mark.parametrize("fehler", [None, nachzug.ORCA_UNGEWISS, "Exit 1"])
def test_genau_eine_wiederholung_bei_jedem_ausgang(welt, monkeypatch, capsys, fehler):
    aufrufe = welt[1]
    antworten = iter([nachzug.ORCA_UNGEWISS, fehler])

    def senden(*args):
        aufrufe.append(args)
        return next(antworten)

    monkeypatch.setattr(nachzug, "_orca_senden", senden)
    messen(welt)
    assert stand(welt)["versand"] == "ungewiss"
    messen(welt, zeit=1100)
    for zeit in (1200, 1300, 1400):
        messen(welt, zeit=zeit)
    assert len(aufrufe) == 2
    assert not aufrufe[0][2].startswith(nachzug.KONTEXT_WIEDERHOLUNG)
    assert aufrufe[1][2].startswith(nachzug.KONTEXT_WIEDERHOLUNG)
    assert stand(welt)["versand"] == "erledigt"
    assert stand(welt)["wiederholt"] == "ja"
    if fehler:
        assert "kein weiterer Versuch" in capsys.readouterr().err
    messen(welt, 20, 1500)
    monkeypatch.setattr(nachzug, "_orca_senden", lambda *a: aufrufe.append(a))
    messen(welt, zeit=1600)
    assert len(aufrufe) == 3


def test_sicherer_fehler_bleibt_offen_ohne_kennzeichen(welt, monkeypatch, capsys):
    antworten = iter(["Exit 1", "orca fehlt", None])

    def senden(*args):
        welt[1].append(args)
        return next(antworten)

    monkeypatch.setattr(nachzug, "_orca_senden", senden)
    messen(welt)
    assert stand(welt)["versand"] == "offen"
    assert "Versand gescheitert" in capsys.readouterr().err
    messen(welt, zeit=1100)
    messen(welt, zeit=1200)
    assert len(welt[1]) == 3
    assert all(not a[2].startswith(nachzug.KONTEXT_WIEDERHOLUNG) for a in welt[1])


def test_abbruch_nach_verbrauchter_wiederholung(welt, monkeypatch):
    monkeypatch.setattr(nachzug, "_orca_senden", lambda *a: nachzug.ORCA_UNGEWISS)
    messen(welt)

    def abbrechen(*a):
        assert stand(welt)["wiederholt"] == "ja"
        raise SystemExit(17)

    monkeypatch.setattr(nachzug, "_orca_senden", abbrechen)
    with pytest.raises(SystemExit):
        messen(welt, zeit=1100)
    monkeypatch.setattr(nachzug, "_orca_senden", lambda *a: pytest.fail("dritter Versand"))
    messen(welt, zeit=1200)


# Schweigen ohne Starter war der Fehler (#4033); Starter ist optional, die Zeile `ohne_starter` ist durch
# test_ohne_starter_misst_und_weist_an (T2.1) ersetzt (Abmeldung per Commit-Trailer `Test-entfernt`). FERTIG: fertige Sitzung braucht keine Nachfolge (#4033).
@pytest.mark.parametrize("art", ["fertig", "sub", "still"])
def test_schweigen(welt, monkeypatch, capsys, art):
    daten = dict(cwd=str(welt[0]), session_id="probe", last_assistant_message="ZWISCHENSTAND: x")
    if art == "fertig":
        daten["last_assistant_message"] = "FERTIG: x"
    elif art == "sub":
        daten["agent_id"] = "kind"
    elif art == "still":
        monkeypatch.setenv(nachzug.STILL_ENV, "1")
    nachzug._fuellstand(daten, ())
    assert welt[1] == []
    assert not Path(nachzug._fuellstand_pfad("probe", str(welt[0]))).exists()
    if art == "sub":
        assert capsys.readouterr().err


def test_claude_echte_datei_hook_sitzung_statt_umgebung(welt, monkeypatch, tmp_path, capsys):
    import ks_paths
    root = tmp_path / "projects"
    projekt = root / "projekt"
    projekt.mkdir(parents=True)
    pfad = projekt / "probe.jsonl"
    monkeypatch.setattr(ks_paths, "claude_projects_dir", lambda: str(root))
    monkeypatch.setenv("CLAUDE_CODE_AUTO_COMPACT_WINDOW", "1000")
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "falsche-sitzung")
    # Windows-Uhr tickt grob (~15,6 ms): zwei Messungen im selben Tick gaelten als Gleichstand und
    # wuerden verworfen. Hier nur: jede Messung bekommt eine strikt spaetere Zeit (echte Hooks laufen
    # Sekunden auseinander).
    letzte = [0.0]

    def uhr():
        letzte[0] = max(time.time(), letzte[0] + 0.01)
        return letzte[0]

    monkeypatch.setattr(nachzug, "time", type("U", (), {"time": staticmethod(uhr)}))

    def datei(tokens):
        pfad.write_text(json.dumps({"sessionId": "probe", "message": {
            "model": "claude-sonnet-5-5", "usage": {"input_tokens": tokens,
                "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}}}) + "\n", encoding="utf-8")

    daten = dict(cwd=str(welt[0]), session_id="probe")
    datei(700)
    nachzug._fuellstand(daten)
    nachzug._fuellstand(daten)
    assert len(welt[1]) == 1, capsys.readouterr().err
    datei(200)
    nachzug._fuellstand(daten)
    datei(700)
    nachzug._fuellstand(daten)
    assert len(welt[1]) == 2
    # Abweichung (#4033, E2): gezaehlt wird `fuellstand`; `hinweis`/`zugestellt` stehen jetzt daneben.
    assert len(fuellstand_zeilen()) == 4
    vorher = stand(welt)
    pfad.rename(projekt / "nicht-probe.jsonl")
    nachzug._fuellstand(daten)
    assert "Sitzungsdatei fehlt" in capsys.readouterr().err
    assert stand(welt) == vorher


@pytest.mark.parametrize("quelle", ["Schwelle geschaetzt aus Modell x", "aus der Umgebung", "eingetippt", "Fenster des Werkzeugs"])
def test_nachricht_laengster_fall(quelle):
    text = nachzug._fuellstand_text("999999", 100, 9999999, 9999999, quelle)
    assert len(nachzug.KONTEXT_WIEDERHOLUNG + text) <= 400
    assert "h7" in text and "an:" in text and "semi/aus:" in text
    assert "neustart --selbst" in text and "neustart 999999" not in text
    if "geschaetzt" in quelle:
        assert "geschätzt" in text


def test_cli_werte_und_ungueltige_zahlen(welt, monkeypatch, capsys):
    monkeypatch.setattr(nachzug, "_eingabe_lesen", lambda: {})
    basis = ["--fuellstand", "--werkzeug", "opencode", "--sitzung", "probe", "--cwd", str(welt[0])]
    for zeit, wert in [(1000, 20), (1100, 70), (1200, 70), (1300, 20), (1400, 70)]:
        assert nachzug.main(basis + ["--prozent", str(wert), "--tokens", str(wert * 10),
                                   "--fenster", "1000", "--gemessen", str(zeit)]) == 0
    assert len(welt[1]) == 2
    # Abweichung (#4033, E2): das Messprotokoll fuehrt jetzt auch `hinweis`/`zugestellt`; gezaehlt wird `fuellstand`.
    # Die dritte Messung (70 %, Zeit 1200) sendet jetzt die eine Wiederholung des Hinweises (Zaehler `selbst`) und
    # schreibt dafuer eine `Hinweis`-Zeile: 4 Zeilen von frueher + 1.
    assert len(fuellstand_zeilen()) == 5
    vorher = stand(welt)
    assert nachzug.main(basis + ["--prozent", "nan", "--tokens", "700", "--fenster", "1000",
                               "--gemessen", "1500"]) == 0
    assert "ungültige Messwerte" in capsys.readouterr().err
    assert stand(welt) == vorher


def test_orca_naht_echter_aufruf_und_zeitueberschreitung(welt, monkeypatch, tmp_path, capsys):
    # Echter Transport-Aufruf, Orca ausschließlich als Attrappe, keinerlei Netz/Sitzungsstart.
    fake = tmp_path / "orca_fake.py"
    log = tmp_path / "orca.jsonl"
    fake.write_text('''import json, os, sys
with open(os.environ['PROBE_ORCA_LOG'], 'a', encoding='utf-8') as f:
    f.write(json.dumps(sys.argv[1:])+'\\n')
''', encoding="utf-8")
    monkeypatch.setenv("PROBE_ORCA_LOG", str(log))
    monkeypatch.setenv("KS_ORCA_BIN", json.dumps([sys.executable, str(fake)]))
    monkeypatch.setattr(nachzug, "_orca_senden", ORCA_SENDEN)
    messen(welt)
    messen(welt, zeit=1100)
    args = json.loads(log.read_text().strip())
    assert args[:4] == ["orchestration", "send", "--to", "orca_session_id:mini"]
    assert args[args.index("--subject") + 1].startswith("KONTEXT ticket-999999")
    assert len(args[args.index("--body") + 1]) <= 400
    # V3: winzige Timeout-Naht statt 3 s warten. Prozess blockiert auf stdin (DEVNULL beendet ihn
    # sofort), daher CPU-Schleife als gezielt nicht antwortender Naht-Ersatz, nie ein echter Orca.
    fake.write_text("while True: pass\n", encoding="utf-8")
    monkeypatch.setattr(nachzug, "ORCA_SEKUNDEN", 0.05)
    # Melde-Weg-2: V3-Zeitskalierung auch fuer die neue Untergrenze, sonst startet die
    # absichtlich kurze Timeout-Probe gar nicht. Erwartungen und Timeout bleiben unveraendert.
    monkeypatch.setattr(nachzug, "MIN_AUFRUF_SEKUNDEN", 0.01)
    messen(welt, 20, 1200)
    messen(welt, zeit=1300)
    assert stand(welt)["versand"] == "ungewiss"
    messen(welt, zeit=1400)
    assert stand(welt)["wiederholt"] == "ja"
    assert stand(welt)["versand"] == "erledigt"
    messen(welt, zeit=1500)
    assert "Zustellung ungewiss, kein weiterer Versuch" in capsys.readouterr().err


def test_settings_eigener_zeit_topf():
    settings = json.loads((ROOT / ".claude/settings.json").read_text(encoding="utf-8"))
    gruppen = [g for g in settings["hooks"]["Stop"] if any("--fuellstand" in h.get("command", "") for h in g["hooks"])]
    assert len(gruppen) == 1
    assert len(gruppen[0]["hooks"]) == 1 and gruppen[0]["hooks"][0]["timeout"] == 10


def test_os_sperre_zwei_prozesse_und_gegenlauf(welt, tmp_path):
    from tests._warten import warte_bis

    # V1: zwei echte Prozesse sind das Geprüfte, Ersatz nur für den Transport.
    driver = tmp_path / "fahrer.py"
    driver.write_text('''import json, sys, os
from pathlib import Path
sys.path.insert(0, sys.argv[1])
sys.path.insert(0, str(Path(sys.argv[1]).parent))
import nachzug
import pruefer_rotation
from tests._warten import warte_bis
original = pruefer_rotation._os_lock_try
def lock(fh):
    ok = original(fh)
    if not ok: Path(os.environ['PROBE_BLOCKED']).touch()
    return ok
pruefer_rotation._os_lock_try = lock
def senden(*a):
    with open(sys.argv[4], 'a', encoding='utf-8') as f: f.write(json.dumps(a)+'\\n')
    Path(os.environ['PROBE_STARTED']).touch()
    warte_bis(lambda: Path(os.environ['PROBE_RELEASE']).exists(), 30, 'Versandfreigabe fehlt')
nachzug._orca_senden = senden
nachzug._fuellstand_verarbeiten(dict(cwd=sys.argv[2], session_id='probe'),
    (float(sys.argv[5])*10, 1000, float(sys.argv[5]), float(sys.argv[3])))
''', encoding="utf-8")
    log = tmp_path / "sendungen"
    started, blocked, release = [tmp_path / name for name in ("started", "blocked", "release")]
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PROBE_STARTED=str(started),
               PROBE_BLOCKED=str(blocked), PROBE_RELEASE=str(release))

    def start(zeit, prozent):
        return subprocess.Popen([sys.executable, str(driver), str(ROOT / "scripts"), str(welt[0]),
                                 str(zeit), str(log), str(prozent)], env=env,
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **verborgen_kwargs())

    kinder = [start(1000, 70)]
    try:
        warte_bis(started.exists, 30, "erster Versand fehlt")
        kinder.append(start(1000, 70))
        warte_bis(blocked.exists, 30, "zweiter Prozess wartet nicht an echter OS-Sperre")
        assert len(log.read_text().splitlines()) == 1
        release.touch()
        for kind in kinder:
            _, err = kind.communicate(timeout=30)
            assert kind.returncode == 0, err
    finally:
        release.touch()
        for kind in kinder:
            if kind.poll() is None:
                kind.kill()
                kind.communicate(timeout=30)
    assert len(log.read_text().splitlines()) == 1
    # Späterer hoher Wert vor älterem niedrigen Wert: keine Nachholung.
    for zeit, prozent in [(1200, 70), (1100, 20)]:
        kind = start(zeit, prozent)
        _, err = kind.communicate(timeout=30)
        assert kind.returncode == 0, err
    assert stand(welt)["gemessen"] == 1200
    assert stand(welt)["lage"] == "ueber"
    assert len(log.read_text().splitlines()) == 1


def test_sperre_nicht_erhalten_merker_unveraendert(welt, monkeypatch, capsys):
    from pruefer_rotation import _Schloss
    messen(welt)
    vorher = stand(welt)
    pfad = nachzug._fuellstand_pfad("probe", str(welt[0]))
    monkeypatch.setattr(nachzug, "SPERRE_SEKUNDEN", 0)
    with _Schloss(pfad) as schloss:
        assert schloss.hat
        messen(welt, 20, 1100)
    assert "Sperre nicht erhalten" in capsys.readouterr().err
    assert stand(welt) == vorher and len(welt[1]) == 1


def test_fuellstand_schreibt_keine_herkunft_auf_stderr(welt, monkeypatch, tmp_path, capsys):
    # Die Kontext-Melder werten jede stderr-Zeile als Versandfehler.
    monkeypatch.setenv("APPDATA", str(tmp_path / "ohne_orca"))         # Orca-Datenbank nicht lesbar
    neu = ("Herkunft:", "Helfer-Lauf", "Maschinen-Rolle", "Orca-Datenbank")
    sdk = tmp_path / "t.jsonl"
    sdk.write_text(json.dumps({"type": "user", "entrypoint": "sdk-cli"}) + "\n", encoding="utf-8")
    messen(welt)                                                       # echter Chat
    assert len(welt[1]) == 1
    messen(welt, zeit=1100, transcript_path=str(sdk))                  # Transkript-Herkunft
    messen(welt, zeit=1200, agent_name=sorted(nachzug.oc_sitzung_art.OC_MASCHINEN_ROLLEN)[0])
    monkeypatch.setenv(nachzug.STILL_ENV, "1")                         # Umgebungs-Marke
    messen(welt, zeit=1300)
    err = capsys.readouterr().err
    assert not [z for z in err.splitlines() if any(wort in z for wort in neu)], err
    assert len(fuellstand_zeilen()) == 1                               # die drei Helfer messen nicht
