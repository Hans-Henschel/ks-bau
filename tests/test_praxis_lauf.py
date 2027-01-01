"""#3236: echte Prozessgrenze, kein Netz und keine Modell-Aufrufe.

Naechster vorhandener Test: adapter_smoke._step_cli_run (Live-Smoke, kein
Unit-Test). Nur diese Tests fangen verlorene Stille-/Traceback-Erkennung und
mehrfachen Befund-Versand bei einem roten Praxis-Lauf.
V1: Mehrere echte Kinder noetig, weil genau Prozess-Ausgabe/Exit geprueft werden.
H6: Lebenszeichen-Stille ist die injizierte Zeitgrenze, stdin bleibt DEVNULL.
"""
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from scripts import praxis_lauf as pl
from scripts.start_hilfe import flags_verborgen
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_BEFUNDE = _ort_wurzeln.REL_BEFUNDE
_REL_BELEGE = _ort_wurzeln.REL_BELEGE

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter=(
        "Echte Unterprozesse belegen Lebenszeichen-Abbruch und Exit-Wertung; "
        "Mocks koennen diese Prozessgrenze nicht pruefen."
    ),
    zustaendig="#3236",
)


def kind(code, name="probe"):
    return pl.Schritt(name, [sys.executable, "-u", "-c", code])


def cli_welt(tmp_path, monkeypatch):
    """Nur Aufbau/Git-Grenze ersetzen; main, Schritte, Schreiben bleiben echt."""
    ticket = tmp_path / "3393"
    ticket.mkdir()
    basis = ticket / "_runtime"
    basis.mkdir()
    klon = basis / "3393"
    klon.mkdir()
    monkeypatch.chdir(ticket)

    def git(repo, *args):
        if args == ("rev-parse", "--show-toplevel"):
            return str(ticket)
        if args == ("branch", "--show-current"):
            return "ticket/3393-test"
        return "a" * 40

    monkeypatch.setattr(pl, "_git", git)
    monkeypatch.setattr(pl, "_klon_anlegen", lambda *a, **k: (klon, basis, "a" * 40))
    monkeypatch.setattr(pl, "eltern_python", lambda pid: None)   # deterministisch
    return klon, basis


@pytest.mark.parametrize("code,exits,gruen,grund", [
    ("print('ok')", frozenset({0}), True, ""),
    ("raise SystemExit(3)", frozenset({0}), False, "exit 3"),
    ("raise SystemExit(2)", frozenset({0, 2}), True, ""),
    ("print('Traceback (most recent call last)')", frozenset({0}), False, "Traceback"),
    ("import sys; sys.stderr.write('Traceback (most recent call last)')",
     frozenset({0}), False, "Traceback"),
])
def test_echter_prozess(code, exits, gruen, grund):
    schritt = kind(code)
    schritt.erwartete_exits = exits
    ergebnis = pl.fuehre_schritt(schritt, stille_max=10)
    assert ergebnis.gruen is gruen
    assert ergebnis.grund == grund
    assert ergebnis.dauer_s >= 0


def test_stille_beendet_echten_prozess():
    start = time.monotonic()
    ergebnis = pl.fuehre_schritt(kind("import time; time.sleep(30)"), stille_max=2)
    assert not ergebnis.gruen
    assert ergebnis.grund == "still seit 2 s"
    assert time.monotonic() - start < 15


@pytest.mark.skipif(os.name != 'nt', reason='Echter Windows-taskkill-Wettlauf')
def test_stille_mit_selbst_ende_im_kill_ist_kein_unbestaetigtes_ende(tmp_path, monkeypatch):
    """Fehler: rc=255 beim Selbst-Ende macht den echten Stille-Abbruch zufaellig rot.

    Naechster: test_stille_beendet_echten_prozess; nur hier wird Selbst-Ende
    innerhalb taskkill deterministisch ausgeloest. V1: echte Prozessgrenze.
    Deckel 10 s fuer lokale Prozessereignisse, kein neues Produktbudget.
    Kindseitiges Polling ist der steuerbare Testreiz, kein Test-sleep.
    """
    from scripts import prozess_kennung as pk
    from _prozess import LEBT, TOT, griffe_bis_testende, halte_kopie
    from _warten import warte_bis

    ende = tmp_path / 'ende'
    bereit = tmp_path / 'bereit'
    code = (
        'import subprocess,sys,time\nfrom pathlib import Path\n'
        "c=subprocess.Popen([sys.executable,'-c','import sys; sys.stdin.read()'],"
        'stdin=subprocess.PIPE)\n'
        f'Path({str(bereit)!r}).write_text(str(c.pid))\n'
        f'while not Path({str(ende)!r}).exists(): time.sleep(0.01)\n'
        'c.stdin.close()\nc.wait(timeout=10)\n'
    )
    original_kill = pl.kill_baum
    griffe = []
    with griffe_bis_testende():
        def taskkill(argv, **kwargs):
            assert argv[0] == 'taskkill'
            warte_bis(lambda: bereit.exists() and bereit.stat().st_size > 0,
                      10, 'Kind nicht bereit')
            for pid in (int(argv[-1]), int(bereit.read_text())):
                h = pk._win_handle(pid, pk._PROCESS_TERMINATE | pk._SYNCHRONIZE
                                   | pk._PROCESS_QUERY_LIMITED_INFORMATION)
                assert h, f'Kein Testgriff fuer PID {pid}'
                try:
                    griffe.append(halte_kopie(h))
                finally:
                    pk._win_api()['k'].CloseHandle(h)
                assert griffe[-1].zustand() == LEBT, griffe[-1].meldung()
            ende.touch()
            warte_bis(lambda: all(g.zustand() == TOT for g in griffe),
                      10, 'Baum hat sich nicht selbst beendet')
            return subprocess.CompletedProcess(argv, 255, b'',
                b'Von dieser Aufgabe wird momentan keine Instanz ausgefuehrt')

        def kill(proc, **kwargs):
            return original_kill(proc, run_fn=taskkill, **kwargs)

        monkeypatch.setattr(pl, 'kill_baum', kill)
        try:
            schritt = pl.Schritt('selbst-ende', [sys._base_executable, '-u', '-c', code])
            ergebnis = pl.fuehre_schritt(schritt, stille_max=0.5)
            assert griffe, 'Echter taskkill-Pfad nicht erreicht'
            assert not ergebnis.gruen
            assert ergebnis.grund == 'still seit 0.5 s', ergebnis.grund
        finally:
            ende.touch()
            for griff in griffe:
                griff.beenden(0)
                warte_bis(lambda g=griff: g.zustand() == TOT, 10, griff.meldung())


@pytest.mark.skipif(os.name != 'nt', reason='Echter Windows-Job mit verwaistem Enkel')
def test_stille_mit_ueberlebendem_nachkommen_bleibt_unbestaetigt(tmp_path, monkeypatch):
    """Fehler: toter Zwischenprozess versteckt einen lebenden Enkel beim Stille-Kill.

    Naechster: test_stille_beendet_echten_prozess; dort kein verwaister Enkel.
    V1/H6: echte Prozessgrenze, 60 s ruhender Testreiz, 10 s Ereignis-Deckel.
    """
    from scripts import prozess_kennung as pk
    from _prozess import LEBT, TOT, griffe_bis_testende, halte_kopie
    from _warten import warte_bis

    bereit = tmp_path / 'bereit'
    enkel = "import time; time.sleep(60)"
    zwischen = (
        'import subprocess,sys,time\nfrom pathlib import Path\n'
        # DETACHED_PROCESS verhindert conhost-Mitglieder; die strenge Anzahl bleibt (V7).
        f'c=subprocess.Popen([sys.executable,"-c",{enkel!r}],'
        'creationflags=subprocess.DETACHED_PROCESS)\n'
        f'Path({str(bereit)!r}).write_text(str(c.pid))\n'
        'time.sleep(60)\n'
    )
    code = (
        'import subprocess,sys,time\nfrom pathlib import Path\n'
        f'c=subprocess.Popen([sys.executable,"-c",{zwischen!r}],'
        'creationflags=subprocess.DETACHED_PROCESS)\n'
        f'Path({str(tmp_path / "zwischen")!r}).write_text(str(c.pid))\n'
        'time.sleep(60)\n'
    )
    original_kill = pl.kill_baum
    griffe = []
    with griffe_bis_testende():
        def kill(proc, **kwargs):
            pfade = (bereit, tmp_path / 'zwischen')
            warte_bis(lambda: all(p.exists() and p.stat().st_size > 0 for p in pfade),
                      10, 'Enkel oder Zwischenprozess nicht bereit')
            for pid in (proc.pid, int((tmp_path / 'zwischen').read_text()),
                        int(bereit.read_text())):
                h = pk._win_handle(pid, pk._PROCESS_TERMINATE | pk._SYNCHRONIZE
                                   | pk._PROCESS_QUERY_LIMITED_INFORMATION)
                assert h, f'Kein Testgriff fuer PID {pid}'
                try:
                    griffe.append(halte_kopie(h))
                finally:
                    pk._win_api()['k'].CloseHandle(h)
                assert griffe[-1].zustand() == LEBT, griffe[-1].meldung()
            griffe[1].beenden(0)
            warte_bis(lambda: griffe[1].zustand() == TOT, 10, griffe[1].meldung())
            # Zwischenprozess ist schon VOR kill_baum tot, nicht erst in taskkill.
            return original_kill(proc, run_fn=taskkill, **kwargs)

        def taskkill(argv, **kwargs):
            assert argv[0] == 'taskkill'
            griffe[0].beenden(0)
            warte_bis(lambda: griffe[0].zustand() == TOT, 10, griffe[0].meldung())
            assert griffe[-1].zustand() == LEBT, griffe[-1].meldung()
            return subprocess.CompletedProcess(argv, 255, b'', b'')

        monkeypatch.setattr(pl, 'kill_baum', kill)
        try:
            schritt = pl.Schritt('waise', [sys._base_executable, '-u', '-c', code])
            ergebnis = pl.fuehre_schritt(schritt, stille_max=0.5)
            assert griffe, 'Echter Kill-Pfad nicht erreicht'
            assert not ergebnis.gruen
            assert ergebnis.grund != 'still seit 0.5 s', ergebnis.grund
            assert '1 lebende Prozesse' in ergebnis.grund, ergebnis.grund
            assert griffe[-1].zustand() == LEBT, griffe[-1].meldung()
        finally:
            for griff in griffe:
                griff.beenden(0)
            for griff in griffe:
                warte_bis(lambda g=griff: g.zustand() == TOT, 10, griff.meldung())


