"""#3028 Runde 2: Doppellauf-Sperre und Langläufer-Weg (`--abgekoppelt`) des Starters.

Kein Netz, kein echter Kindprozess: `subprocess.Popen` und die Ablage-Naht
(`ablage_zustand.pfad`, `worker_ablage.lage_lesen`) sind ersetzt; die OS-Sperre
läuft echt auf einer Test-Ablage.
"""
import subprocess
import sys
import json
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

import ablage_zustand  # noqa: E402
import worker_ablage   # noqa: E402
import worker_start as ws  # noqa: E402
import wurzeln         # noqa: E402

ROUTINE = "test-routine"


@pytest.fixture
def ablage(monkeypatch, tmp_path):
    """Ablage-Naht auf die Test-Umgebung; `lage_lesen` = leerer Stand."""
    monkeypatch.setattr(ablage_zustand, "pfad", lambda name: str(tmp_path / "ablage" / name))
    leer = {"laeufe": [], "faelle": [], "starts": [], "starts_tabelle": True}
    monkeypatch.setattr(worker_ablage, "lage_lesen", lambda: dict(leer))
    monkeypatch.setattr(wurzeln, "DEFAULT_MAIN_ROOT", str(tmp_path / "main"))
    (tmp_path / "main" / "_runtime").mkdir(parents=True)
    return leer


def _marke(leer, gestartet, beendet=None, routine=ROUTINE):
    """Start-Marke und/oder Ablage-Zeile in den Lese-Stand legen (UTC-ISO-Texte)."""
    leer["starts"] = [dict(m) for m in leer.get("starts", [])]
    if gestartet is not None:
        leer["starts"].append({"routine": routine, "gestartet": gestartet,
                               "kennung": "k-%s" % gestartet})
    laeufe = [dict(m) for m in leer.get("laeufe", [])]
    if beendet is not None:
        laeufe.append({"routine": routine, "gestartet": gestartet or beendet,
                       "beendet": beendet, "art": "bericht", "exit_code": 0,
                       "id": len(laeufe) + 1, "eingeschraenkt": "[]",
                       "lauf_datum": beendet[:10], "handlung": 0,
                       "modell": "ohne", "body": ""})
    leer["laeufe"] = laeufe
    return leer


def test_ablage_zeile_nach_der_marke_heisst_nicht_laeuft(ablage):
    _marke(ablage, "2026-12-01T06:00:00+00:00", "2026-12-01T06:05:00+00:00")
    assert ws._routine_laeuft_laut_tafel(ROUTINE) == (False, "")


def test_ohne_marke_heisst_nicht_laeuft(ablage):
    assert ws._routine_laeuft_laut_tafel(ROUTINE) == (False, "")


def test_echt_start_lehnt_belebte_sperre_laut_ab(ablage, capsys, monkeypatch):
    import startkoordination as sk
    monkeypatch.setattr(sk, "einlass", _nie_einlassen)
    sperre, grund = ws._lauf_sperre(ROUTINE)   # ein Halter hält die Sperre
    assert sperre is not None and grund == "erworben"
    _marke(ablage, "2026-12-01T06:00:00+00:00")
    try:
        aufgerufen = []
        rc = ws._echt_start(ROUTINE, lambda: aufgerufen.append(1) or 7)
    finally:
        import tor_metrik
        tor_metrik._sperre_freigeben(sperre)
    aus = capsys.readouterr().out
    assert rc == 0 and aufgerufen == []
    assert "ABGELEHNT · %s" % ROUTINE in aus
    assert "ERGEBNIS · %s · Exit 0 · abgelehnt: läuft schon" % ROUTINE in aus


def test_belebte_sperre_ohne_start_marke_lehnt_trotzdem_ab(ablage, capsys):
    """Audit #3028: der Halter schreibt die Start-Marke erst NACH dem Sperren.

    Bekommt ein zweiter Start die Sperre nicht, ist der Lauf belegt -- auch
    ohne offene Start-Marke; kein fail-open und kein paralleler Lauf."""
    sperre, grund = ws._lauf_sperre(ROUTINE)
    assert sperre is not None and grund == "erworben"
    assert ws._routine_laeuft_laut_tafel(ROUTINE) == (False, "")  # keine Marke
    try:
        aufgerufen = []
        rc = ws._echt_start(ROUTINE, lambda: aufgerufen.append(1) or 7)
    finally:
        import tor_metrik
        tor_metrik._sperre_freigeben(sperre)
    aus = capsys.readouterr().out
    assert rc == 0 and aufgerufen == []
    assert "ABGELEHNT · %s" % ROUTINE in aus
    assert "von einem anderen Prozess gehalten" in aus
    assert "ERGEBNIS · %s · Exit 0 · abgelehnt: läuft schon" % ROUTINE in aus


