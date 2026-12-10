"""#3236: echte Prozessgrenze, kein Netz und keine Modell-Aufrufe.

Naechster vorhandener Test: adapter_smoke._step_cli_run (Live-Smoke, kein
Unit-Test). Nur diese Tests fangen verlorene Stille-/Traceback-Erkennung und
mehrfachen Befund-Versand bei einem roten Praxis-Lauf.
V1: Mehrere echte Kinder noetig, weil genau Prozess-Ausgabe/Exit geprueft werden.
H6: Lebenszeichen-Stille ist die injizierte Zeitgrenze, stdin bleibt DEVNULL.
"""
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

    def quittung(proc):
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