@pytest.mark.skipif(os.name != 'nt', reason='Angehaltener Windows-Start mit Job')
@pytest.mark.parametrize('abbruchort', ['zuweisen', 'fortsetzen'])
def test_abbruch_vor_dem_fortsetzen_laesst_kein_angehaltenes_kind(monkeypatch, abbruchort):
    """Fehler: KeyboardInterrupt vor resume laesst das angehaltene Kind liegen.

    Naechster: test_fehlendes_programm_ist_rot; dort entsteht kein Kind.
    V1/H6: echter angehaltener Prozess ist die gepruefte Grenze; kein sleep.
    """
    import psutil
    from _prozess import LEBT, TOT, griffe_bis_testende, halte_kopie

    griffe = []
    zuweisen = pl.Job.prozess_zuweisen
    abbruch = KeyboardInterrupt('Start unterbrochen')

    def zuweisung(job, handle):
        griff = halte_kopie(handle)
        griffe.append(griff)
        assert griff.zustand() == LEBT, griff.meldung()
        if abbruchort == 'zuweisen':
            raise abbruch
        return zuweisen(job, handle)

    def fortsetzen(proc):
        raise abbruch

    monkeypatch.setattr(pl.Job, 'prozess_zuweisen', zuweisung)
    if abbruchort == 'fortsetzen':
        monkeypatch.setattr(psutil.Process, 'resume', fortsetzen)
    with griffe_bis_testende():
        try:
            with pytest.raises(KeyboardInterrupt) as gefangen:
                pl.fuehre_schritt(kind('pass'))
            assert gefangen.value is abbruch
            assert len(griffe) == 1
            assert griffe[0].zustand() == TOT, griffe[0].meldung()
        finally:
            for griff in griffe:
                assert griff.beenden(10000) == TOT, griff.meldung()


def test_bytes_ohne_zeilenumbruch_sind_lebenszeichen():
    # sleep erzeugt hier die gepruefte Ausgabe-Taktung, keine Synchronisation.
    ergebnis = pl.fuehre_schritt(kind(
        "import sys,time\nfor _ in range(12):\n sys.stderr.write('.'); "
        "sys.stderr.flush(); time.sleep(0.1)"), stille_max=0.8)
    assert ergebnis.gruen
    assert ergebnis.dauer_s > 0.8


def test_fehlendes_programm_ist_rot(tmp_path):
    ergebnis = pl.fuehre_schritt(pl.Schritt("fehlt", [str(tmp_path / "fehlt.exe")]))
    assert not ergebnis.gruen
    assert "Startfehler" in ergebnis.grund


@pytest.mark.parametrize("rot", [False, True])
def test_protokoll_und_genau_ein_versand_auch_nach_rot(rot):
    kommentare, befunde = [], []
    schritte = [kind("raise SystemExit(3)" if rot else "print('ok')", "eins"),
                kind("print('weiter')", "zwei")]
    ergebnis = pl.praxis_lauf(3393, schritte, commit="a" * 40, art="code",
        heute="2026-12-02", kommentar_fn=lambda *a: kommentare.append(a),
        befund_fn=lambda *a: befunde.append(a))
    assert ergebnis.gruen is not rot
    assert len(kommentare) == 1
    assert len(befunde) == int(rot)
    assert kommentare[0] == (3393, ergebnis.protokoll)
    assert len(ergebnis.schritte) == 2 and ergebnis.schritte[1].gruen
    status = "ROT" if rot else "GRUEN"
    assert ergebnis.protokoll.splitlines()[0] == (
        f"PRAXIS-LAUF {status} commit={'a' * 40} datum=2026-12-02 art=code")
    assert ergebnis.protokoll.splitlines()[-1].startswith("Gesamtdauer: ")
    assert pl.marke_lesen(ergebnis.protokoll) == {
        "gruen": not rot, "commit": "a" * 40, "datum": "2026-12-02", "art": "code"}


@pytest.mark.parametrize("text", ["", "anderer Text", "PRAXIS-LAUF GRUEN",
    f"PRAXIS-LAUF GRUEN commit={'a' * 40} datum=2026-02-30 art=code",
    f"PRAXIS-LAUF GRUEN commit={'a' * 40} datum=2026-12-02 art=code extra"])
def test_ungueltige_marke(text):
    assert pl.marke_lesen(text) is None


def test_papier_nur_grundlauf_und_rein(tmp_path):
    klon, basis = tmp_path / "3393", tmp_path
    schritte = pl.schritte_fuer("papier", 3393, klon, basis)
    assert [s.name for s in schritte] == ["wieder", "lage", "landen"]
    assert all(s.cwd == str(klon) for s in schritte)
    assert "--papier" in schritte[2].argv
    assert "--nur-pruefen" in schritte[2].argv
    assert schritte[2].erwartete_exits == frozenset({0})
    assert schritte[2].argv[-2:] == [str(klon.parent), "--papier"]
    assert not klon.exists() and list(tmp_path.iterdir()) == []


def test_praxis_gegencheck_laeuft_ueber_pi_nicht_opencode():
    # Pannenhilfe #1839: Pruefer ueber pi, nie ueber gesperrtes OpenCode (#575).
    schritte = pl.schritte_fuer("code", 3393, Path("klon"), Path("basis"))
    argv = next(s for s in schritte if s.name == "gegencheck").argv
    assert argv[argv.index("--pruefer-override") + 1] == "0=" + pl.PRAXIS_PI_PRUEFER
    assert pl.PRAXIS_PI_PRUEFER.startswith("pi:")
    assert not any(str(a).startswith("opencode") for a in argv)


def test_code_waehlt_alle_gemessenen_schritte():
    schritte = pl.schritte_fuer("code", 3393, Path("klon"), Path("basis"))
    assert [s.name for s in schritte] == [
        "wieder", "lage", "landen", "gegencheck", "cli_pong", "adapter_smoke"]
    assert "--pruef-art" in schritte[3].argv and "smoke" in schritte[3].argv
    assert str(Path("klon/_runtime/gegencheck.txt")) in schritte[3].argv
    assert "--anlass" in schritte[4].argv and "smoke" in schritte[4].argv
    assert schritte[-1].argv[-1] == "--dry"
    with pytest.raises(ValueError):
        pl.schritte_fuer("falsch", 3393, Path("klon"), Path("basis"))


def test_leere_schrittmenge_ist_kein_gruener_beleg():
    with pytest.raises(ValueError, match="ohne Schritte"):
        pl.praxis_lauf(3393, [], commit="a" * 40, art="papier",
                       kommentar_fn=None, befund_fn=None)


def test_kommentar_auch_bei_befund_ausfall():
    kommentare = []

    def befund(nr, text):
        raise OSError("Befund-Werkzeug fehlt")

    with pytest.raises(OSError, match="Befund-Werkzeug fehlt"):
        pl.praxis_lauf(3393, [kind("raise SystemExit(1)")], commit="a" * 40,
            art="papier", befund_fn=befund,
            kommentar_fn=lambda *args: kommentare.append(args))
    assert len(kommentare) == 1
    assert pl.marke_lesen(kommentare[0][1])["gruen"] is False


@pytest.mark.parametrize("ausgabe,gruen", [
    ('{"raw_output":"PONG","meta":{"returncode":0}}', True),
    ('{"raw_output":"","meta":{"returncode":0}}', False),
    ('{"raw_output":"PONG","meta":{"returncode":3}}', False),
    ("kein JSON", False),
])
def test_pong_pruefer_faehrt_entrypoint_und_prueft_json(tmp_path, ausgabe, gruen):
    skript = tmp_path / "cli_probe.py"
    skript.write_text(f"print({ausgabe!r})\nraise SystemExit(0)\n", encoding="utf-8")
    ergebnis = pl.fuehre_schritt(pl.Schritt("cli_pong",
        [sys.executable, "-u", "-c", pl._PONG_PRUEFER, str(skript), "run"]), stille_max=10)
    assert ergebnis.gruen is gruen


def test_pong_pruefer_verlangt_genau_pong(tmp_path):
    """Naechster: test_pong_pruefer_faehrt_entrypoint_und_prueft_json.

    Nur hier werden nicht-leere falsche Antworten und Zusatztext abgelehnt;
    Leerraum und Gross-/Kleinschreibung bleiben erlaubt. V1: echter Prozess
    prueft den eingebetteten Entry-Point; keine Modell- oder Netz-Aufrufe.
    """
    import json

    skript = tmp_path / "cli_probe.py"
    for antwort in ("irgendwas", "PONG extra", "PONG\nPONG", "  pOnG\n"):
        ausgabe = json.dumps({"raw_output": antwort, "meta": {"returncode": 0}})
        skript.write_text(f"print({ausgabe!r})\n", encoding="utf-8")
        e = pl.fuehre_schritt(pl.Schritt("cli_pong", [
            sys.executable, "-u", "-c", pl._PONG_PRUEFER, str(skript), "run"
        ]), stille_max=10)
        assert e.gruen is (antwort.strip().upper() == "PONG"), antwort
        if not e.gruen:
            assert e.exit_code != 0 and e.grund


def test_cli_rot_exit_1_ohne_externe_versandwege(tmp_path, monkeypatch, capsys):
    _klon, basis = cli_welt(tmp_path, monkeypatch)
    monkeypatch.setattr(pl, "schritte_fuer", lambda *a, **k: [kind("raise SystemExit(3)")])

    def verboten(*a, **k):
        pytest.fail("--kein-kommentar/--kein-befund hat die Grenze nicht gesperrt")

    monkeypatch.setattr(pl, "_kommentar", verboten)
    monkeypatch.setattr(pl, "_befund", verboten)
    assert pl.main(["3393", "--kein-kommentar", "--kein-befund"]) == 1
    assert "PRAXIS-LAUF ROT" in capsys.readouterr().out
    assert pl.marke_lesen((basis / "protokoll.txt").read_text(encoding="utf-8"))["gruen"] is False