def _nie_einlassen(*a, **kw):
    pytest.fail("Dieser Start darf das Lasttor nicht betreten")


@pytest.mark.parametrize("fehler", [False, True])
def test_wecker_kind_haelt_einlass_bis_laufende(ablage, monkeypatch, tmp_path, fehler):
    """Bestand prueft nur OS-Sperre; hier echter Einlass, Log und Ausnahme-Freigabe."""
    import startkoordination as sk
    verz = tmp_path / "start"
    monkeypatch.setenv("KS_START_DIR", str(verz))
    monkeypatch.delenv("KS_START_KOORDINATION", raising=False)
    monkeypatch.delenv("KS_START_VORRANG", raising=False)
    monkeypatch.setattr(sk, "SCHWELLE", 80)
    monkeypatch.setattr(sk, "messen", lambda: 0.0)

    def lauf():
        assert sk.vorfahr_halter_stellen()[0] == "wecker"
        assert ws._routine_laeuft_laut_tafel(ROUTINE) == (False, "")
        # Die OS-Sperre bleibt selbst beim Tor/Lauf gehalten.
        sperre, grund = ws._lauf_sperre(ROUTINE)
        try:
            assert sperre is None and grund == "belegt"
        finally:
            ws.tor_metrik._sperre_freigeben(sperre)
        if fehler:
            raise RuntimeError("Lauffehler darf keinen zweiten Lauf ausloesen")
        return 7

    if fehler:
        with pytest.raises(RuntimeError, match="Lauffehler"):
            ws._echt_start(ROUTINE, lauf)
    else:
        assert ws._echt_start(ROUTINE, lauf) == 7
    assert sk.vorfahr_halter_stellen() == ()
    ereignisse = [json.loads(z) for z in (verz / "ereignisse.jsonl").read_text(
        encoding="utf-8").splitlines()]
    einlass = [e for e in ereignisse if e["ereignis"] == "einlass"]
    assert len(einlass) == 1
    assert einlass[0]["stelle"] == "wecker" and einlass[0]["quelle"] == ROUTINE
    assert einlass[0]["rang"] == 6 and einlass[0]["grund"] == "frei"
    assert any(e["ereignis"] == "freigabe" for e in ereignisse)
    sperre, grund = ws._lauf_sperre(ROUTINE)
    try:
        assert sperre is not None and grund == "erworben"
    finally:
        ws.tor_metrik._sperre_freigeben(sperre)


def test_wecker_elternvorpruefung_ohne_einlass(ablage, monkeypatch):
    import startkoordination as sk
    monkeypatch.setattr(sk, "einlass", _nie_einlassen)
    assert ws._echt_start(ROUTINE, lambda: 7, mit_einlass=False) == 7


@pytest.mark.parametrize("torfehler", ["import", "eintritt"])
def test_wecker_torfehler_laut_weiter(ablage, monkeypatch, capsys, torfehler):
    import startkoordination as sk
    if torfehler == "import":
        monkeypatch.setitem(sys.modules, "startkoordination", None)
    else:
        def kaputt(*a, **kw):
            raise OSError("Tor nicht lesbar")
        monkeypatch.setattr(sk, "einlass", kaputt)
    laeufe = []
    assert ws._echt_start(ROUTINE, lambda: laeufe.append(1) or 7) == 7
    assert laeufe == [1]
    assert "Starttor gestoert" in capsys.readouterr().out


def test_echt_start_laeuft_und_gibt_die_sperre_frei(ablage):
    _marke(ablage, "2026-12-01T06:00:00+00:00", "2026-12-01T06:05:00+00:00")
    assert ws._echt_start(ROUTINE, lambda: 7) == 7
    # Die Sperre wurde freigegeben: ein zweiter Lauf bekommt sie wieder.
    assert ws._echt_start(ROUTINE, lambda: 8) == 8


def test_gestoerte_sperre_ohne_marke_laut_weiter(ablage, monkeypatch, capsys):
    monkeypatch.setattr(ws, "_lauf_sperre", lambda routine: (None, "gestoert"))
    aufgerufen = []
    assert ws._echt_start(ROUTINE, lambda: aufgerufen.append(1) or 7) == 7
    assert "läuft ohne Sperre weiter" in capsys.readouterr().out


@pytest.mark.parametrize("beobachter_fehler", [False, True])
def test_abgekoppelt_startet_kind_mit_ergebnis_block(ablage, monkeypatch, capsys, beobachter_fehler):
    import startkoordination as sk
    monkeypatch.setattr(sk, "einlass", _nie_einlassen)
    aufgerufe = []
    def popen(argv, **kw):
        aufgerufe.append((argv, kw))
        if "beobachten" in argv and beobachter_fehler:
            raise OSError("Test: Beobachter-Start verweigert")
        return type("P", (), {"pid": 4242})

    monkeypatch.setattr(subprocess, "Popen", popen)
    # Startzeit gefakt: sonst wuerde die echte PID 4242 abgefragt.
    monkeypatch.setattr(ws.prozess_kennung, "_pid_start_time_iso",
                        lambda pid: "2026-12-01T06:00:00+00:00")
    rc = ws.main([ROUTINE, ws.ABGEKOPPELT])
    aus = capsys.readouterr().out
    # #5262: zusaetzlich ein Beobachter; Routine-Start bleibt unveraendert.
    assert rc == 0 and len(aufgerufe) == 2
    argv, kwargs = aufgerufe[0]
    assert argv[0] == sys.executable and argv[-1] == ROUTINE
    assert kwargs["stdin"] == subprocess.DEVNULL
    assert kwargs["cwd"] == str(ws._REPO)  # Werkstatt-Wurzel (REPO_ROOT, sonst Hauptordner), nicht der __file__-Ort
    if sys.platform == "win32":
        import start_hilfe
        assert kwargs["creationflags"] == (start_hilfe.CREATE_NO_WINDOW
                                           | subprocess.CREATE_NEW_PROCESS_GROUP)
    assert "ERGEBNIS · %s · Exit 0 · abgekoppelt gestartet" % ROUTINE in aus
    log_zeile = [z for z in aus.splitlines() if z.startswith("abgekoppelt gestartet")][0]
    log_pfad = Path(log_zeile.split(" · Log ")[1])
    assert log_pfad.is_file()
    beobachter_argv, beobachter_kwargs = aufgerufe[1]
    assert beobachter_argv == [sys.executable, argv[1], "beobachten", str(log_pfad)]
    for name in ("stdin", "stderr", "cwd", "env", "creationflags"):
        assert beobachter_kwargs[name] == kwargs[name]
    assert beobachter_kwargs["stdout"].name == str(log_pfad.with_suffix(".beobachter.txt"))
    # Seitendatei neben dem Log: PID (selbst gesetzter Fake) + Startzeit des Kindes.
    seitendatei = log_pfad.with_name(log_pfad.stem + ".pid.json")
    # #5115 E4 (e), Abweichung mit Begruendung: der Eltern-Weg schreibt zusaetzlich die Kennung des Starts.
    daten = json.loads(seitendatei.read_text(encoding="utf-8"))
    assert isinstance(daten.pop("kennung"), str)
    assert daten == {"pid": 4242, "start": "2026-12-01T06:00:00+00:00"}
    if beobachter_fehler:
        assert "WARNUNG" in aus and "Beobachter nicht gestartet" in aus
    else:
        assert "WARNUNG" not in aus


def test_abgekoppelt_ohne_startzeit_startet_laut_weiter(ablage, monkeypatch, capsys):
    """Fall (h): Startzeit nicht lesbar -> laute Zeile, kein Tot-Urteil, Start laeuft weiter."""
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **kw: type("P", (), {"pid": 4242}))
    monkeypatch.setattr(ws.prozess_kennung, "_pid_start_time_iso", lambda pid: None)
    rc = ws.main([ROUTINE, ws.ABGEKOPPELT])
    aus = capsys.readouterr().out
    assert rc == 0
    assert "WARNUNG · %s · Startzeit von PID 4242 nicht lesbar" % ROUTINE in aus
    assert "abgekoppelt gestartet · %s · PID 4242 · Log " % ROUTINE in aus
    assert "ERGEBNIS · %s · Exit 0 · abgekoppelt gestartet" % ROUTINE in aus
    log_zeile = [z for z in aus.splitlines() if z.startswith("abgekoppelt gestartet")][0]
    log_pfad = Path(log_zeile.split(" · Log ")[1])
    assert log_pfad.is_file()
    assert not log_pfad.with_name(log_pfad.stem + ".pid.json").exists()