@pytest.mark.parametrize("unsauber", [False, True])
def test_wegwerf_standort_mit_echtem_git(tmp_path, monkeypatch, unsauber):
    """Naechster Test: test_papier_nur_grundlauf_und_rein prueft nur argv.

    Nur dieser faengt Einzelklon statt Standort, fehlendes longpaths und
    Weiterlaufen nach unsauberem Checkout. Git bleibt echt; nur die Netzgrenze
    (GitHub-URL/fetch) zeigt auf einen lokalen Bestand. 30 s pro Git-Aufruf:
    technische Testgrenze, Ueberschreitung ist rot (H6).
    """
    def git(repo, *args):
        return subprocess.run(["git", "-C", str(repo), *args], check=True,
            capture_output=True, text=True, encoding="utf-8",
            stdin=subprocess.DEVNULL, timeout=30,
            creationflags=flags_verborgen()).stdout.strip()

    haupt = tmp_path / "quelle"
    haupt.mkdir()
    git(haupt, "init")
    git(haupt, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
        "commit", "--allow-empty", "-m", "Basis")
    commit = git(haupt, "rev-parse", "HEAD")
    git(haupt, "update-ref", "refs/remotes/origin/main", commit)
    ticket = tmp_path / "quelle.worktrees/3393"
    git(haupt, "worktree", "add", "-b", "ticket/3393-test", str(ticket), commit)
    vorher = git(haupt, "worktree", "list", "--porcelain")
    echt = pl._git

    def netzgrenze(repo, *args):
        if args == ("remote", "get-url", "origin"):
            return "https://github.com/test/probe"
        if args == ("fetch", "origin", "main"):
            assert Path(repo).name == "haupt"
            assert Path(repo).is_relative_to(ticket / "_runtime")
            echt(repo, "update-ref", "refs/remotes/origin/main", commit)
            return ""
        if unsauber and args == ("status", "--porcelain"):
            # Reale Stoerung genau vor der Sauberkeitspruefung.
            (Path(repo) / "unerwartet.txt").write_text("Stoerung", encoding="utf-8")
        return echt(repo, *args)

    monkeypatch.setattr(pl, "_git", netzgrenze)
    if unsauber:
        monkeypatch.chdir(ticket)
        assert pl.main(["3393", "--kein-kommentar", "--kein-befund"]) == 1
        protokolle = list((ticket / "_runtime/praxis_lauf").glob("*/protokoll.txt"))
        assert len(protokolle) == 1
        text = protokolle[0].read_text(encoding="utf-8")
        assert "aufbau" in text and "nicht sauber" in text
    else:
        klon, basis, stand = pl._klon_anlegen(ticket, 3393)
        assert klon == basis / "haupt.worktrees/3393"
        assert stand == commit == git(klon, "rev-parse", "HEAD")
        assert git(klon, "config", "--get", "core.longpaths") == "true"
        assert git(klon, "status", "--porcelain") == ""
        common = Path(git(klon, "rev-parse", "--path-format=absolute", "--git-common-dir"))
        assert common.resolve() == (basis / "haupt/.git").resolve()
        assert not basis.is_relative_to(haupt)
    assert git(haupt, "worktree", "list", "--porcelain") == vorher


@pytest.mark.parametrize("fall,veraltet", [
    ("zweig_ohne_main_aenderung", True),      # #4191: main aenderte praxis_lauf.py, das Ticket nicht
    ("zweig_auf_main", False),                # Ticket traegt die neue Fassung
    ("zweig_aendert_selbst", False),          # Ticket baut praxis_lauf.py selbst um (z.B. dieses Fix-Ticket)
])
def test_veralteter_aufrufer_endet_vor_dem_klon_laut(tmp_path, monkeypatch, fall, veraltet):
    """Gefangener Fehler (#5128, Befund 179-t4191): Ein Ticket-Zweig ohne die neue praxis_lauf.py von
    main startete den Lauf mit alten Befehlen (ohne `--ohne-projekt`) gegen den neuen Klon: Fremd-Weg,
    zweiter Mangel, Lauf rot. Naechster Test: test_wegwerf_standort_mit_echtem_git (nur Standort/Sauberkeit,
    kein Versionsabgleich). Git bleibt echt, nur die Netzgrenze (fetch) zeigt auf den lokalen Bestand."""
    def git(repo, *args):
        return subprocess.run(["git", "-C", str(repo), "-c", "user.name=Test", "-c", "user.email=t@example.invalid",
            *args], check=True, capture_output=True, text=True, encoding="utf-8",
            stdin=subprocess.DEVNULL, timeout=30, creationflags=flags_verborgen()).stdout.strip()

    quelle = tmp_path / "quelle"
    quelle.mkdir()
    git(quelle, "init", "-b", "main")
    datei = "scripts/praxis_lauf.py"

    def schreiben(wurzel, text, meldung):
        (wurzel / datei).parent.mkdir(exist_ok=True)
        (wurzel / datei).write_text(text, encoding="utf-8", newline="\n")
        git(wurzel, "add", datei)
        git(wurzel, "commit", "-m", meldung)

    schreiben(quelle, "alt\n", "Basis")
    basis_commit = git(quelle, "rev-parse", "HEAD")
    ticket = tmp_path / "quelle.worktrees/3393"
    git(quelle, "worktree", "add", "-b", "ticket/3393-test", str(ticket), basis_commit)
    schreiben(quelle, "neu\n", "main aendert praxis_lauf.py")
    main_commit = git(quelle, "rev-parse", "HEAD")
    git(quelle, "update-ref", "refs/remotes/origin/main", main_commit)
    if fall == "zweig_auf_main":
        git(ticket, "merge", "--ff-only", main_commit)
    elif fall == "zweig_aendert_selbst":
        schreiben(ticket, "eigen\n", "Ticket baut praxis_lauf.py um")
    echt = pl._git

    def netzgrenze(repo, *args):
        if args == ("remote", "get-url", "origin"):
            return "https://github.com/test/probe"
        if args == ("fetch", "origin", "main"):
            echt(repo, "update-ref", "refs/remotes/origin/main", main_commit)
            return ""
        return echt(repo, *args)

    monkeypatch.setattr(pl, "_git", netzgrenze)
    if veraltet:
        with pytest.raises(ValueError, match="veraltet.*git rebase origin/main"):
            pl._klon_anlegen(ticket, 3393)
        basis = next((ticket / "_runtime/praxis_lauf").iterdir())
        assert not (basis / "haupt.worktrees").exists(), "kein Klon-Worktree vor dem Abbruch"
    else:
        klon, _basis, commit = pl._klon_anlegen(ticket, 3393)
        assert commit == main_commit == git(klon, "rev-parse", "HEAD")


def test_lande_mangel_ist_kein_gruener_abschluss(tmp_path):
    """Naechster: test_echter_prozess; nur hier wird die echte Schrittwahl geprueft."""
    schritt = pl.schritte_fuer("papier", 3393, tmp_path, tmp_path)[2]
    schritt.argv = [sys.executable, "-c", "print('Mangel gefunden: 5'); raise SystemExit(2)"]
    ergebnis = pl.praxis_lauf(3393, [schritt], commit="a" * 40, art="papier",
        kommentar_fn=lambda *a: None, befund_fn=lambda *a: None)
    assert not ergebnis.gruen
    assert "landen · exit 2" in ergebnis.protokoll
    assert "ROT: landen exit 2" in ergebnis.protokoll
    assert "Mangel gefunden: 5" in ergebnis.protokoll


def test_prompt_schreibfehler_hat_rote_marke(tmp_path, monkeypatch, capsys):
    """Naechster: test_cli_rot_exit_1; nur hier scheitert der Aufbau nach dem Klon."""
    _klon, basis = cli_welt(tmp_path, monkeypatch)
    schreiben = pl._schreiben

    def promptfehler(pfad, text):
        if Path(pfad).name == "gegencheck.txt":
            raise OSError("Probe: kein Schreibrecht")
        schreiben(pfad, text)

    monkeypatch.setattr(pl, "_schreiben", promptfehler)
    assert pl.main(["3393", "--kein-kommentar", "--kein-befund"]) == 1
    assert "kein Schreibrecht" in capsys.readouterr().out
    assert not pl.marke_lesen((basis / "protokoll.txt").read_text(encoding="utf-8"))["gruen"]


@pytest.mark.parametrize("anzahl,uebergabe,extra,gruen", [
    (1, True, "", True), (2, True, "Audit fehlt", False),
    (1, False, "Audit fehlt", False), (0, True, "", False),
])
def test_landen_exit2_nur_genau_erwarteter_mangel(tmp_path, anzahl, uebergabe, extra, gruen):
    """Naechster: test_lande_mangel; zusaetzlich Positivfall und fremder Mangel."""
    text = (f"Uebergabe fehlt: {tmp_path / 'Uebergabe.md'} - `landen <nr>` legt sie an"
            if uebergabe else extra)
    if anzahl == 2:
        text += "\n" + extra
    code = (f"import sys; print({text!r}); "
            f"print('Mangel gefunden: {anzahl} - nichts geaendert, keine Landung.', file=sys.stderr); "
            "raise SystemExit(2)")
    schritt = pl.schritte_fuer("papier", 3393, tmp_path, tmp_path)[2]
    schritt.argv = kind(code).argv
    e = pl.fuehre_schritt(schritt, stille_max=10)
    assert e.exit_code == 2 and e.gruen is gruen
    if not gruen:
        assert " ".join(text.splitlines()) in e.grund


def _landen_probe_mit_maengeln(tmp_path, maengel, hinweise=""):
    # V1: Die echte Prozess-Ausgabe/Exit-Grenze ist hier das Gepruefte.
    text = hinweise + "\n".join(z for z in maengel if not z.startswith("ABBRUCH"))
    stderr = "HINWEIS: Prüf-Kommentare gelesen\n" + "\n".join(
        z for z in maengel if z.startswith("ABBRUCH"))
    code = ("import sys; sys.stdout.reconfigure(encoding='utf-8'); "
            "sys.stderr.reconfigure(encoding='utf-8'); "
            f"print({text!r}); print({stderr!r}, file=sys.stderr); "
            f"print('Mangel gefunden: {len(maengel)} - nichts geaendert, keine Landung.', "
            "file=sys.stderr); raise SystemExit(2)")
    schritt = pl.schritte_fuer("papier", 3393, tmp_path, tmp_path)[2]
    schritt.argv = kind(code).argv
    kommentare, akten = [], []
    ergebnis = pl.praxis_lauf(3393, [schritt], commit="a" * 40, art="papier",
        kommentar_fn=lambda nr, text: kommentare.append(text),
        befund_fn=lambda nr, text: akten.append(text))
    assert kommentare == [ergebnis.protokoll]
    assert akten == ([] if ergebnis.gruen else [ergebnis.protokoll])
    return ergebnis


def _landen_erwartete_maengel(tmp_path, anzahl=1):
    from scripts import ticket_sitzung as ts

    kommentar = ts.pruef_zeilen.baue_kommentar(
        station="audit", pruef_kennung="probe", fingerabdruck="d" * 64,
        plan_paare=[("plan.md", "e" * 64)], urteile=[("fremd/modell", "GO")],
        fundstelle="bericht.md", einwaende=["keine"])
    urls = [f"https://example.invalid/issuecomment-{i + 1}" for i in range(anzahl)]
    maengel = ts._pruefkommentar_maengel(
        [{"body": kommentar, "url": url} for url in urls], 3393)
    assert len(maengel) == anzahl
    return ([f"Uebergabe fehlt: {tmp_path / 'Uebergabe.md'}"
             " - `landen <nr>` legt sie an", *maengel], urls)


@pytest.mark.parametrize("anzahl", [1, 2])
def test_landen_nur_fuellstand_offen_ist_gruen_mit_hinweis(tmp_path, anzahl):
    """Faengt: offene Fuellstaende in einem/mehreren echten Pruef-Kommentaren werden rot."""
    maengel, _ = _landen_erwartete_maengel(tmp_path, anzahl)
    e = _landen_probe_mit_maengeln(tmp_path, maengel,
                                   hinweise="Hinweis: kein Beispiel-Vergleich\nVortest läuft am PR\n")
    assert e.gruen and e.schritte[0].exit_code == 2
    assert e.schritte[0].grund == ("gruen · Hinweis: Füllstand offen im Prüf-Kommentar "
                                  + ", ".join(str(i + 1) for i in range(anzahl)))


def test_landen_fuellstand_und_weiterer_mangel_ist_rot(tmp_path):
    """Faengt: echter Mangel wird durch Fuellstand freigegeben oder hinter Hinweisen abgeschnitten."""
    maengel, _ = _landen_erwartete_maengel(tmp_path)
    mangel = "Audit fehlt: Bericht nicht vorhanden"
    e = _landen_probe_mit_maengeln(tmp_path, [*maengel, mangel],
                                   hinweise=("Hinweis: " + "x" * 600 + "\n") * 2)
    assert not e.gruen
    assert e.schritte[0].grund.startswith("landen exit 2, unerwartete Maengel: " + mangel)
    assert mangel in e.schritte[0].grund and mangel in e.protokoll


@pytest.mark.parametrize("marke", [
    "Router-Urteil: offen",
    "Füllstand: offen (Router misst am Stopp)",
])
def test_landen_offenes_router_urteil_ist_rot(tmp_path, marke):
    """Faengt: offene Marken in Uebergabe werden wie Fuellstand im Pruef-Kommentar erwartet."""
    uebergabe = (f"Uebergabe fehlt: {tmp_path / 'Uebergabe.md'}"
                 " - `landen <nr>` legt sie an")
    from scripts import ticket_sitzung as ts

    (tmp_path / "Uebergabe.md").write_text(marke + "\n", encoding="utf-8")
    maengel = ts._offene_marken_maengel(tmp_path, tmp_path, [], [], 3393)
    assert len(maengel) == 1
    e = _landen_probe_mit_maengeln(tmp_path, [uebergabe, *maengel])
    assert not e.gruen
    assert e.schritte[0].grund.startswith(
        "landen exit 2, unerwartete Maengel: " + maengel[0][:pl.FEHLZEILE_MAX - 1])


@pytest.mark.parametrize("anzahl", [1, 2])
def test_landen_hinweis_zeile_sperrt_schliessen_nicht(tmp_path, anzahl):
    """Faengt: der Spiegel-Leser verwirft den echten gruenen Hinweis oder erlaubt freien Text."""
    from scripts import schliessen_gegenprobe as sg

    maengel, _ = _landen_erwartete_maengel(tmp_path, anzahl)
    e = _landen_probe_mit_maengeln(tmp_path, maengel)
    assert sg._praxis_gruen(e.protokoll)
    assert not sg._praxis_gruen(e.protokoll.replace(
        "Prüf-Kommentar 1", "Prüf-Kommentar 1 freier Text"))


def test_adapter_abwahl_ist_im_protokoll(tmp_path):
    """Naechster: test_code_waehlt; nur hier Abwahl mit sichtbarem Grund."""
    schritte = pl.schritte_fuer("code", 3393, tmp_path, tmp_path, mit_adapter_smoke=False)
    e = pl.praxis_lauf(3393, schritte[-1:], commit="a" * 40, art="code",
        kommentar_fn=lambda *a: None, befund_fn=lambda *a: None)
    assert "ABGEWAEHLT: --ohne-adapter-smoke" in e.protokoll
    assert e.gruen
    assert not pl.schritte_fuer("code", 3393, tmp_path, tmp_path,
                               mit_adapter_smoke=True)[-1].abwahl


@pytest.mark.parametrize("fehler", [RuntimeError("Probe"), SystemExit(127), KeyboardInterrupt()])
def test_schritt_ausnahme_hat_rotes_protokoll(monkeypatch, fehler):
    """Naechster: test_protokoll_und_genau_ein_versand; Ausnahme statt Exit."""
    def scheitert(*a):
        raise fehler

    monkeypatch.setattr(pl, "fuehre_schritt", scheitert)
    kommentare, befunde = [], []
    e = pl.praxis_lauf(3393, [kind("", "adapter_smoke")], commit="a" * 40, art="code",
        kommentar_fn=lambda *a: kommentare.append(a), befund_fn=lambda *a: befunde.append(a))
    assert not e.gruen and type(fehler).__name__ in e.protokoll
    assert len(kommentare) == len(befunde) == 1
    assert "adapter_smoke" in e.protokoll


def test_unbestaetigter_kill_ist_rot(monkeypatch):
    """Naechster: test_stille; nur hier wird die Kill-Quittung gestoert.

    Echter Baum-Kill bleibt aktiv, keine Test-Kinder werden zurueckgelassen.
    """
    from types import SimpleNamespace
    echt = pl.kill_baum

    # Signatur folgt dem optionalen Job-Argument; Quittungs-Pruefungen unveraendert.
    def quittung(proc, job=None):
        echt(proc)
        return SimpleNamespace(voll_bestaetigt=False, grund="Probe-Quittung fehlt")

    monkeypatch.setattr(pl, "kill_baum", quittung)
    e = pl.fuehre_schritt(kind("import time; time.sleep(30)"), stille_max=0.5)
    assert not e.gruen and "Probe-Quittung fehlt" in e.grund


def test_blockierter_ausgabekanal_stoppt_stillepruefung_nicht(monkeypatch):
    """Naechster: test_stille; blockiert die echte Weiterleitungsgrenze.

    V1: echtes Kind noetig, um Rohr-Lesen gegen blockierten Sink zu pruefen.
    """
    frei, begonnen, fertig = threading.Event(), threading.Event(), threading.Event()

    class Sink:
        def write(self, text):
            begonnen.set()
            frei.wait(15)  # Test-Sicherheitsgrenze, kein Produkt-Limit.
            fertig.set()

        def flush(self):
            pass

    monkeypatch.setattr(pl.sys, "stdout", Sink())
    try:
        e = pl.fuehre_schritt(kind("import time; print('Probe'); time.sleep(30)"), stille_max=1)
        assert begonnen.is_set()
        assert not e.gruen and "still seit 1 s" in e.grund
        assert "Weiterleitung nicht abgeschlossen" in e.grund
    finally:
        frei.set()
        assert fertig.wait(15), "Weiterleitungs-Thread blieb blockiert"


def test_befund_argumente_gegen_echten_parser_und_koerperform(tmp_path, monkeypatch):
    """Naechster: Beispiel-Callback-Test; nur hier echter _befund/Parser/Formvertrag.

    Die einzige ersetzte Grenze ist der schreibende befunde-Kindprozess.
    """
    from scripts import befunde
    aufrufe = []

    def pruefen(schritt):
        args = befunde.baue_parser().parse_args(schritt.argv[5:])
        aufrufe.append(args)
        assert args.akte == "ticketweg" and args.typ == "P"
        koerper = Path(args.koerper_datei).read_text(encoding="utf-8")
        zeilen = koerper.splitlines()
        for feld in ("Technik", "Laie"):
            assert sum(bool(befunde.GRAPH_FELDER[feld].match(z)) for z in zeilen) == 1
        assert not any(z.startswith(("## ", "**Datum", "**Typ:**")) for z in zeilen)
        assert "kein PR" in koerper and "PRAXIS-LAUF ROT" in koerper
        return pl.SchrittErgebnis("befund", 0, 0, True, "")

    monkeypatch.setattr(pl, "fuehre_schritt", pruefen)
    pl._befund(3393, "PRAXIS-LAUF ROT", ticket=tmp_path, basis=tmp_path)
    assert len(aufrufe) == 1


def test_versandfehler_macht_auch_gruenes_protokoll_rot(tmp_path, monkeypatch, capsys):
    """Naechster: test_kommentar_auch_bei_befund_ausfall; main speichert Versand-Rot."""
    _klon, basis = cli_welt(tmp_path, monkeypatch)
    monkeypatch.setattr(pl, "schritte_fuer", lambda *a, **k: [kind("print('ok')")])

    def kommentar(*a):
        raise RuntimeError("Kommentar-Probe")

    monkeypatch.setattr(pl, "_kommentar", kommentar)
    assert pl.main(["3393", "--kein-befund"]) == 1
    text = (basis / "protokoll.txt").read_text(encoding="utf-8")
    assert not pl.marke_lesen(text)["gruen"]
    assert "versand_kommentar" in text and "Kommentar-Probe" in text
    assert "PRAXIS-LAUF ROT" in capsys.readouterr().out


def test_sigterm_als_roter_schritt_und_handler_zurueckgebaut(tmp_path, monkeypatch):
    """Naechster: test_schritt_ausnahme; nur hier main-Signalweg und Rueckbau."""
    import signal
    _klon, basis = cli_welt(tmp_path, monkeypatch)
    vorher = signal.getsignal(signal.SIGTERM)
    monkeypatch.setattr(pl, "schritte_fuer", lambda *a, **k: [kind("", "signal_probe")])

    def signal_probe(*a):
        signal.raise_signal(signal.SIGTERM)

    monkeypatch.setattr(pl, "fuehre_schritt", signal_probe)
    assert pl.main(["3393", "--kein-kommentar", "--kein-befund"]) == 1
    text = (basis / "protokoll.txt").read_text(encoding="utf-8")
    assert "Signal" in text and "signal_probe" in text
    assert not pl.marke_lesen(text)["gruen"]
    assert signal.getsignal(signal.SIGTERM) == vorher