def test_abgekoppelt_ignoriert_verwaiste_marke_bei_freier_sperre(ablage, monkeypatch):
    _marke(ablage, "2020-01-01T00:00:00+00:00")
    starts = []
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **kw: starts.append(1)
                        or type("P", (), {"pid": 1}))
    assert ws.main([ROUTINE, ws.ABGEKOPPELT]) == 0
    assert starts == [1]


def test_abgekoppelt_lehnt_offenen_lauf_ab(ablage, monkeypatch, capsys):
    gestartet = []
    monkeypatch.setattr(subprocess, "Popen", lambda argv, **kw: gestartet.append(argv))
    sperre, _ = ws._lauf_sperre(ROUTINE)
    try:
        assert ws.main([ROUTINE, ws.ABGEKOPPELT]) == 0
    finally:
        ws.tor_metrik._sperre_freigeben(sperre)
    assert gestartet == []
    aus = capsys.readouterr().out
    assert "ABGELEHNT · %s" % ROUTINE in aus
    assert "abgekoppelt gestartet" not in aus


def test_main_abgekoppelt_verwirft_trocken(ablage, capsys):
    assert ws.main([ROUTINE, ws.ABGEKOPPELT, "--trocken"]) == ws.EXIT_AUFRUF
    assert "--trocken" in capsys.readouterr().err


def _nie_starten(*a, **kw):
    raise AssertionError("Probelauf läuft über die Sperre")


def test_main_echte_laeufe_nur_unter_der_sperre(ablage, monkeypatch):
    aufgerufe = []
    monkeypatch.setattr(ws, "_echt_start",
                        lambda routine, lauf, ausgabe=print: aufgerufe.append(routine) or 3)
    monkeypatch.setattr(ws, "starten", _nie_starten)
    assert ws.main([ROUTINE]) == 3 and aufgerufe == [ROUTINE]
    # Probelaufe nehmen an der Sperre nicht teil: sie laufen direkt über `starten`
    # (dort gesperrt, sichtbar am AssertionError).
    with pytest.raises(AssertionError, match="Probelauf läuft über die Sperre"):
        ws.main([ROUTINE, "--trocken"])
    assert ws.main([ROUTINE, "--nur-pruefen"]) == 3
    assert aufgerufe == [ROUTINE, ROUTINE]


def test_main_probelaufe_laufen_direkt_ueber_starten(ablage, monkeypatch):
    gestartet = []
    monkeypatch.setattr(ws, "starten", lambda routine, trocken, nur_pruefen=False:
                        gestartet.append((routine, trocken, nur_pruefen)) or 5)
    assert ws.main([ROUTINE, "--trocken"]) == 5
    assert ws.main([ROUTINE, "--nur-pruefen"]) == 5
    assert gestartet == [(ROUTINE, True, False), (ROUTINE, False, True)]


def test_nur_pruefen_wird_bei_belegter_sperre_abgelehnt(ablage, monkeypatch, capsys):
    gestartet = []
    monkeypatch.setattr(ws, "starten", lambda *a, **kw: gestartet.append(1))
    sperre, _ = ws._lauf_sperre(ROUTINE)
    try:
        assert ws.main([ROUTINE, "--nur-pruefen"]) == 0
    finally:
        ws.tor_metrik._sperre_freigeben(sperre)
    assert not gestartet and "ABGELEHNT" in capsys.readouterr().out


def test_main_gekapselte_laeufen_unter_der_sperre(ablage, monkeypatch):
    aufgerufe = []
    monkeypatch.setattr(ws, "_echt_start",
                        lambda routine, lauf, ausgabe=print: aufgerufe.append(routine) or 9)
    for routine in sorted(ws.GEKAPSELTE_ROUTINEN):
        assert ws.main([routine]) == 9
    assert aufgerufe == sorted(ws.GEKAPSELTE_ROUTINEN)