@pytest.mark.parametrize("kanal", ["Protokoll", "Kommentar"])
def test_versandfehler_bei_gruen_legt_keinen_werkzeugbefund_an(
        tmp_path, monkeypatch, capsys, kanal):
    """Naechster: test_versandfehler_macht_auch_gruenes_protokoll_rot.

    Nur hier bleibt der Befund-Kanal aktiv, auch beim ersten Protokollfehler.
    """
    _klon, basis = cli_welt(tmp_path, monkeypatch)
    monkeypatch.setattr(pl, "schritte_fuer", lambda *a, **k: [kind("print('ok')")])
    befunde = []
    monkeypatch.setattr(pl, "_befund", lambda *a, **k: befunde.append(a))
    schreiben = pl._schreiben
    versuche = []

    def protokoll(pfad, text):
        if Path(pfad).name == "protokoll.txt":
            versuche.append(text)
            if kanal == "Protokoll" and len(versuche) == 1:
                raise OSError("Protokoll-Probe")
        schreiben(pfad, text)

    def kommentar(*a):
        if kanal == "Kommentar":
            raise OSError("Kommentar-Probe")

    monkeypatch.setattr(pl, "_schreiben", protokoll)
    monkeypatch.setattr(pl, "_kommentar", kommentar)
    assert pl.main(["3393"]) == 1
    assert befunde == []
    text = (basis / "protokoll.txt").read_text(encoding="utf-8")
    assert not pl.marke_lesen(text)["gruen"]
    assert f"{kanal}-Probe" in text
    ausgabe = capsys.readouterr()
    assert f"{kanal}-Probe" in ausgabe.out and f"{kanal}-Probe" in ausgabe.err


@pytest.mark.parametrize("art,adapter,status", [
    ("code", True, "Standard"),
    ("code", False, "ABGEWAEHLT: --ohne-adapter-smoke"),
    ("papier", True, "nicht im Papier-Grundlauf"),
])
def test_cli_adapter_hinweis_folgt_wahl_und_verweist_auf_beleg(
        tmp_path, monkeypatch, capsys, art, adapter, status):
    """Naechster: test_adapter_abwahl_ist_im_protokoll; hier Start-Ausgabe von main."""
    cli_welt(tmp_path, monkeypatch)
    monkeypatch.setattr(pl, "schritte_fuer", lambda *a, **k: [kind("print('ok')")])
    assert pl.main(["3393", "--art", art, "--kein-kommentar", "--kein-befund",
                    "--mit-adapter-smoke" if adapter else "--ohne-adapter-smoke"]) == 0
    ausgabe = capsys.readouterr().out
    assert f"adapter_smoke --dry: {status}" in ausgabe
    assert f"{_REL_BELEGE}/sys-test-reno-01/praxislauf_adapter_smoke_d6_2026-12-02.md" in ausgabe
    assert "gemessen 1.890 s" not in ausgabe


@pytest.mark.parametrize("text", ["\n", "\r\n", "\n\n", " \t\n"])
def test_reine_zeilenumbrueche_sind_keine_marke(text):
    """Naechster: test_ungueltige_marke; hier leere externe Kommentar-Zeilen."""
    assert pl.marke_lesen(text) is None


def test_abgewiesene_verknuepfung_schreibt_nicht_in_fremden_ordner(
        tmp_path, monkeypatch, capsys):
    """Naechster: test_wegwerf_standort; nur hier main nach Standort-Ablehnung.

    Echte Verknuepfung, keine Attrappe der Sicherheitspruefung; kein Netz.
    """
    import os

    ticket = tmp_path / "3393"
    runtime = ticket / "_runtime"
    runtime.mkdir(parents=True)
    fremd = tmp_path / "fremd"
    fremd.mkdir()
    verknuepfung = runtime / "praxis_lauf"
    if sys.platform == "win32":
        import _winapi
        _winapi.CreateJunction(str(fremd), str(verknuepfung))
    else:
        os.symlink(fremd, verknuepfung, target_is_directory=True)
    monkeypatch.chdir(ticket)

    def git(repo, *args):
        if args == ("rev-parse", "--show-toplevel"):
            return str(ticket)
        if args == ("branch", "--show-current"):
            return "ticket/3393-test"
        if args == ("rev-parse", "--path-format=absolute", "--git-common-dir"):
            return str(tmp_path / "haupt/.git")
        if args == ("rev-parse", "refs/remotes/origin/main"):
            return "a" * 40
        pytest.fail(f"Unerwarteter Git-Aufruf nach Standort-Ablehnung: {args}")

    monkeypatch.setattr(pl, "_git", git)
    assert pl.main(["3393", "--kein-kommentar"]) == 1
    assert list(fremd.iterdir()) == []
    ausgabe = capsys.readouterr()
    assert "Wegwerf-Standort" in ausgabe.out
    assert "Kein sicherer Laufordner" in ausgabe.err


@pytest.mark.parametrize("origin", [None, "ungueltige-url"])
def test_originfehler_hat_laufordner_und_befundkoerper(
        tmp_path, monkeypatch, origin):
    """Naechster: test_prompt_schreibfehler; hier Aufbau vor dem Klonen kaputt."""
    ticket = tmp_path / "3393"
    ticket.mkdir()
    monkeypatch.chdir(ticket)

    def git(repo, *args):
        if args == ("rev-parse", "--show-toplevel"):
            return str(ticket)
        if args == ("branch", "--show-current"):
            return "ticket/3393-test"
        if args == ("rev-parse", "--path-format=absolute", "--git-common-dir"):
            return str(tmp_path / "haupt/.git")
        if args == ("rev-parse", "refs/remotes/origin/main"):
            return "a" * 40
        if args == ("remote", "get-url", "origin"):
            if origin is None:
                raise ValueError("origin fehlt")
            return origin
        pytest.fail(f"Unerwarteter Git-Aufruf bei origin-Fehler: {args}")

    monkeypatch.setattr(pl, "_git", git)
    aufrufe = []

    def befund_schritt(schritt):
        # Nur die externe Schreibgrenze ersetzen; der Koerper muss real existieren.
        aufrufe.append(schritt)
        koerper = Path(schritt.argv[-1])
        assert koerper.is_file()
        assert "aufbau" in koerper.read_text(encoding="utf-8")
        return pl.SchrittErgebnis("befund", 0, 0, True, "")

    monkeypatch.setattr(pl, "fuehre_schritt", befund_schritt)
    assert pl.main(["3393", "--kein-kommentar"]) == 1
    assert len(aufrufe) == 1
    protokolle = list((ticket / "_runtime/praxis_lauf").glob("*/protokoll.txt"))
    assert len(protokolle) == 1
    assert "origin" in protokolle[0].read_text(encoding="utf-8")


def test_ort_gegencheck_prompt_liegt_im_wegwerf_ort_aus_wurzeln(monkeypatch):
    """Faengt: der Praxis-Lauf bildet den Wegwerf-Ort mit eigenem Literal neben `wurzeln.RUNTIME_ORDNER`."""
    monkeypatch.setattr(pl.wurzeln, "RUNTIME_ORDNER", "_probe_runtime")
    schritte = pl.schritte_fuer("code", 3393, Path("klon"), Path("basis"))
    assert str(Path("klon/_probe_runtime/gegencheck.txt")) in schritte[3].argv


# ---------------------------------------------------------------------------
# #4204: Auftraggeber, Aufraeumen, Reste. Echte Kinder/Prozesse; nur die
# Git-/Netz-Grenze und die Prozess-Auskunft im Fake-Kettentest sind ersetzt.
# Nicht gefangen: das echte Beenden von claude.exe (ungemessen, Ersatz-Exe).
# ---------------------------------------------------------------------------
@pytest.fixture(autouse=True)
def _auftraggeber_sauber():
    pl._ag_setzen(None)
    yield
    pl._ag_setzen(None)


def _lebender_auftraggeber():
    proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"],
                            stdin=subprocess.DEVNULL, creationflags=flags_verborgen())
    start = pl.pk._pid_start_time_iso(proc.pid)
    assert start is not None
    return proc, {"pid": proc.pid, "start": start, "name": "probe", "weg": "test"}


def _toter_auftraggeber():
    proc, ag = _lebender_auftraggeber()
    proc.kill()
    proc.wait(timeout=15)
    return ag


def _tot_warten(pid, sekunden=10):
    """Test-Sicherheitsgrenze (kein Produkt-Limit): Prozess-Ende ist asynchron."""
    ende = time.monotonic() + sekunden
    while time.monotonic() < ende:
        if pl.pk._pid_alive(pid) is False:
            return True
        time.sleep(0.1)
    return False


def test_auftraggeber_finden_ueberspringt_shells(monkeypatch, tmp_path):
    """Faengt: Auftraggeber = erste Shell/python-Ebene statt des echten Vorfahren;
    stiller Rueckfall; ungueltiges --auftraggeber-pid."""
    # pid -> (eltern, name, start); Vorfahren starten frueher als ihre Kinder.
    welt = {10: (20, "python", 5), 20: (30, "bash", 4), 30: (40, "claude", 3),
            40: (50, "orca", 2), 50: (None, "explorer", 1)}

    def iso(nummer):
        return f"2026-12-12T10:00:0{nummer}+00:00" if nummer else None

    monkeypatch.setattr(pl.pk, "_eltern_pid", lambda p: (welt.get(p) or (None,))[0])
    monkeypatch.setattr(pl.pk, "_bildname", lambda p: welt[p][1] if p in welt else None)
    monkeypatch.setattr(pl.pk, "_pid_start_time_iso",
                        lambda p: iso(welt[p][2]) if p in welt else None)
    ag = pl.auftraggeber_finden(10)
    assert (ag["pid"], ag["name"]) == (30, "claude") and "Rueckfall" not in ag["weg"]
    # Nur Shell-Namen: Rueckfall auf den Elternprozess, laut im Weg.
    nur_shells = {10: (20, "python", 5), 20: (30, "bash", 4), 30: (None, "sh", 3)}
    welt.clear()
    welt.update(nur_shells)
    ag = pl.auftraggeber_finden(10)
    assert ag["pid"] == 20 and "Rueckfall auf Elternprozess" in ag["weg"]
    # Elternprozess startete NACH dem Kind (PID-Wiederverwendung): Kette endet dort.
    welt.clear()
    welt.update({10: (20, "python", 3), 20: (30, "claude", 4), 30: (None, "orca", 1)})
    assert pl.auftraggeber_finden(10) is None
    # Ohne jeden Elternprozess gibt es keinen Auftraggeber.
    welt.clear()
    welt[10] = (None, "python", 5)
    assert pl.auftraggeber_finden(10) is None
    monkeypatch.undo()
    # --auftraggeber-pid auf toten Prozess: Funktion wirft, main endet mit Exit 2.
    tot = _toter_auftraggeber()
    with pytest.raises(ValueError, match="lebt nicht"):
        pl.auftraggeber_finden(10, tot["pid"])
    lebend, ag_lebt = _lebender_auftraggeber()
    try:
        assert pl.auftraggeber_finden(10, lebend.pid)["pid"] == lebend.pid
    finally:
        lebend.kill()
    cli_welt(tmp_path, monkeypatch)
    assert pl.main(["3393", "--auftraggeber-pid", str(tot["pid"])]) == 2


def test_auftraggeber_lebt_drosselung_und_zustaende(monkeypatch):
    """Faengt: Abbruch aus Unsicherheit (unknown) und Pruefung bei jedem 0,1-s-Poll."""
    aufrufe = []
    antwort = ["same"]
    monkeypatch.setattr(pl.pk, "_pid_identitaet",
                        lambda pid, start: aufrufe.append(pid) or antwort[0])
    uhr = [100.0]
    ag = {"pid": 4242, "start": "x", "name": "probe"}
    assert pl.auftraggeber_lebt(uhr=lambda: uhr[0])      # kein Auftraggeber gesetzt
    assert aufrufe == []
    pl._ag_setzen(ag)
    assert pl.auftraggeber_lebt(uhr=lambda: uhr[0]) and len(aufrufe) == 1
    uhr[0] += pl.AUFTRAGGEBER_TAKT_S / 2
    antwort[0] = "dead"                       # innerhalb des Takts: nicht geprueft
    assert pl.auftraggeber_lebt(uhr=lambda: uhr[0]) and len(aufrufe) == 1
    uhr[0] += pl.AUFTRAGGEBER_TAKT_S
    assert not pl.auftraggeber_lebt(uhr=lambda: uhr[0]) and len(aufrufe) == 2
    assert not pl.auftraggeber_lebt(uhr=lambda: uhr[0] + 99) and len(aufrufe) == 2  # bleibt tot
    for zustand, lebt in (("dead", False), ("reused", False), ("unknown", True), ("same", True)):
        pl._ag_setzen(ag)
        antwort[0] = zustand
        assert pl.auftraggeber_lebt(uhr=lambda: 0.0) is lebt, zustand


def test_fuehre_schritt_bricht_bei_totem_auftraggeber_ab(monkeypatch, capsys):
    """Faengt: Lauf bleibt nach Tod des Auftraggebers in einem langen Schritt haengen."""
    monkeypatch.setattr(pl, "AUFTRAGGEBER_TAKT_S", 0.0)
    ag_proc, ag = _lebender_auftraggeber()
    pl._ag_setzen(ag)
    threading.Timer(2.0, ag_proc.kill).start()
    try:
        start = time.monotonic()
        e = pl.praxis_lauf(3393, [kind("import os,time; print(os.getpid(), flush=True); "
                                       "time.sleep(60)", "schlaf")],
                           commit="a" * 40, art="code", heute="2026-12-12",
                           kommentar_fn=lambda *a: None, befund_fn=lambda *a: None)
        assert time.monotonic() - start < 30
    finally:
        ag_proc.kill()
    assert not e.gruen and "AuftraggeberTot" in e.protokoll
    zahlen = [int(z) for z in capsys.readouterr().out.split() if z.isdigit()]
    assert zahlen, "Schlaf-Kind hat seine PID nicht gemeldet"
    assert _tot_warten(zahlen[0]), "Schlaf-Kind lebt nach dem Abbruch"


def test_git_poll_bricht_bei_totem_auftraggeber_ab(monkeypatch, tmp_path):
    """Faengt: Aufbau-git (clone/fetch) blockiert nach Tod des Auftraggebers weiter."""
    monkeypatch.setattr(pl, "AUFTRAGGEBER_TAKT_S", 0.0)
    monkeypatch.setattr(pl, "GIT_PROGRAMM", [sys.executable, "-c",
        "import os,sys,time; open('pid.txt','w').write(str(os.getpid())); time.sleep(60)"])
    ag_proc, ag = _lebender_auftraggeber()
    pl._ag_setzen(ag)
    threading.Timer(2.0, ag_proc.kill).start()
    try:
        start = time.monotonic()
        with pytest.raises(pl.AuftraggeberTot):
            pl._git(tmp_path, "fetch")
        assert time.monotonic() - start < 30
    finally:
        ag_proc.kill()
    assert _tot_warten(int((tmp_path / "pid.txt").read_text())), "git-Kind lebt weiter"


def _arbeitskopie(basis):
    """Echte Struktur: schreibgeschuetzte .git-Datei und tiefer Pfad."""
    import os
    import stat
    haupt = basis / "haupt"
    dach = basis / "haupt.worktrees"
    tief = dach / "3393"
    for teil in ("a" * 40, "b" * 40, "c" * 40, "d" * 40):
        tief = tief / teil
    tief.mkdir(parents=True)
    (tief / "datei.txt").write_text("x", encoding="utf-8")
    objekt = haupt / ".git" / "objects" / "pack"
    objekt.mkdir(parents=True)
    (objekt / "pack-1.idx").write_text("x", encoding="utf-8")
    os.chmod(objekt / "pack-1.idx", stat.S_IREAD)
    return [haupt, dach]


def test_raeumen_entfernt_nur_arbeitskopie(tmp_path, monkeypatch):
    """Faengt: rmtree scheitert an schreibgeschuetzten .git-Objekten; Logs werden
    mitgeloescht; fremde Pfade werden geloescht; Fehler bleibt still."""
    basis = tmp_path / "lauf"
    basis.mkdir()
    arbeit = _arbeitskopie(basis)
    for name in ("ausgabe.log", "protokoll.txt", "befund.md", "pong.txt", "besitzer.json"):
        (basis / name).write_text("log", encoding="utf-8")
    fremd = tmp_path / "fremd"
    fremd.mkdir()
    (fremd / "wichtig.txt").write_text("bleibt", encoding="utf-8")
    geraeumt, dauer, fehler = pl.raeumen({"basis": basis, "arbeit": arbeit})
    assert fehler == [] and geraeumt == ["haupt", "haupt.worktrees"] and dauer >= 0
    assert sorted(p.name for p in basis.iterdir()) == [
        "ausgabe.log", "befund.md", "besitzer.json", "pong.txt", "protokoll.txt"]
    # Pfad ausserhalb von basis oder mit anderem Namen: nie geloescht, laut gemeldet.
    _g, _d, fehler = pl.raeumen({"basis": basis, "arbeit": [fremd, basis / "ausgabe.log"]})
    assert len(fehler) == 2 and (fremd / "wichtig.txt").exists() and (basis / "ausgabe.log").exists()
    # Erzwungener rmtree-Fehler: ROT-Fehler, Pfad bleibt.
    arbeit = _arbeitskopie(basis)

    def kaputt(pfad, onexc=None):
        raise OSError("Probe: Handle gehalten")

    monkeypatch.setattr(pl.shutil, "rmtree", kaputt)
    geraeumt, _d, fehler = pl.raeumen({"basis": basis, "arbeit": arbeit})
    assert geraeumt == [] and len(fehler) == 2 and "bleibt liegen" in fehler[0]


def _lauf_mit_arbeitskopie(monkeypatch):
    """main-Welt: cli_welt plus ein _klon_anlegen, das echte Arbeitskopien anlegt."""
    laeufe = []

    def anlegen(ticket, nr, *, stand=None):
        basis = ticket / "_runtime" / "praxis_lauf" / f"lauf{len(laeufe)}"
        arbeit = _arbeitskopie(basis)
        klon = arbeit[1] / str(nr)
        stand["basis"] = basis
        stand["arbeit"] = arbeit
        laeufe.append(basis)
        return klon, basis, "a" * 40

    monkeypatch.setattr(pl, "_klon_anlegen", anlegen)
    return laeufe


def test_main_raeumt_und_abgebrochen_ohne_marke(tmp_path, monkeypatch, capsys):
    """Faengt: Kopie bleibt nach gruenem/rotem Lauf liegen; Auftraggeber-Tod wird
    ROT-Marke/Kommentar/Befund (blockiert praxis_freigabe) statt Exit 3."""
    import signal
    cli_welt(tmp_path, monkeypatch)
    laeufe = _lauf_mit_arbeitskopie(monkeypatch)
    monkeypatch.setattr(pl, "auftraggeber_finden", lambda pid, vorgabe=None: None)
    vorher = {n: signal.getsignal(n) for n in (signal.SIGTERM, getattr(signal, "SIGBREAK", signal.SIGTERM))}

    def verboten(*a, **k):
        pytest.fail("ABGEBROCHEN darf weder Kommentar noch Befund senden")

    # 1) gruen: Arbeitskopie weg, Logs bleiben, Raeum-Dauer im Protokoll.
    monkeypatch.setattr(pl, "schritte_fuer", lambda *a, **k: [kind("print('ok')")])
    assert pl.main(["3393", "--kein-kommentar", "--kein-befund"]) == 0
    basis = laeufe[0]
    assert not (basis / "haupt").exists() and not (basis / "haupt.worktrees").exists()
    assert (basis / "ausgabe.log").exists()
    assert "Aufgeraeumt: haupt, haupt.worktrees in " in (basis / "protokoll.txt").read_text(encoding="utf-8")
    # 2) rot: ebenfalls geraeumt.
    monkeypatch.setattr(pl, "schritte_fuer", lambda *a, **k: [kind("raise SystemExit(3)")])
    assert pl.main(["3393", "--kein-kommentar", "--kein-befund"]) == 1
    assert not (laeufe[1] / "haupt").exists() and (laeufe[1] / "protokoll.txt").exists()
    # 3) Raeum-Fehler: laute ROT-Zeile, Lauf nicht gruen.
    monkeypatch.setattr(pl, "schritte_fuer", lambda *a, **k: [kind("print('ok')")])
    echt_raeumen = pl.raeumen
    monkeypatch.setattr(pl, "raeumen", lambda stand: ([], 0.0, ["Probe: bleibt liegen"]))
    assert pl.main(["3393", "--kein-kommentar", "--kein-befund"]) == 1
    assert "versand_aufraeumen" in (laeufe[2] / "protokoll.txt").read_text(encoding="utf-8")
    monkeypatch.setattr(pl, "raeumen", echt_raeumen)
    # 4) Auftraggeber tot: Exit 3, ABGEBROCHEN, keine Marke, nie Kommentar/Befund.
    tot = _toter_auftraggeber()
    monkeypatch.setattr(pl, "auftraggeber_finden", lambda pid, vorgabe=None: tot)
    monkeypatch.setattr(pl, "schritte_fuer", lambda *a, **k: [
        kind("import time; time.sleep(60)", "schlaf")])
    monkeypatch.setattr(pl, "_kommentar", verboten)
    monkeypatch.setattr(pl, "_befund", verboten)
    assert pl.main(["3393"]) == 3
    basis = laeufe[3]
    text = (basis / "protokoll.txt").read_text(encoding="utf-8")
    assert text.startswith("PRAXIS-LAUF ABGEBROCHEN") and pl.marke_lesen(text) is None
    assert not (basis / "haupt").exists() and (basis / "ausgabe.log").exists()
    assert "PRAXIS-LAUF ABGEBROCHEN" in capsys.readouterr().out
    assert pl._AG["pid"] is None
    for nummer, handler in vorher.items():
        assert signal.getsignal(nummer) == handler


def test_reste_suchen_eigen_und_fremd(tmp_path, monkeypatch, capsys):
    """Faengt: Loeschen fremder Ticket-Ordner, Loeschen lebender Laeufe, Raeumen
    ohne Marke ohne --raeumen."""
    import json
    cli_welt(tmp_path, monkeypatch)
    eigen, fremd = tmp_path / "3393", tmp_path / "4000"
    eigene_pid = __import__("os").getpid()
    tot = _toter_auftraggeber()
    pk = pl.pk
    marken = {"lebt": {"pid": eigene_pid, "start": pk._pid_start_time_iso(eigene_pid)},
              "tot": {"pid": tot["pid"], "start": tot["start"]},
              "ohne": None}
    for ordner in (eigen, fremd):
        for name, marke in marken.items():
            basis = ordner / "_runtime" / "praxis_lauf" / name
            (basis / "haupt" / ".git").mkdir(parents=True)
            (basis / "ausgabe.log").write_text("log", encoding="utf-8")
            if marke:
                (basis / "besitzer.json").write_text(json.dumps(marke), encoding="utf-8")
    reste = pl.reste_suchen(tmp_path, eigen)
    status = {(r["ordner"], r["basis"].name): r["status"] for r in reste}
    assert status[("3393", "lebt")] == "lebt" and status[("3393", "tot")] == "verwaist"
    assert status[("3393", "ohne")] == "unbekannt" and status[("4000", "tot")] == "verwaist"
    assert sum(r["eigen"] for r in reste) == 3
    # Automatisch: nur eigen + verwaist.
    geraeumt, fehler = pl._reste_raeumen(reste)
    assert fehler == [] and len(geraeumt) == 1
    existiert = lambda o, n: (o / "_runtime/praxis_lauf" / n / "haupt").exists()  # noqa: E731
    assert not existiert(eigen, "tot") and existiert(eigen, "lebt") and existiert(eigen, "ohne")
    assert all(existiert(fremd, n) for n in marken)
    # --reste --raeumen: zusaetzlich eigene ohne Marke; lebende und fremde bleiben.
    assert pl.main(["3393", "--reste", "--raeumen"]) == 0
    assert not existiert(eigen, "ohne") and existiert(eigen, "lebt")
    assert all(existiert(fremd, n) for n in marken)
    assert (eigen / "_runtime/praxis_lauf/ohne/ausgabe.log").exists()
    assert "fremd, verwaist" in capsys.readouterr().out
    # --reste ohne --raeumen loescht nichts; --raeumen allein ist ein Aufruffehler.
    assert pl.main(["3393", "--reste"]) == 0 and existiert(eigen, "lebt")
    with pytest.raises(SystemExit) as raus:
        pl.main(["3393", "--raeumen"])
    assert raus.value.code == 2


_MEHREBENEN_PROBE = '''
import json, os, subprocess, sys, time
from pathlib import Path
rolle, ziel, repo, python = sys.argv[1], Path(sys.argv[2]), sys.argv[3], sys.argv[4]
if rolle == "auftraggeber":
    # PYTHONHOME galt nur fuer diese Ersatz-Exe; die Kinder sind das echte (ggf. venv-)Python.
    env = {k: v for k, v in os.environ.items() if k != "PYTHONHOME"}
    subprocess.Popen([python, __file__, "zwischen", str(ziel), repo, python], env=env)
    time.sleep(120)
elif rolle == "zwischen":
    # Eigene PID melden: unter venv ist getppid() des Kindes nur der Starter.
    (ziel / "zwischen.pid").write_text(str(os.getpid()))
    subprocess.Popen([python, __file__, "kind", str(ziel), repo, python]); time.sleep(1.0)
else:
    sys.path[:0] = [repo, repo + "/scripts"]
    from scripts import praxis_lauf as pl
    from scripts import prozess_kennung as pk
    pl.AUFTRAGGEBER_TAKT_S = 0
    ag = pl.auftraggeber_finden(os.getpid())
    (ziel / "ag.json").write_text(json.dumps(ag))
    pl._ag_setzen(ag)
    zwischen = int((ziel / "zwischen.pid").read_text())
    weg, danach, tod = False, False, False
    ende = time.time() + 40
    while time.time() < ende:
        if not weg and pk._pid_alive(zwischen) is False:
            weg = True
        if not pl.auftraggeber_lebt():
            tod = True
            break
        danach |= weg
        time.sleep(0.2)
    (ziel / "urteil.json").write_text(json.dumps(
        {"zwischen_beendet": weg, "lebte_nach_zwischen": danach, "tod_erkannt": tod}))
'''


@pytest.mark.skipif(sys.platform != "win32", reason="Ersatz-Exe = Kopie von python.exe; "
                    "Prozess-Identitaet ueber die Windows-Prozessliste")
def test_auftraggeber_mehrebenen_echt(tmp_path):
    """Faengt: Wahl der Zwischen-Shell als Auftraggeber (Lauf endet mit ihr) und
    verpasste Tod-Erkennung ueber mehrere echte Prozess-Ebenen. Ersatz-Exe statt
    claude.exe: das echte Beenden von claude.exe bleibt ungemessen."""
    import json
    import shutil
    probe = tmp_path / "probe.py"
    probe.write_text(_MEHREBENEN_PROBE, encoding="utf-8")
    # Ersatz-Exe aus dem BASIS-Interpreter: ein venv-Starter laeuft ohne pyvenv.cfg
    # daneben nicht ("No pyvenv.cfg file", CI-Beleg #4204). Dessen DLLs liegen daneben,
    # Standardbibliothek ueber PYTHONHOME.
    basis_exe = Path(getattr(sys, "_base_executable", sys.executable))
    exe = tmp_path / "auftrag_probe.exe"
    shutil.copy(basis_exe, exe)
    for muster in ("python3*.dll", "vcruntime*.dll"):
        for dll in basis_exe.parent.glob(muster):
            shutil.copy(dll, tmp_path / dll.name)
    env = {**__import__("os").environ, "PYTHONHOME": sys.base_prefix}
    ziel = tmp_path / "ziel"
    ziel.mkdir()
    repo = str(Path(__file__).resolve().parents[1])

    def warten(datei):
        ende = time.monotonic() + 40    # Test-Sicherheitsgrenze, kein Produkt-Limit
        while time.monotonic() < ende:
            if datei.exists() and datei.read_text(encoding="utf-8").strip().endswith("}"):
                return json.loads(datei.read_text(encoding="utf-8"))
            time.sleep(0.2)
        fehler = (ziel / "auftraggeber.err").read_text(encoding="utf-8", errors="replace")
        raise AssertionError(f"{datei.name} fehlt; Ersatz-Exe stderr: {fehler.strip()!r}")

    fehlerdatei = (ziel / "auftraggeber.err").open("wb")
    auftraggeber = subprocess.Popen(
        [str(exe), str(probe), "auftraggeber", str(ziel), repo, sys.executable],
        stdin=subprocess.DEVNULL, stderr=fehlerdatei, env=env, creationflags=flags_verborgen())
    try:
        gefunden = warten(ziel / "ag.json")
        assert gefunden["pid"] == auftraggeber.pid and gefunden["name"] == "auftrag_probe"
        time.sleep(3)    # Zwischenprozess endet nach 1 s regulaer: Kind darf nicht enden
        assert not (ziel / "urteil.json").exists()
        auftraggeber.kill()
        urteil = warten(ziel / "urteil.json")
    finally:
        auftraggeber.kill()
        fehlerdatei.close()
    assert urteil == {"zwischen_beendet": True, "lebte_nach_zwischen": True,
                      "tod_erkannt": True}


def test_pid_identitaet_zustaende():
    """Faengt: Tod-Entscheidung aus _marker_target_status (reused und unknown teilen
    sich dort `unsafe`, 30 s Toleranz) statt vier getrennter Zustaende."""
    import os
    from datetime import datetime, timedelta
    pk = pl.pk
    eigene = os.getpid()
    start = pk._pid_start_time_iso(eigene)
    assert pk._pid_identitaet(eigene, start) == "same"
    spaeter = (datetime.fromisoformat(start) + timedelta(seconds=30)).isoformat()
    assert pk._pid_identitaet(eigene, spaeter) == "reused"
    assert pk._pid_identitaet(eigene, None) == "unknown"
    assert pk._pid_identitaet(2_000_000_000, start) == "dead"     # nie vergeben
    tot = _toter_auftraggeber()
    assert pk._pid_identitaet(tot["pid"], tot["start"]) in ("dead", "reused")
    # Hilfsfunktionen: eigener Bildname und Eltern-PID sind lesbar.
    assert pk._bildname(eigene).startswith(("python", "pytest")) or pk._bildname(eigene)
    assert pk._eltern_pid(eigene) == os.getppid()
    assert pk._eltern_pid(-1) is None and pk._bildname(0) is None


def _verknuepfung(ziel, quelle):
    """Echte Junction (Windows) bzw. Symlink: `ziel` zeigt auf `quelle`."""
    if sys.platform == "win32":
        import _winapi
        _winapi.CreateJunction(str(quelle), str(ziel))
    else:
        import os
        os.symlink(quelle, ziel, target_is_directory=True)


def test_verknuepfung_auf_fremden_ordner_wird_nie_geloescht(tmp_path, monkeypatch):
    """Audit R1: eine Junction unter dem eigenen Ticket auf ein fremdes Lauf-Verzeichnis
    galt lexikalisch als eigen. Faengt Loeschen fremder Arbeitskopien ueber Links."""
    cli_welt(tmp_path, monkeypatch)
    eigen = tmp_path / "3393"
    fremd_lauf = tmp_path / "9999" / "_runtime" / "praxis_lauf" / "run"
    (fremd_lauf / "haupt" / ".git").mkdir(parents=True)
    (fremd_lauf / "haupt" / "wichtig.txt").write_text("bleibt", encoding="utf-8")
    wurzel = eigen / "_runtime" / "praxis_lauf"
    wurzel.mkdir(parents=True)
    _verknuepfung(wurzel / "x", fremd_lauf)
    # Fall B: basis echt, aber `haupt` ist eine Verknuepfung auf fremdes Verzeichnis.
    echt = wurzel / "y"
    echt.mkdir()
    fremd_haupt = tmp_path / "9999" / "haupt_fremd"
    fremd_haupt.mkdir(parents=True)
    (fremd_haupt / "wichtig2.txt").write_text("bleibt", encoding="utf-8")
    _verknuepfung(echt / "haupt", fremd_haupt)
    reste = pl.reste_suchen(tmp_path, eigen)
    nach_name = {r["basis"].name: r for r in reste if r["ordner"] == "3393"}
    assert not nach_name["x"]["eigen"] and not nach_name["y"]["eigen"]
    geraeumt, fehler = pl._reste_raeumen(reste, auch_unbekannt=True, wurzel=eigen)
    assert geraeumt == [] and fehler == []
    # Direkter Aufruf mit Verknuepfung: Fehlerzeile statt Loeschen.
    _g, _d, fehler = pl.raeumen({"basis": wurzel / "x", "arbeit": [wurzel / "x" / "haupt"],
                                 "wurzel": eigen})
    assert len(fehler) == 1 and "nicht geloescht" in fehler[0]
    _g, _d, fehler = pl.raeumen({"basis": echt, "arbeit": [echt / "haupt"], "wurzel": eigen})
    assert len(fehler) == 1 and "nicht geloescht" in fehler[0]
    assert (fremd_lauf / "haupt" / "wichtig.txt").exists()
    assert (fremd_haupt / "wichtig2.txt").exists()
    # --reste --raeumen ueber main: ebenfalls nichts Fremdes.
    assert pl.main(["3393", "--reste", "--raeumen"]) == 0
    assert (fremd_lauf / "haupt" / "wichtig.txt").exists()
    assert (fremd_haupt / "wichtig2.txt").exists()


@pytest.mark.parametrize("signalname", ["SIGTERM", "SIGBREAK"])
def test_main_signal_raeumt_arbeitskopie(tmp_path, monkeypatch, signalname):
    """Audit R1 Punkt 2 (Testplan 5): echter Signalpfad (raise_signal im Prozess)
    waehrend des Laufs -> roter Schritt UND Arbeitskopie geraeumt. Nicht gefangen:
    TerminateProcess/CTRL_CLOSE (nicht abfangbar, dafuer `--reste`)."""
    import signal
    if not hasattr(signal, signalname):
        pytest.skip(f"{signalname} gibt es auf dieser Plattform nicht")  # Plattform, kein Gruen-Trick
    cli_welt(tmp_path, monkeypatch)
    laeufe = _lauf_mit_arbeitskopie(monkeypatch)
    monkeypatch.setattr(pl, "auftraggeber_finden", lambda pid, vorgabe=None: None)
    monkeypatch.setattr(pl, "schritte_fuer", lambda *a, **k: [kind("", "signal_probe")])
    monkeypatch.setattr(pl, "fuehre_schritt",
                        lambda *a: signal.raise_signal(getattr(signal, signalname)))
    assert pl.main(["3393", "--kein-kommentar", "--kein-befund"]) == 1
    assert "Signal" in (laeufe[0] / "protokoll.txt").read_text(encoding="utf-8")
    assert not (laeufe[0] / "haupt").exists() and not (laeufe[0] / "haupt.worktrees").exists()


def test_abgebrochen_im_versand_nennt_gestarteten_befund_kanal(tmp_path, monkeypatch, capsys):
    """Audit R1 Punkt 3: stirbt der Auftraggeber waehrend/nach dem Befund-Kanal, darf
    der Text nicht 'kein Befund' behaupten."""
    cli_welt(tmp_path, monkeypatch)
    laeufe = _lauf_mit_arbeitskopie(monkeypatch)
    monkeypatch.setattr(pl, "auftraggeber_finden", lambda pid, vorgabe=None: None)
    monkeypatch.setattr(pl, "schritte_fuer", lambda *a, **k: [kind("raise SystemExit(3)")])
    monkeypatch.setattr(pl, "_befund", lambda *a, **k: pl._AG.update(pid=1, name="x", tot=True))

    def verboten(*a, **k):
        pytest.fail("nach Tod kein Kommentar")

    monkeypatch.setattr(pl, "_kommentar", verboten)
    assert pl.main(["3393"]) == 3
    text = (laeufe[0] / "protokoll.txt").read_text(encoding="utf-8")
    assert text.startswith("PRAXIS-LAUF ABGEBROCHEN") and "evtl. angelegt" in text
    assert "kein Befund." not in text and pl.marke_lesen(text) is None


def test_reste_oserror_ist_eine_zeile(tmp_path, monkeypatch, capsys):
    """Audit R1 Punkt 4: --reste mit Lesefehler -> eine ROT-Zeile, Exit 1, kein Traceback."""
    cli_welt(tmp_path, monkeypatch)

    def kaputt(*a):
        raise PermissionError("Probe: kein Zugriff")

    monkeypatch.setattr(pl, "reste_suchen", kaputt)
    assert pl.main(["3393", "--reste"]) == 1
    fehler = capsys.readouterr().err.strip().splitlines()
    assert len(fehler) == 1 and "Reste-Suche: PermissionError" in fehler[0]


def test_python_elternprozess_wird_mitbeobachtet(monkeypatch):
    """Audit R2 Punkt 1: ein Python-Aufrufer (landen) ist kein Auftraggeber, aber sein
    Tod beendet den Lauf. Gefaelschte Kette; Shell-Eltern werden nicht beobachtet."""
    # pid -> (eltern, eigener Name, Start)
    welt = {10: (20, "python", 5), 20: (30, "python3.12", 4), 30: (40, "claude", 3),
            40: (None, "orca", 1)}
    monkeypatch.setattr(pl.pk, "_eltern_pid", lambda p: (welt.get(p) or (None,))[0])
    monkeypatch.setattr(pl.pk, "_bildname", lambda p: welt[p][1] if p in welt else None)
    monkeypatch.setattr(pl.pk, "_pid_start_time_iso",
                        lambda p: f"2026-12-12T10:00:0{welt[p][2]}+00:00" if p in welt else None)
    zusatz = pl.eltern_python(10)
    assert (zusatz["pid"], zusatz["name"]) == (20, "python3.12")
    assert pl.auftraggeber_finden(10)["name"] == "claude"     # Auftraggeber bleibt claude
    welt[20] = (30, "bash", 4)
    assert pl.eltern_python(10) is None                   # Shell-Eltern: nicht beobachtet
    welt[20] = (30, "python", 6)                          # Eltern juenger als Kind: PID-Reuse
    assert pl.eltern_python(10) is None
    welt[20] = (30, "python", 4)
    # Tod nur des Python-Elternprozesses -> Abbruch, Auftraggeber lebt.
    zustand = {30: "same", 20: "same"}
    monkeypatch.setattr(pl.pk, "_pid_identitaet", lambda pid, start: zustand[pid])
    pl._ag_setzen({"pid": 30, "start": "x", "name": "claude",
                   "zusatz": {"pid": 20, "start": "y", "name": "python"}})
    assert pl.auftraggeber_lebt(uhr=lambda: 0.0)
    zustand[20] = "dead"
    assert not pl.auftraggeber_lebt(uhr=lambda: 99.0)
    assert "python (pid 20)" in pl._ag_text()


def test_signal_waehrend_raeumen_bricht_nicht_ab(tmp_path, monkeypatch):
    """Audit R2 Punkt 2: SIGTERM/SIGBREAK waehrend raeumen() wird nur vermerkt;
    die Arbeitskopie ist trotzdem weg und die alten Handler sind zurueck."""
    import signal
    cli_welt(tmp_path, monkeypatch)
    laeufe = _lauf_mit_arbeitskopie(monkeypatch)
    monkeypatch.setattr(pl, "auftraggeber_finden", lambda pid, vorgabe=None: None)
    monkeypatch.setattr(pl, "schritte_fuer", lambda *a, **k: [kind("print('ok')")])
    vorher = signal.getsignal(signal.SIGTERM)
    echt = pl.shutil.rmtree

    def mit_signal(pfad, onexc=None):
        signal.raise_signal(signal.SIGTERM)
        echt(pfad, onexc=onexc)

    monkeypatch.setattr(pl.shutil, "rmtree", mit_signal)
    assert pl.main(["3393", "--kein-kommentar", "--kein-befund"]) == 0
    assert not (laeufe[0] / "haupt").exists() and not (laeufe[0] / "haupt.worktrees").exists()
    assert signal.getsignal(signal.SIGTERM) == vorher


def test_tod_vor_kommentar_startet_keinen_kanal(tmp_path, monkeypatch):
    """Audit R2 Punkt 3: Tod des Auftraggebers zwischen Protokoll und Kommentar wird
    ungedrosselt erkannt (Takt-Wert 1e9 s waere sonst stumm); kein Kommentar."""
    cli_welt(tmp_path, monkeypatch)
    laeufe = _lauf_mit_arbeitskopie(monkeypatch)
    tot = _toter_auftraggeber()
    lebend, lebt = _lebender_auftraggeber()
    zustand = {"ag": lebt}
    monkeypatch.setattr(pl, "auftraggeber_finden", lambda pid, vorgabe=None: zustand["ag"])
    monkeypatch.setattr(pl, "AUFTRAGGEBER_TAKT_S", 1e9)    # Drosselung wuerde blind machen
    monkeypatch.setattr(pl, "schritte_fuer", lambda *a, **k: [kind("print('ok')")])
    echt = pl._schreiben

    def schreiben(pfad, text):
        echt(pfad, text)
        if Path(pfad).name == "protokoll.txt":
            lebend.kill()
            lebend.wait(timeout=15)

    def verboten(*a, **k):
        pytest.fail("Kommentar startete nach dem Tod des Auftraggebers")

    monkeypatch.setattr(pl, "_schreiben", schreiben)
    monkeypatch.setattr(pl, "_kommentar", verboten)
    try:
        assert pl.main(["3393"]) == 3
    finally:
        lebend.kill()
    assert (laeufe[0] / "protokoll.txt").read_text(encoding="utf-8").startswith(
        "PRAXIS-LAUF ABGEBROCHEN")
    assert tot["pid"]
