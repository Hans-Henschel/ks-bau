"""E7.10a: echter Ablauf, ausschliesslich ersetzte Prozess-/Effektnaht.

V4: Fake statt echtem Git/Orca/GitHub, weil kein Loesch-/Schliesslauf erlaubt ist.
Schema: orca worktree list --json und rm --help, live abgerufen 2026-11-21:
ok/result.worktrees mit id/path/branch, truncated und hostScope.omittedHostIds.

SYS-TICKET-DOPPEL-01, W13-D4 (#5826): `auf --titel` meldet Treffer und fehlende Eltern-Wahl,
legt aber weiter an. Die bestehenden Aufrufe mit `--eigenstaendig` bleiben bewusst erhalten;
ihre Erwartungen (Exit-Codes, Meldungen, log-Tupel) bleiben unveraendert, weil `FakeAuf.gh()`
fuer `issue list` eine leere Liste liefert. Neue Melde-Faelle: test_orca_ticket_doppel.py.
"""

import contextlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import nachzug
from scripts import orca_ticket as ot
from scripts.start_hilfe import verborgen_kwargs

# Das Kindprozess-Tor verlangt zusaetzlich zur Test-Marke eine Datei-Marke.
pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Der Alt-Chat-Test braucht einen frischen Interpreter mit scripts/ als Suchpfad, um Wurzel-, Namensraum- und relative Importe echt zu pruefen.",
    zustaendig="ticket-2678 / E7.11h",
)


@pytest.fixture(autouse=True)
def _repo_name_nicht_gemerkt():
    """#6506: gemerkte Repo-Namen gelten je Test."""
    ot.wurzeln._REPO_GEMERKT.clear()
    yield
    ot.wurzeln._REPO_GEMERKT.clear()


@pytest.mark.parametrize("fall,versuche", [("einmal", 2), ("zweimal", 2), ("gh_fehler", 1)])
def test_halte_stellung_holt_haengende_seite_einmal_neu(monkeypatch, fall, versuche):
    """#5423 / Kommentar 8027769242: Naht.halte_stellung muss den Neuversuch erreichen."""
    from threading import Event, Lock, local
    import welle_merge

    naht = ot.Naht()
    ht = naht.tafel
    schloss = Lock()
    jetzt = 0.0
    aufrufe = []
    kopf_gelesen = Event()
    lokal = local()

    def uhr():
        with schloss:
            wert = jetzt
        if getattr(lokal, "kopf", False):
            kopf_gelesen.set()
        return wert

    def run(args, **kw):
        nonlocal jetzt
        assert args[1] == "api", "Kein Netz, Schreiben oder issue-view-Rueckfall"
        url = args[2]
        if "/issues/1894" in url:
            daten = [] if "/comments?" in url else {"body": "Tafel", "comments": 0}
            return SimpleNamespace(returncode=0, stdout=json.dumps(daten), stderr="")
        if "/comments?" in url:
            # Die andere Future hat ihre Zeitpruefung bereits abgeschlossen.
            assert kopf_gelesen.wait(10), "REST-Kopf wurde nicht gelesen"
            with schloss:
                aufrufe.append(kw["timeout"])
                haengt = fall == "zweimal" or (fall == "einmal" and len(aufrufe) == 1)
                if haengt:
                    jetzt += kw["timeout"]
            if haengt:
                raise subprocess.TimeoutExpired(args, kw["timeout"])
            if fall == "gh_fehler":
                return SimpleNamespace(returncode=1, stdout="", stderr="echter gh-Fehler")
            daten = [{"id": 1, "node_id": "IC_test_1", "body": "Halte-Tafel: h7=aus",
                      "created_at": "2026-12-24T10:00:00Z", "html_url": "https://example.test/1",
                      "user": {"login": "hans"}}]
        else:
            daten = {"body": "Ticket", "comments": 1}
            lokal.kopf = True
        return SimpleNamespace(returncode=0, stdout=json.dumps(daten), stderr="")

    monkeypatch.setattr(ht, "time", SimpleNamespace(monotonic=uhr))
    monkeypatch.setattr(ht, "tafel_nr", lambda: "1894")
    monkeypatch.setattr(welle_merge, "_gh_befehl", lambda: ["gh-attrappe"])
    monkeypatch.setattr(naht.legacy.subprocess, "run", run)
    if fall == "einmal":
        stellung, _ = naht.halte_stellung("1358", "h7")
        assert stellung == "aus"
    else:
        grund = "ohne Antwort" if fall == "zweimal" else "echter gh-Fehler"
        with pytest.raises(ot.Abbruch, match=grund):
            naht.halte_stellung("1358", "h7")
    assert len(aufrufe) == versuche
    assert aufrufe == ([2.5, 5.5] if versuche == 2 else [2.5])


class Fern5329:
    """#5329: execute the shipped Python, replacing only git/Orca/GitHub boundaries.

    Dependencies: fern_beenden -> fern_lauf -> target module / vor_ort;
    ruhen -> ruhen_kern -> worktree protections. Rules/config/external writers: empty.
    No network, PowerShell or real terminal; no timing claim.
    """

    def __init__(self, caller, target, monkeypatch, *, ancestor=0, fehlt=None, umgebung="Hans02"):
        import types
        # Load the existing local library before replacing the target subprocess boundary.
        __import__("ticket_sitzung")
        self.caller, self.target = caller, target
        self.calls, self.code, self.output = [], None, []
        self.ancestor = ancestor
        modul = types.ModuleType("orca_ticket")
        modul.__dict__.update(vars(ot))
        modul.Naht = lambda: target
        # #6080: Ziel-Ort muss zum von dieser Fern-Welt gewaehlten Code-Klon passen.
        grundkopie = target.grundkopie_pfad
        monkeypatch.setattr(target, "grundkopie_pfad",
                            lambda projekt: Path("D:/test-klon") if projekt == "ks-bau" else grundkopie(projekt))
        if fehlt is not None:
            del modul.__dict__[fehlt]
        monkeypatch.setitem(sys.modules, "orca_ticket", modul)
        monkeypatch.setattr(sys, "path", list(sys.path))
        monkeypatch.setattr(ot, "klon_pfad", lambda *_: "D:/test-klon")
        original = caller.orca
        self.target_git = []

        def orca(*args, **kwargs):
            import base64
            import contextlib
            import io
            self.calls.append(args)
            if args[:2] == ("repo", "list"):
                # #6080: zusaetzliche lesende Klon-Auswahl vor dem Terminal.
                return {"repos": []}
            if args[:2] == ("terminal", "create"):
                command = args[args.index("--command") + 1]
                encoded = re.search(r"b64decode\(''([A-Za-z0-9+/=]+)''\)", command)
                self.code = base64.b64decode(encoded.group(1)).decode("utf-8")
                return {"terminal": {"handle": "fern5329"}}
            if args[:2] == ("terminal", "read"):
                out = io.StringIO()
                rc = 0

                def git(argv, **kw):
                    # #5586: veralteter Klon versucht vor dem Import den eigenen Nachzug-Prozess.
                    if argv[0] == sys.executable:
                        assert argv == [sys.executable, "-X", "utf8", "scripts/worker_automationen.py",
                                        "nachziehen-kind", "--wurzel", "D:/test-klon"]
                        self.target_git.append(["nachziehen-kind"])
                        return SimpleNamespace(returncode=1, stdout="Nachzug abgelehnt")
                    assert argv[0] == "git", argv
                    # Root discovery is read-only and outside the virtual target Git world.
                    if argv[1] == "-C" and ot.norm(argv[2]) == ot.norm(ot.ROOT) and argv[3] == "rev-parse":
                        # Real read-only call: lift the patch for its duration (no stored run alias), then re-arm.
                        m.undo()
                        try:
                            kw.pop("creationflags", None)
                            return subprocess.run(argv, **kw, **verborgen_kwargs())
                        finally:
                            m.setattr(subprocess, "run", git)
                    self.target_git.append(argv[1:])
                    if argv[1:3] == ["merge-base", "--is-ancestor"]:
                        if self.ancestor:
                            raise subprocess.CalledProcessError(self.ancestor, argv)
                        return SimpleNamespace(stdout="", returncode=0)
                    # #5586: Fetch ist ein neuer, expliziter Schritt vor dem Nachzug.
                    if argv[1:] == ["fetch", "origin", "main"]:
                        return SimpleNamespace(stdout="", returncode=0)
                    if argv[1:3] == ["worktree", "list"]:
                        return SimpleNamespace(stdout="", returncode=0)
                    if argv[1:3] == ["branch", "--list"]:
                        return SimpleNamespace(stdout="", returncode=0)
                    if argv[1] == "log":                       # W17-1: keine sichtbare Landung
                        return SimpleNamespace(stdout="", returncode=0)
                    raise AssertionError(argv)

                with monkeypatch.context() as m, contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                    m.setattr(subprocess, "run", git)
                    try:
                        exec(self.code, {})
                    except SystemExit as exc:
                        rc = exc.code
                self.output = out.getvalue().splitlines()
                return {"terminal": {"tail": self.output + [f"KS_ENDE_EXIT {rc}"],
                                     "nextCursor": 1, "status": "running"}}
            if args[:2] == ("terminal", "close"):
                return {}
            if "--environment" in args and args[args.index("--environment") + 1] == umgebung:
                return target.orca(*args[:2], **kwargs)
            return original(*args, **kwargs)
        monkeypatch.setattr(caller, "orca", orca)


@pytest.mark.parametrize("ancestor", [1, 128])
def test_5329_t4_alter_klon_vor_jeder_wirkung(tmp_path, monkeypatch, ancestor):
    """T4 | E1: contains no ancestor / unknown SHA; closest: test_gl36_fern_exit1_nennt_grund_der_gegenseite.
    Only this drives the commit guard itself, not a prebuilt error line.
    """
    caller = Fake(tmp_path / "caller", monkeypatch)
    target = Fake(tmp_path / "target", monkeypatch)
    fern = Fern5329(caller, target, monkeypatch, ancestor=ancestor)
    args = SimpleNamespace(rechner="Hans02", ticket=2118, hans_wort="ja", pruefen=True)
    with pytest.raises(ot.Abbruch, match="Klon am Rechner Hans02 veraltet: dort git pull --ff-only"):
        ot.fern_beenden(caller, args)
    assert target.effects == caller.effects == []
    assert [c[:3] for c in target.calls] == [
        ("orca", "worktree", "list"), ("orca", "agent", "list"), ("orca", "worktree", "list")]
    # Caller preflight plus post-error fern_teilzustand; no target core reads/effects.
    # #5586 N7: --pruefen liest nur; kein Fetch/Nachzug, exakte gesamte Git-Folge.
    assert fern.target_git == [["merge-base", "--is-ancestor", "a" * 40, "HEAD"],
                               ["branch", "--list", "ticket/2118-*", "--format=%(refname:short)"],
                               ["worktree", "list", "--porcelain"]]


# V7 E7/T23: keine transitive Quelltext-Namensliste mehr; Einstieg fehlt vor jeder Wirkung.
@pytest.mark.parametrize("fehlt", ["fern_beenden_vor_ort", "fern_ruhen_vor_ort", "fern_neustart_vor_ort"])
def test_5329_t4c_fehlender_name_vor_wirkung(tmp_path, monkeypatch, fehlt):
    """T4c | E1: closest test_gl36_fern_transport_laeuft_gegen_alte_bibliothek only captures text.
    T23/E7: Ziel-Einstieg fehlt trotz bestandener Commit-Pruefung.
    """
    caller = Fake(tmp_path / "caller", monkeypatch)
    target = Fake(tmp_path / "target", monkeypatch)
    fern = Fern5329(caller, target, monkeypatch, fehlt=fehlt)
    with pytest.raises(ot.Abbruch, match="Klon am Rechner Hans02 veraltet"):
        ot.fern_lauf(caller, "Hans02", "2118", [getattr(ot, fehlt)],
                     f"{fehlt}(Naht())", "Hans02")
    assert target.effects == caller.effects == []
    assert [c[:3] for c in target.calls] == [
        ("orca", "worktree", "list"), ("orca", "agent", "list"), ("orca", "worktree", "list")]
    # The third read is the caller's post-error fern_teilzustand.
    assert fern.target_git[0][:2] == ["merge-base", "--is-ancestor"]


def test_5329_t3_t4b_ende_fern_reihenfolge(tmp_path, monkeypatch):
    """T3/T4b | E1: closest test_3202_ende_rechner_pruefen_ohne_wirkung.
    Adds exact caller Orca order and executes a successful ancestor check (not SHA equality).
    """
    caller = Fake(tmp_path / "caller", monkeypatch)
    target = Fake(tmp_path / "target", monkeypatch)
    fern = Fern5329(caller, target, monkeypatch)
    args = SimpleNamespace(rechner="Hans02", ticket=2118, hans_wort="ja", pruefen=True)
    assert "nur geprueft" in ot.fern_beenden(caller, args)
    assert [a[:2] for a in fern.calls] == [
        # #6080: Repo-Zuordnung vor Terminal-Anlage, keine Wirkung dazugekommen.
        ("worktree", "list"), ("repo", "list"), ("agent", "list"), ("terminal", "create"),
        ("terminal", "read"), ("terminal", "close")]
    assert fern.target_git[0][:2] == ["merge-base", "--is-ancestor"]
    assert target.effects == caller.effects == []


def test_5329_t21_t22_befehlszeilen(fern_neustart_5329, monkeypatch):
    """T21/T22 | E7 Tests: Laenge beider Windows-Prozesszeilen und kein Quelltext.
    Naechster: test_5329_t12_neustart_fern prueft Wirkung, nicht CreateProcess-Laenge.
    Faengt nicht: Orca-/PTY-Grenzen, Hans-Worte ueber 20000 Zeichen.
    """
    import base64
    import inspect
    caller, _, _, _ = fern_neustart_5329
    monkeypatch.setattr(ot, "klon_pfad", lambda *_: "D:/" + "k" * 117)
    original = caller.orca
    commands = []

    def orca(*args, **kw):
        if args[:2] == ("terminal", "create"):
            commands.append(args)
            raise ot.Abbruch("T21 Testgrenze")
        return original(*args, **kw)

    monkeypatch.setattr(caller, "orca", orca)
    args = SimpleNamespace(ticket="2700", rechner="Hans02", hans_wort="w" * 500, pruefen=True)

    def bauen():
        for lauf in (
            lambda: ot.fern_beenden(caller, args),
            lambda: ot.fern_ruhen(caller, args),
            lambda: ot.main(["neustart", "2700", "--rechner", "Hans02", "--pruefen"], naht=caller),
            lambda: ot.fern_lauf(caller, "Hans02", "2700", [ot.fern_neustart_abschliessen],
                                "fern_neustart_abschliessen(Naht(), '2700', 'D:/ticket', 'r', '" + "s" * 36 + "')",
                                "Hans02", befehl="neustart"),
        ):
            try:
                lauf()
            except ot.Abbruch as exc:
                assert "T21 Testgrenze" in str(exc)

    monkeypatch.setenv(ot.SESSION_VAR, "s" * 36)
    bauen()
    assert len(commands) == 4
    baseline = list(commands)
    # Wert 32766: CreateProcessW inkl. Nullzeichen 32767 (Bauplan Pipeline-Werte).
    for args_ in baseline:
        command = args_[args_.index("--command") + 1]
        assert len(subprocess.list2cmdline(["C:/Orca/orca.exe", *args_, "--json"])) <= 32766
        python = re.search(r"python -c '(.+)'; \$ksExit", command).group(1).replace("''", "'")
        assert len(subprocess.list2cmdline(["python", "-c", python])) <= 32766
    for args_ in baseline:
        command = args_[args_.index("--command") + 1]
        python = re.search(r"python -c '(.+)'; \$ksExit", command).group(1).replace("''", "'")
        code = base64.b64decode(re.search(r"b64decode\('([A-Za-z0-9+/=]+)'\)", python).group(1)).decode()
        assert "def fern_" not in code and "def neustart_" not in code and "def ohne_ordner_beenden" not in code
    # 100000 Zeichen Testquelle: prueft Rueckfall auf groessenabhaengigen Transport.
    monkeypatch.setattr(inspect, "getsource", lambda _: "#" * 100000)
    commands.clear()
    bauen()
    assert commands == baseline


def test_5329_t25_signatur_vor_wirkung(tmp_path, monkeypatch):
    """T25 | E7: zusaetzliches Pflichtargument sperrt vor dem Funktionsrumpf.
    Naechster T4 prueft Commit, nicht die Ziel-Signatur. Keine echte Fernwirkung.
    """
    caller = Fake(tmp_path / "caller", monkeypatch)
    target = Fake(tmp_path / "target", monkeypatch)
    fern = Fern5329(caller, target, monkeypatch)
    betreten = []

    def fern_beenden_vor_ort(naht, nr, wort, pruefen, ort, handgriffe, pflicht, *, ordnerlos_erlaubt):
        betreten.append(True)

    monkeypatch.setattr(sys.modules["orca_ticket"], "fern_beenden_vor_ort", fern_beenden_vor_ort)
    args = SimpleNamespace(ticket="2118", rechner="Hans02", hans_wort="ja", pruefen=True)
    with pytest.raises(ot.Abbruch, match="TypeError:.*pflicht"):
        ot.fern_beenden(caller, args)
    assert not betreten and not caller.effects and not target.effects
    assert any(z.startswith("KS_ENDE_FEHLER ") for z in fern.output)


@pytest.mark.parametrize("fehler", ["206", "fehlt", "exit", "json", "zeit", "handle"])
def test_5329_t26_startfehler_gegen_unklar(tmp_path, monkeypatch, fehler):
    """T26a/b | E7: echte Naht.orca, ersetzter subprocess.run am Prozessrand.
    Naechster GL36 prueft Fehler nach handle, nicht sicheren lokalen Nichtstart.
    """
    # V7 (B′7.3 (c)): die Vorgabe des Schalters ist jetzt `ks-bau`; dieser Fern-Weg-Test bildet den Alt-Weg ab
    # (seit B′7.5a laeuft der Fern-Weg auch bei `ks-bau`; `alt` bleibt hier ausdruecklich gewaehlt).
    monkeypatch.setenv("KS_TICKET_WEG", "alt")
    caller = ot.Naht()
    monkeypatch.setattr(ot, "klon_pfad", lambda *_: str(tmp_path))
    # V7 (U6 F3): `_skript_weg` liest die Herkunft ausdruecklich mit `cwd=ROOT`.
    monkeypatch.setattr(caller, "git", lambda *a, **kw: SimpleNamespace(stdout="abc"))
    calls = []

    def prozess(argv, **kw):
        calls.append(argv)
        if "repo" in argv:
            # #6080: reine Repo-Lesung vor der getesteten Terminal-Startgrenze.
            return SimpleNamespace(stdout=json.dumps({"ok": True, "result": {"repos": []}}), returncode=0)
        if "create" in argv:
            if fehler == "206":
                exc = OSError("Dateiname zu lang")
                exc.winerror = 206
                raise exc
            if fehler == "fehlt":
                raise FileNotFoundError("orca.exe fehlt")
            if fehler == "zeit":
                raise subprocess.TimeoutExpired(argv, 1)
            if fehler == "exit":
                return SimpleNamespace(returncode=1, stdout="", stderr="Serverfehler")
            if fehler == "json":
                return SimpleNamespace(returncode=0, stdout="kein JSON", stderr="")
            result = {"terminal": {}}
        elif "worktree" in argv:
            result = {"worktrees": [], "truncated": False, "hostScope": {"omittedHostIds": []}}
        elif "agent" in argv:
            result = {"agents": [], "truncated": False, "hostScope": {"omittedHostIds": []}}
        else:
            pytest.fail(str(argv))
        return SimpleNamespace(returncode=0, stdout=json.dumps({"ok": True, "result": result}), stderr="")

    monkeypatch.setattr(subprocess, "run", prozess)
    args = SimpleNamespace(ticket="2118", rechner="Hans02", hans_wort="ja", pruefen=True)
    with pytest.raises(ot.Abbruch) as exc:
        ot.fern_beenden(caller, args)
    text = str(exc.value)
    if fehler in ("206", "fehlt"):
        assert "vor Terminal-Anlage; nichts geaendert" in text
        assert "teilweise geaendert" not in text
    else:
        assert "Zustand ggf. teilweise geaendert" in text
        assert "nichts geaendert" not in text
    assert "Ersatz:" in text
    assert not any("close" in a for a in calls)
    assert all("--json" in a for a in calls)


def _b77_protokolle(tmp_path, monkeypatch, pfade, *, fehler=False, nr="2118"):
    """Nur Dateisystem-/Entfernungs-Grenze: Quelle und bytegleiche Kopie vor rm pruefen."""
    import orte
    ziel = tmp_path / "sicherung"
    name = "einordnung_waechter_protokoll.jsonl"
    inhalte = {Path(p): (seite + '\n{"test":true}\n').encode() for p, seite in pfade}
    for p, inhalt in inhalte.items():
        (p / name).write_bytes(inhalt)

    def ort(zweck):
        assert zweck == "sicherung"
        if fehler:
            raise OSError("Sicherung absichtlich gesperrt")
        return str(ziel)

    monkeypatch.setattr(orte, "zweck_ordner", ort)
    return SimpleNamespace(pfade=dict(pfade), inhalte=inhalte, ziel=ziel, nr=nr, gesehen=[])


def _b77_vor_rm(protokolle, p):
    p = Path(p)
    name = "einordnung_waechter_protokoll.jsonl"
    seite = protokolle.pfade[p]
    assert (p / name).read_bytes() == protokolle.inhalte[p]
    kopien = list((protokolle.ziel / "einordnung_waechter").glob(protokolle.nr + "_" + seite + "_*.jsonl"))
    assert len(kopien) == 1, "Protokoll muss VOR dem Entfernen gesichert sein"
    assert kopien[0].read_bytes() == protokolle.inhalte[p]
    protokolle.gesehen.append((p, seite))
    # Die Fake-Entfernung emuliert Orca/Git; nur eigene Temp-Dateien werden entfernt.
    (p / name).unlink()


@pytest.mark.parametrize("fehler", ["kopie", "kollision"])
def test_t7_136_sicherung_fehler_und_exklusiv(tmp_path, monkeypatch, fehler):
    """Teil 3; naechster E: echte Kopier-/Zielkollision statt nur fehlendem Sicherungsort.
    Grenze: lokales Dateisystem und eingefrorene Uhr; keine Ordner-Entfernung in diesem Teiltest."""
    import orte
    quelle = tmp_path / "quelle"
    quelle.mkdir()
    name = "einordnung_waechter_protokoll.jsonl"
    (quelle / name).write_bytes(b"Quelle\n")
    ziel = tmp_path / "sicherung"
    (ziel / "einordnung_waechter").mkdir(parents=True)
    monkeypatch.setattr(orte, "zweck_ordner", lambda zweck: str(ziel))
    monkeypatch.setattr(ot, "datetime", SimpleNamespace(now=lambda tz: SimpleNamespace(strftime=lambda form: "fest")))
    datei = ziel / "einordnung_waechter" / "2118_steuer_fest.jsonl"
    if fehler == "kollision":
        datei.write_bytes(b"Alte Sicherung\n")
    else:
        def kaputt(*args):
            raise OSError("Kopie gesperrt")
        monkeypatch.setattr(ot.shutil, "copyfileobj", kaputt)
    with pytest.raises(ot.Abbruch, match="Sicherung gescheitert"):
        ot._einordnung_protokoll_sichern(quelle, "2118", "steuer")
    assert (quelle / name).read_bytes() == b"Quelle\n"
    if fehler == "kollision":
        assert datei.read_bytes() == b"Alte Sicherung\n"


@pytest.mark.parametrize("pfad,bekannt", [
    ("einordnung_waechter_protokoll.jsonl", True),
    ("unter/einordnung_waechter_protokoll.jsonl", False),
    ("anderes_protokoll.jsonl", False),
])
def test_t7_137_bekannt_nur_exakter_name(welt, pfad, bekannt):
    """Teil 3; naechster G: exakte Klassifikation statt allgemeiner Werkstueck-Schutz.
    Grenze: lokale Klassifikation, keine Zustellung, keine Race-Probe."""
    assert welt.bekannt(pfad) is bekannt


def test_t7_137_unbekannt_haelt_weiter_an(tmp_path, monkeypatch, capsys):
    """Teil 3; naechster G: echter ende-Ablauf mit weiterer unbekannter Datei.
    Grenze: Git/Orca/gh gefaelscht, kein echter Loeschvorgang."""
    w = FakeFremdEnde(tmp_path, monkeypatch)
    (w.werk / "anderes_protokoll.jsonl").write_text("behalten", encoding="utf-8")
    w.w_ignored = ["anderes_protokoll.jsonl"]
    w.st = "aus"
    assert run(w, "--pruefen") == 0
    assert ot.UNBEKANNT_BLEIBT in capsys.readouterr().out
    assert w.effects == [] and w.werk.is_dir() and w.target.is_dir()
    assert (w.werk / "anderes_protokoll.jsonl").read_text(encoding="utf-8") == "behalten"


class Fake:
    bau_repo = ot.Naht.bau_repo

    def __init__(self, tmp_path, monkeypatch):
        # V7 (B′7.3 (c), Ticket #5032): Die Vorgabe des Schalters ist jetzt `ks-bau`. Diese Fakes bilden den Alt-Weg ab
        # (Aufruf-Protokoll des alten Stands); darum setzen sie `alt` ausdruecklich. Tests des ks-bau-Wegs setzen den
        # Schalter nach dem Bau des Fakes selbst und uebersteuern das.
        monkeypatch.setenv("KS_TICKET_WEG", "alt")
        # #6418 AB-3: Schliessen ohne Einzelwort verlangt einen Eintrag auf der Abnahme-Seite; die Alt-Fakes setzen ihn
        # als vorhanden voraus. Welten, die auch `ot.Naht` sind, lesen ihn echt.
        if not isinstance(self, ot.Naht):
            self.abnahme_eintrag = lambda nr: {"seite": 1, "herkunft_aktuell": True, "bilanz_gleich": True}
        self.caller = tmp_path / "mini"
        # B10 uebergibt eine verschachtelte Wegwerf-Wurzel; Aufbau bleibt in dieser Fake-Grenze.
        self.caller.mkdir(parents=True)
        # E1e: Alt-Wert entfernt; Negativfaelle in T16.
        (self.caller / "Auftrag.md").write_text("## Rolle\nPlaner: Test\n", encoding="utf-8")
        monkeypatch.chdir(self.caller)
        self.target = tmp_path / "beliebiger alter Ort"
        self.target.mkdir()
        self.zweig = "ticket/2118-test"
        self.ziele = [(self.target, self.zweig)]
        self.st = "an"
        self.state = "OPEN"
        self.ancestor = 0
        self.status = ""
        self.ignored = []
        self.calls = []
        self.effects = []
        self.entry = True
        self.branch = True
        self.repos = []
        self.rm_fehler = False
        self.branch_bleibt = False
        self.gh_fehler = False
        self.orca_fehler = False
        # E7.12f: Sitzungen je (normiertem) Ordner; Vorgabe leer = keine Sitzung, also kein
        # "arbeitet wieder". Tests, die den Fall brauchen, tragen sie hier ein. `sitzungen_folge`
        # gibt je Ordner Folge-Antworten (Lesen 1/2/3); die letzte gilt weiter.
        self.sitzungen = {}
        self.sitzungen_folge = {}
        self.terminale = {}
        self.weitere_zweige = set()          # E7.12f: Zweige zusaetzlicher Sammel-Ordner
        # GL-39 (#4343): Halter-Lesung, `ls-tree` (Pfade, die im Zweig stehen), `git restore`,
        # `rm` mit Exit 0 ohne Wirkung / mit Entregistrierung / mit anderer Fehlerart.
        self.halter = SimpleNamespace(treffer=[], fehler=[], nicht_lesbar=0, nicht_lesbar_eigen=0, dateien=0)
        self.im_zweig = set()
        self.restore_fehler = False
        self.rm_ohne_wirkung = False
        self.rm_entregistriert = False
        self.rm_fehler_art = None
        # B'7.3b (U3): `weg_von()` liest die Herkunft eines Ordners (`git remote get-url origin`); Vorgabe des Fakes
        # ist die Alt-Welt (Repo `kalter-stern`), ein Test setzt je Pfad die Adresse aus `ks-bau`.
        self.herkunft = {}
        self.angelegte_zweige = {}          # #4611: (Repo, Zweig) -> Kopf aus `git branch <name> <sha>`

    def halter_messen(self, pfad):
        self.calls.append(("halter", str(pfad)))
        return self.halter

    def terminale_im(self, ordner, *, lokaler_beleg=None):
        # GL-39 E2: Terminal-Lesung (Naht); Wert = Liste, oder eine Ausnahme (Lesefehler) wird geworfen.
        # `lokaler_beleg` (M1, #4614) ist der durchgereichte Beleg - die Fake-Lesung ist immer
        # vollstaendig und nimmt ihn nur entgegen.
        self.calls.append(("terminale", str(ordner)))
        wert = self.terminale.get(ot.norm(ordner), [])
        if isinstance(wert, BaseException):
            raise wert
        return list(wert)

    def sitzungen_im(self, ordner, selektor=(), **kwargs):
        self.calls.append(("sitzungen", str(ordner)))
        folge = self.sitzungen_folge.get(ot.norm(ordner))
        wert = folge.pop(0) if folge else self.sitzungen.get(ot.norm(ordner), [])
        if isinstance(wert, BaseException):
            raise wert
        return [dict(s) for s in wert]

    def rolle(self, cwd):
        return nachzug._rolle(cwd)

    def rolle_veraltet(self, cwd):
        return nachzug._veraltet(cwd)

    def grundkopie_pfad(self, projekt):
        # F5: kein Zugriff auf den echten Rechner-Klon in der alten Testwelt.
        # V7 (#5280, cr-4): die Weg-Erkennung fragt auch das Papier-Repo ueber die Naht (vorher nur den Klon).
        assert projekt in ("ks-bau", "kalter-stern")
        return self.caller.parent / (projekt + "-nicht-vorhanden")

    def werkstueck_pfad(self, projekt, nr):
        # V7 (#5280, cr-4): der Papier-Ordner der Weg-Erkennung kommt ueber die Naht, nie vom echten Rechner.
        return self.caller.parent / (projekt + "-werkstuecke-nicht-vorhanden") / str(nr)

    def papier_soll(self, nr):
        # Runde 3 (#5280, gc-s1-v0-1; Begruendungszeile V7: Fake folgt der geteilten Naht-Schnittstelle, keine Pruefung abgeschwaecht):
        # wie `Naht.papier_soll`; die Fake-Welt hat keinen `KS_PAPIER_ROOT`, der Ort kommt aus `werkstueck_pfad`.
        return Path(self.werkstueck_pfad("kalter-stern", nr))

    def papier_vorhanden(self, nr, code_ordner=None):
        soll = self.papier_soll(nr)
        return soll if os.path.lexists(soll) else None

    def werkstuecke(self, nr):
        return []

    def bekannt(self, p):
        from scripts import ticket_sitzung
        return ot.Naht.bekannt(SimpleNamespace(legacy=ticket_sitzung), p)

    def rolle_von(self, nr, pfad):
        from scripts import ticket_sitzung
        return ot.Naht.rolle_von(SimpleNamespace(legacy=getattr(self, "legacy", ticket_sitzung)), nr, pfad)

    def stellung(self, nr, *, planer=False):
        self.calls.append(("stellung", nr))
        return self.st, "Test-Tafel"

    def git(self, *args, cwd=ot.ROOT, erlaubt=(0,)):
        self.calls.append(("git", *args))
        out, code = "", 0
        if args[:2] == ("worktree", "list"):
            out = "".join(f"worktree {p}\0HEAD test\0branch refs/heads/{z}\0\0" for p, z in self.ziele)
        elif args[0] == "log":
            pass                                        # W17-1: keine sichtbare Landung
        elif args[:3] == ("remote", "get-url", "origin"):
            out = self.herkunft.get(Path(cwd), "https://github.com/Hans-Henschel/kalter-stern.git")
        elif args[:3] == ("ls-remote", "--heads", "origin"):
            pass                                        # B'7.3b: `weg_von()` liest origin; hier steht dort kein Zweig
        elif args[:3] == ("rev-parse", "--verify", "--quiet") and 1 in erlaubt:
            # #4611: steht der lokale Zweig? Je Repo (cwd), wie echtes git.
            out = self.angelegte_zweige.get((Path(cwd), args[3].removeprefix("refs/heads/")), "")
            code = 0 if out else 1
        elif args[0] == "branch" and len(args) == 3 and not args[1].startswith("-"):
            self.angelegte_zweige[(Path(cwd), args[1])] = args[2]      # #4611: `git branch <name> <sha>`
        elif args[0] == "rev-parse":
            out = str(self.caller.parent / "bau" / ".git")
        elif args[:2] == ("fetch", "origin"):
            self.calls.append(("fetch",))
        elif args[0] == "merge-base":
            if args == ("merge-base", "HEAD", "origin/main"):
                out = "a" * 40  # #5329: caller baseline, distinct from target ancestor result.
            else:
                code = self.ancestor
        elif args[0] == "-C":
            # R3-HEAD-Beleg (#4614) als `git -C <werkstueck> merge-base --is-ancestor HEAD
            # origin/main` ohne cwd-Argument; dieselbe Antwort wie merge-base in der Grundkopie.
            assert args[2:4] == ("merge-base", "--is-ancestor") and args[4] == "HEAD", args
            code = self.ancestor
        elif args[0] == "status":
            # `-z` (GL-39 E3, frische Lesung vor dem Restore): Felder NUL-getrennt, sonst Zeilen.
            out = "".join(z + "\0" for z in self.status.splitlines()) if "-z" in args else self.status
        elif args[0] == "ls-files":
            out = "\0".join(self.ignored) + "\0"
        elif args[:2] == ("branch", "--list"):
            if len(args) > 2 and args[2] in self.weitere_zweige:
                out = args[2] if self.branch else ""
            else:
                out = self.zweig if self.branch else ""
        elif args[:2] == ("branch", "-D"):
            if args[2] not in {self.zweig, *self.weitere_zweige}:
                raise AssertionError(args[2])
            self.effects.append(("git", *args))
            self.branch = False
        elif args[0] == "ls-tree":
            assert args[:3] == ("ls-tree", "-r", "--name-only") and args[4] == "--", args
            out = args[-1] if args[-1] in self.im_zweig else ""
        elif args[:2] == ("--literal-pathspecs", "restore"):
            # Einzige erlaubte Form (GL-39 N2/E3): nur die frisch gelesenen Pfade (NUL-getrennte Datei), nie `.`.
            assert args[2:4] == ("--source=HEAD", "--worktree") and args[5:] == ("--pathspec-file-nul",), args
            assert args[4].startswith("--pathspec-from-file="), args
            assert Path(cwd) == self.target
            pfade = Path(args[4].split("=", 1)[1]).read_bytes().decode("utf-8").split("\0")[:-1]
            if self.restore_fehler:
                raise ot.Abbruch("restore kaputt")
            self.effects.append(("git", "restore", *pfade))
            self.status = ""
        else:
            raise AssertionError(args)
        if code not in erlaubt:
            raise ot.Abbruch(f"git: Exit {code}")
        return SimpleNamespace(stdout=out, returncode=code)

    def weg_kommentare(self, nr):
        """B'7.3b (V7-Begruendung): `weg_von()` entscheidet ein Ticket mit Zweig im Papier-Repo und ohne Ordner am
        Ruhe-Vermerk. Diese Fakes bilden die Alt-Welt ab: ein Ticket mit einem Zweig traegt den Alt-Vermerk
        (ohne `ks-bau:`-Paar). `weg_vermerk = False` stellt den unklaren Fall (kein Vermerk) her."""
        if not getattr(self, "weg_vermerk", True):
            return []
        return [{"body": f"<!-- ks-ruht #{nr} {self.zweig}@{'b' * 40} -->\nRuhen", "createdAt": "2026-12-16T10:00:00Z"}]

    def gh(self, *args):
        if args[:2] == ("repo", "view"):                      # #6506: Namensabfrage vor der PR-Suche
            return json.dumps({"nameWithOwner": args[2] if args[2] != "--json" else "Hans-Henschel/kalter-stern"})
        self.calls.append(("gh", *args))
        if args[:2] == ("issue", "view") and "labels,comments" in args:
            return json.dumps({"labels": [], "comments": self.weg_kommentare(args[2])})
        if args[:2] == ("pr", "list"):
            return "[]"
        if args[:2] == ("issue", "view") and "comments" in args:
            return json.dumps({"comments": [{"body": "PRAXIS-LAUF GRUEN commit=" + "a" * 40
                + " datum=2026-12-04 art=code", "createdAt": "2026-12-04T00:00:00Z"}]})
        if args[:2] == ("issue", "view"):
            # V7 (Audit 8b8145886679 cr-1): `_ks_bau_marke_gesetzt` liest `--json labels`; Alt-Fake hat keine Marken.
            return json.dumps({"state": self.state, "labels": [], "number": int(args[2]),
                               "parent": None, "subIssues": {"nodes": [], "totalCount": 0}})
        if self.gh_fehler:
            raise ot.Abbruch("gh kaputt")
        self.effects.append(("gh", *args))
        if args[:2] == ("issue", "close"):
            self.state = "CLOSED"
        if args[:2] == ("issue", "reopen"):
            self.state = "OPEN"
        return ""

    def orca(self, *args):
        self.calls.append(("orca", *args))
        if self.orca_fehler:
            raise ot.Abbruch("Orca nicht erreichbar")
        if args[:2] == ("worktree", "list"):
            entries = [{"id": "repo-id::" + str(self.target), "path": str(self.target),
                        "branch": "refs/heads/" + self.zweig, "repoId": "repo-id",
                        "childWorktreeIds": [], "parentWorktreeId": None}] if self.entry else []
            return {"worktrees": entries, "truncated": False, "hostScope": {"omittedHostIds": []}}
        if args[:2] == ("repo", "list"):
            return {"repos": list(self.repos)}
        if args[:2] == ("agent", "list"):
            # Der gemeinsame ordnerlose Abschluss liest jetzt auch die Sitzungs-Metadaten.
            return {"agents": [], "truncated": False, "hostScope": {"omittedHostIds": []}}
        assert args == ("worktree", "rm", "--worktree", "id:repo-id::" + str(self.target), "--delete-branch")
        self.effects.append(("orca", *args))
        if self.rm_entregistriert:
            self.ziele = []           # Muster M2a/M2b: Git hat die Registrierung schon entfernt
        if self.rm_fehler:
            raise (self.rm_fehler_art or ot.Abbruch)("Ordner belegt")
        if self.rm_ohne_wirkung:
            return {}                 # Muster M2b: Exit 0, Ordner bleibt (ein Prozess haelt eine Datei)
        # Nur selbst angelegte leere Wegwerf-Ordner; kein echter orca-/git-Aufruf.
        self.target.rmdir()
        self.branch = self.branch_bleibt
        self.entry = False
        return {}

    def handgriffe_offen(self, nr, entscheid=None):
        return None

    def handgriffe_wirken(self, nr, plan):
        return []

    def protokoll(self, *args):
        self.effects.append(("protokoll", *args))

    def marke(self, nr):
        self.effects.append(("marke", nr))

    def board(self):
        self.effects.append(("board",))


def test_papier_abschnitt_in_auftrag_idempotent(tmp_path):
    """B'2.2/18: ein gemeinsamer Ersetzer darf Werkstueck und Starter nicht fressen."""
    from scripts import ticket_sitzung as ts
    n = ot.Naht()
    issue = {"number": "9001", "url": "https://example.invalid/9001"}
    werk = "## Werkstück\nUnveraendert\n\n"
    starter = "Starter: orca_session_id:test\nStarter-Ticket: 12\n"
    datei = tmp_path / "Auftrag.md"
    alt = "## Papier\nAlter Papier-Abschnitt\n\n"
    for vorlage in (alt + werk + starter, werk + alt + starter):
        datei.write_text(vorlage, encoding="utf-8")
        for name in ("papier-alt", "papier-neu"):
            pfad = tmp_path / name
            block = ts._papier_abschnitt("9001", "ticket/9001-x", pfad)
            n.werkstueck_eintragen(tmp_path, issue, "kalter-stern", pfad, titel="Papier", textblock=block)
        text = datei.read_text(encoding="utf-8")
        assert text.count("## Papier\n") == 1
        assert "papier-alt" not in text and str(pfad) in text
        assert "Hans-Henschel/kalter-stern" in text and "ticket/9001-x" in text
        assert "landen 9001 --papier" in text and "nicht landen" not in text
        assert text.replace(block, "") == werk + starter


def test_worktrees_laesst_papier_baum_nicht_als_ticket_ordner_zu(tmp_path, monkeypatch):
    """B'2.4/23: Papier ist immer ausgeschlossen, auch bei alt."""
    from scripts import ticket_sitzung as ts
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(tmp_path / "ablage"))
    monkeypatch.setenv("KS_TICKET_WEG", "alt")      # V7 (B′7.3 (c)): Alt-Weg ausdruecklich; Vorgabe ist jetzt ks-bau
    w = FakeAuf(tmp_path, monkeypatch)
    papier = ts.papier_pfad("2700")
    w.ziele = [(w.basis_dir / "2700", "ticket/2700-x"), (papier, "ticket/2700-x")]
    assert [(z.pfad, z.repo) for z in ot.worktrees(w)] == [(w.basis_dir / "2700", None)]
    # Echter Wiederholungs-Ablauf: nur ein Ziel, kein zweiter create trotz Papier im Git-Bestand.
    w.ziele[0][0].mkdir(parents=True)
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert orca_calls(w, "worktree", "create") == []
    nachlauf = tmp_path / "nachlauf"
    nachlauf.mkdir()
    n = FakeNeustart(nachlauf, monkeypatch)
    n.ziele.append((papier, n.zweig))
    plan = ot.neustart_plan(n, "2700", "sess-mini-1")
    assert plan["ordner"] == n.ordner and "worktree-anzahl" not in plan["fehler_codes"]


def test_worktrees_vereinigt_ks_bau_klon_nur_bei_schalter_an(tmp_path, monkeypatch):
    # V7 (B′7.3b (b), Ticket #5280, Plan V5): die Klon-Ordner sind eine zweite Quelle, sobald der Klon ein Git-Ordner
    # ist, unabhaengig vom Schalter (die Klon-Quelle haengt am Ticket, nicht am Schalter; T7-46 prueft den Rest).
    # Der Test hiess "nur bei Schalter an"; die Aussage "bei `ks-bau` ist der Klon eine Quelle" bleibt, die Aussage
    # "bei `alt` nicht" ist bewusst aufgegeben und wird jetzt umgekehrt belegt.
    import ticket_sitzung as ts
    klon = tmp_path / "ks-bau" / "_haupt"
    (klon / ".git").mkdir(parents=True)
    monkeypatch.setattr(ts, "grundkopie_von", lambda projekt: klon)
    calls = []
    def git(*args, **kw):
        calls.append(kw)
        roh = (f"worktree {tmp_path / '9102'}\0branch refs/heads/ticket/9102-x\0\0"
               if kw.get("cwd") == klon else "")
        return SimpleNamespace(stdout=roh)
    n = SimpleNamespace(git=git, grundkopie_pfad=lambda projekt: klon)   # V7 (#5280): `worktrees()` fragt den Klon ueber die Naht
    monkeypatch.setenv("KS_TICKET_WEG", "ks-bau")
    assert [(z.nr, z.repo) for z in ot.worktrees(n)] == [("9102", klon)]
    calls.clear()
    monkeypatch.setenv("KS_TICKET_WEG", "alt")
    assert [(z.nr, z.repo) for z in ot.worktrees(n)] == [("9102", klon)] and calls == [{}, {"cwd": klon}]


def test_ende_ks_bau_ordner_schreibend_gesperrt_lesend_nicht_geprueft(tmp_path, monkeypatch, capsys):
    """B'2.4/25: ks-bau erreicht seinen eigenen Kern, alter Weg unveraendert.

    B′5 hebt E8 auf; die Schutzabsicht (kein Steuer-Urteil gegen ROOT) prüft Test 29.
    V7: B'5.5 ersetzt die Sperre in (b) durch den geprueften Mehrseiten-Kern;
    die Schutzabsicht (nie Alt-Verwerfen fuer ks-bau) bleibt geprueft. Teil (d) bleibt.
    """
    w = Fake(tmp_path, monkeypatch)
    ziel = ot.Ziel(w.target, w.zweig, repo=tmp_path / "klon")
    def kern(naht, nr, wort, ziel, **kw):
        assert naht is w and nr == ziel.nr and ziel.repo is not None
        raise ot.Abbruch("KS-BAU-KERN ERREICHT")
    monkeypatch.setattr(ot, "verwerfen_ks_bau", kern)
    for pfad in (w.target, tmp_path / "fehlt"):
        with pytest.raises(ot.Abbruch, match="KS-BAU-KERN ERREICHT"):
            ot.verwerfen(w, ot.Ziel(pfad, w.zweig, repo=ziel.repo), "ja", {})
    assert ot.pruefen(w, ot.Ziel(w.target, w.zweig), "", True, repo_wurzeln={}).urteil == "raeumbar"
    assert w.effects == []


@pytest.fixture
def welt(tmp_path, monkeypatch):
    return Fake(tmp_path, monkeypatch)


def run(welt, *args):
    return ot.main(["ende", "--ticket", "2118", *args], naht=welt)


@pytest.fixture
def fern_ende_3202(welt, tmp_path, monkeypatch):
    """V4: kompletter Terminal-/Python-Weg, nur Orca/gh/Git sind Ersatzprogramme.

    H6: 30 s pro Ersatzprogramm (Test-Sicherungsdeckel, keine Produkt-Zeitgrenze).
    """
    ziel = tmp_path / "razer-ordner"
    ziel.mkdir()
    stand = tmp_path / "razer.json"
    programm = tmp_path / "orca_ende_ersatz.py"
    programm.write_text('''import base64
import contextlib
import io
import json
import os
import re
import sys
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, REPO)
sys.path.insert(0, str(Path(REPO) / "scripts"))
# Leichte Orca-Aufrufe laden keine Produkt-Bibliothek. Nur terminal read
# braucht sie fuer den wirklich transportierten Quelltext.
STAND = Path(STAND_PFAD)
PROGRAMM = str(Path(__file__))

def lesen():
    return json.loads(STAND.read_text(encoding="utf-8"))

def schreiben(s):
    STAND.write_text(json.dumps(s), encoding="utf-8")

def effekt(*args):
    s = lesen()
    s["effects"].append(list(args))
    if args[:2] == ("issue", "close"):
        s["state"] = "CLOSED"
    schreiben(s)

class FernNaht:
    def prozess(self, argv, cwd, erlaubt=(0,), zeit=None):
        # H6: jeder echte Kindprozess ist begrenzt und ohne Terminal-Eingabe.
        import subprocess
        from scripts.start_hilfe import verborgen_kwargs
        p = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                           stdin=subprocess.DEVNULL, timeout=30, **verborgen_kwargs())
        if p.returncode not in erlaubt:
            raise ot.Abbruch(p.stderr + p.stdout)
        return p

    def git(self, *args, cwd=None, erlaubt=(0,)):
        s = lesen()
        out, code = "", 0
        if args[:2] == ("worktree", "list"):
            if s["present"]:
                out = "worktree " + s["path"] + "\\0branch refs/heads/ticket/2118-test\\0\\0"
        elif args[0] == "merge-base":
            code = s.get("ancestor", 0)
        elif args[0] == "status":
            out = s.get("dirty", "")
        elif args[0] == "ls-files":
            out = ""
        elif args[:2] == ("branch", "--list"):
            out = "ticket/2118-test" if s["branch"] else ""
        elif args[:2] == ("branch", "-D"):
            effekt("branch", "-D", args[2])
            s = lesen()
            s["branch"] = False
            schreiben(s)
        elif args[:3] == ("ls-remote", "--heads", "origin"):
            pass                      # V7 (B'7.3b, #5280): `weg_von()` liest origin; am razer steht dort kein Zweig
        elif args[:3] == ("remote", "get-url", "origin"):
            # V7 (U6 F3): `ohne_ordner_beenden` liest die Skript-Herkunft (`_skript_weg`); Alt-Klon am razer ist `kalter-stern`.
            out = "https://github.com/Hans-Henschel/kalter-stern.git"
        elif args[0] != "log" and args[:2] != ("fetch", "origin"):
            raise AssertionError(args)
        return SimpleNamespace(stdout=out, returncode=code)

    def gh(self, *args):
        if args[:2] == ("repo", "view"):                      # #6506: Namensabfrage vor der PR-Suche
            return json.dumps({"nameWithOwner": args[2] if args[2] != "--json" else "Hans-Henschel/kalter-stern"})
        if args[:2] == ("pr", "list"):
            return "[]"
        if args[:2] == ("issue", "view") and "labels,comments" in args:
            # V7 (B'7.3b, #5280): Alt-Welt am razer: ein Ticket mit Zweig traegt den Alt-Ruhe-Vermerk (Grund wie in `Fake`).
            return json.dumps({"labels": [], "comments": [{"body": "<!-- ks-ruht #2118 ticket/2118-test@" + "b" * 40
                + " -->", "createdAt": "2026-12-16T10:00:00Z"}]})
        if args[:2] == ("issue", "view") and "comments" in args:
            return json.dumps({"comments": [{"body": "PRAXIS-LAUF GRUEN commit=" + "a" * 40
                + " datum=2026-12-04 art=code", "createdAt": "2026-12-04T00:00:00Z"}]})
        if args[:2] == ("issue", "view"):
            # V7 (Audit 8b8145886679 cr-1): `_ks_bau_marke_gesetzt` liest `--json labels`; Alt-Fake hat keine Marken.
            return json.dumps({"state": lesen()["state"], "labels": []})
        effekt(*args)
        return ""

    def grundkopie_pfad(self, projekt):
        assert projekt in ("ks-bau", "kalter-stern")    # V7 (#5280, cr-4): die Weg-Erkennung fragt auch das Papier-Repo ueber die Naht
        # #6080: am virtuellen Ziel denselben Code-Klon wie in dessen Repo-Liste belegen.
        if projekt == "ks-bau" and os.environ.get("KS_TEST_FERN_ORT") == str(STAND):
            return Path("D:/test/bau")
        return Path(lesen()["path"]).parent / (projekt + "-nicht-vorhanden")

    def werkstueck_pfad(self, projekt, nr):             # V7 (#5280, cr-4): Papier-Ordner ueber die Naht
        return Path(lesen()["path"]).parent / (projekt + "-werkstuecke-nicht-vorhanden") / str(nr)

    def papier_soll(self, nr):                           # V7 (#5280, Sammel-Nachbesserung 2, cr-3): Vertrag der Naht, `weg_erkennen()` ruft ihn
        return self.werkstueck_pfad("kalter-stern", nr)  # Fake ohne `KS_PAPIER_ROOT`: Standard-Ort wie `Naht.papier_soll()`

    def werkstuecke(self, nr):
        return []

    def stellung(self, nr, *, planer=False):
        return lesen().get("stellung", "an"), "Test-Tafel"

    def handgriffe_offen(self, nr, entscheid=None):
        return None

    def handgriffe_wirken(self, nr, plan):
        return []

    def protokoll(self, *args):
        effekt("protokoll", *args)

    def marke(self, nr):
        effekt("marke", nr)

    def board(self):
        effekt("board")

args = sys.argv[1:]
s = lesen()
vor_ort = os.environ.get("KS_TEST_FERN_ORT") == str(STAND)
if vor_ort:
    # Aufruf aus dem transportierten Quelltext: laeuft am Razer lokal, dort ist "razer"
    # kein gekoppelter Server (echtes Orca: ok:false, Unknown Orca server in --environment).
    s["lokal_calls"].append(args)
    schreiben(s)
    if "--environment" in args:
        print(json.dumps({"ok": False, "error": {"code": "invalid_argument", "message":
              "Unknown Orca server in --environment razer: no paired Orca server is named"
              " or has id razer"}}))
        raise SystemExit(0)
else:
    s["calls"].append(args)
    schreiben(s)
    # #5329 E5 adds a local full-sight read only when the target has no folder.
    assert ("--environment" in args and args[args.index("--environment") + 1] == "razer") or args[:2] == ["worktree", "list"], args
modus = s["modus"]
result = {}
if modus == "offline":
    print(json.dumps({"ok": False, "error": {"code": "remote_runtime_unavailable"}}))
    raise SystemExit(0)
if args[:2] == ["worktree", "list"]:
    if not vor_ort and "--environment" not in args:
        print(json.dumps({"ok": True, "result": {"worktrees": [], "truncated": False,
              "hostScope": {"omittedHostIds": ["other"] if modus == "omitted" else [],
                            "omittedHostSelectors": []}}}))
        raise SystemExit(0)
    entries = ([{"id": "remote-wt", "path": s["path"], "branch": "refs/heads/ticket/2118-test",
                 "repoId": "remote-repo", "childWorktreeIds": [], "parentWorktreeId": None}]
               if s["entry"] else [])
    result = {"worktrees": entries, "truncated": modus == "truncated",
              "hostScope": {"omittedHostIds": ["other"] if modus == "omitted" else []}}
elif args[:2] == ["agent", "list"]:
    # E7.12f (h3): `wechselt`/`wechselt_unlesbar` liefern die ersten zwei Lesungen leer und erst
    # die dritte ("arbeitet" bzw. unbekannter Zustand) - so wechselt der Zustand nach
    # der Vorpruefung im Fernweg und vor `beenden` (Lesen 1).
    n = s.get("agent_list_n", 0)
    s["agent_list_n"] = n + 1
    schreiben(s)
    if modus in ("wechselt", "wechselt_unlesbar") and n >= 2:
        zustand = "working" if modus == "wechselt" else "unbekannt"
        result = {"agents": [{"orcaSessionId": "remote-session", "state": zustand,
                              "worktreeId": "remote-wt"}], "truncated": False,
                  "hostScope": {"omittedHostIds": []}}
    else:
        zustaende = {"working": "working", "done-offen": "done", "done-zu": "done"}
        agents = ([{"orcaSessionId": "remote-session", "state": zustaende[modus],
                    "worktreeId": "remote-wt"}] if modus in zustaende else [])
        result = {"agents": agents, "truncated": modus == "agent-truncated",
                  "hostScope": {"omittedHostIds": ["other"] if modus == "agent-omitted" else []}}
elif args[:2] == ["agent", "show"]:
    result = {"places": [{"kind": "chat"}] if modus == "done-offen" else []}
elif args[:2] == ["repo", "list"]:
    result = {"repos": [{"id": "remote-repo", "path": s["path"]}] if modus == "repo-root" else []}
    if "--environment" in args:
        # #6080: Ziel-Code-Klon fuer den Fern-Aufrufer, lokale Repo-Tests bleiben unveraendert.
        result["repos"].append({"id": "remote-code", "path": "D:/test/bau",
                               "gitRemoteIdentity": {"canonicalKey": "github.com/Hans-Henschel/ks-bau"}})
elif args[:2] == ["worktree", "rm"]:
    assert "--delete-branch" in args
    assert args[args.index("--worktree") + 1] == "id:remote-wt"
    effekt("worktree", "rm")
    Path(s["path"]).rmdir()  # eigener leerer Test-Ordner
    s = lesen()
    s.update(present=False, entry=False, branch=s.get("branch_bleibt", False))
    schreiben(s)
elif args[:2] == ["terminal", "create"]:
    s["command"] = args[args.index("--command") + 1]
    schreiben(s)
    result = {"terminal": {"handle": "test-ende"}}
elif args[:2] == ["terminal", "read"]:
    # Genau die getestete Fassung einmal laden (kein Import plus zweites exec).
    import importlib.util
    spec = importlib.util.spec_from_file_location("scripts.orca_ticket", MODUL_PFAD)
    ot = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = ot
    sys.modules["orca_ticket"] = ot
    spec.loader.exec_module(ot)
    ot.ROOT = Path(REPO)
    FernNaht.orca = ot.Naht.orca
    FernNaht.sitzungen_im = ot.Naht.sitzungen_im
    FernNaht.sitzung_offen = ot.Naht.sitzung_offen
    ot.ORCA_BEFEHL = (sys.executable, PROGRAMM)
    ot.Naht = FernNaht
    # Fuehrt GENAU den transportierten Funktionsquelltext aus (kein vorgefertigtes Gruen).
    kodiert = re.search(r"b64decode\\(''([A-Za-z0-9+/=]+)''\\)", s["command"]).group(1)
    aus = io.StringIO()
    exitcode = 0
    with contextlib.redirect_stdout(aus), contextlib.redirect_stderr(aus):
        try:
            # Neue lesende Standardbibliotheks-Naht bleibt in derselben virtuellen Git-Welt.
            from unittest.mock import patch
            import subprocess
            original_run = subprocess.run

            def fern_run(argv, **kwargs):
                if argv[0] != 'git' or argv[1:3] not in (
                        ['branch', '--list'], ['worktree', 'list'], ['merge-base', '--is-ancestor']):
                    return original_run(argv, **kwargs)
                ergebnis = FernNaht().git(*argv[1:])
                if '--porcelain' in argv:
                    ergebnis.stdout = ergebnis.stdout.replace('\\0', '\\n')
                return ergebnis

            # Der lokale Ort lebt nur in diesem Prozess und seinen Kindern.
            # Selbst ein harter Abbruch hinterlaesst keinen globalen Stand.
            with patch.dict(os.environ, {"KS_TEST_FERN_ORT": str(STAND)}), patch('subprocess.run', side_effect=fern_run):
                exec(base64.b64decode(kodiert), {})
        except SystemExit as exc:
            # #867 Befund 2: der transportierte Code faengt Ausnahmen selbst (KS_ENDE_FEHLER-Zeile)
            # und beendet mit Exit 1; wie am echten Terminal bleibt vom Abbruch die Exit-Nummer.
            exitcode = exc.code if isinstance(exc.code, int) else 1
        except Exception as exc:
            print(type(exc).__name__ + ": " + str(exc))
            exitcode = 1
    result = {"terminal": {"tail": aus.getvalue().splitlines() + ["KS_ENDE_EXIT " + str(exitcode)],
                           "nextCursor": 1, "status": "running"}}
elif args[:2] != ["terminal", "close"]:
    raise AssertionError(args)
print(json.dumps({"ok": True, "result": result}))
'''.replace("REPO)", repr(str(ot.ROOT)) + ")")
        .replace("Path(REPO)", "Path(" + repr(str(ot.ROOT)) + ")")
        .replace("MODUL_PFAD", repr(str(Path(ot.__file__).resolve())))
        .replace("Path(STAND_PFAD)", "Path(" + repr(str(stand)) + ")"), encoding="utf-8")
    daten = {"path": str(ziel), "present": True, "entry": True, "branch": True,
             "state": "OPEN", "modus": "ok", "effects": [], "calls": [], "lokal_calls": []}
    stand.write_text(json.dumps(daten), encoding="utf-8")
    original_prozess = ot.Naht.prozess

    def prozess(argv, cwd, erlaubt=(0,), zeit=None):
        # Test-Sicherungsdeckel fuer den gesamten verschachtelten Ersatz-Lauf: 60 s.
        return original_prozess(welt, argv, cwd, erlaubt, zeit=60)

    monkeypatch.setattr(ot, "ORCA_BEFEHL", (sys.executable, str(programm)))
    monkeypatch.setattr(welt, "prozess", prozess, raising=False)
    monkeypatch.setattr(welt, "orca", ot.Naht.orca.__get__(welt))

    def konfigurieren(**werte):
        daten.update(werte)
        stand.write_text(json.dumps(daten), encoding="utf-8")
        if not daten["present"]:
            ziel.rmdir()

    return SimpleNamespace(welt=welt, ziel=ziel, konfigurieren=konfigurieren,
                           lesen=lambda: json.loads(stand.read_text(encoding="utf-8")))


@pytest.mark.parametrize("vorhanden", [False, True])
def test_3202_ende_rechner_raeumt_nur_am_razer_und_schliesst(fern_ende_3202, capsys, vorhanden):
    f = fern_ende_3202
    f.konfigurieren(present=vorhanden, entry=vorhanden, branch=vorhanden)
    assert run(f.welt, "--rechner", "razer", "--hans-wort", "schliessen") == 0
    s = f.lesen()
    assert s["state"] == "CLOSED" and not f.ziel.exists()
    assert (["worktree", "rm"] in s["effects"]) is vorhanden
    assert s["effects"][-2:] == [["marke", "2118"], ["board"]]
    assert f.welt.effects == [] and f.welt.target.is_dir()
    # #5329: the folderless variant additionally reads full local peer sight before retry.
    assert all(("--environment" in a and a[a.index("--environment") + 1] == "razer")
               or (not vorhanden and a[:2] == ["worktree", "list"]) for a in s["calls"])
    assert s["lokal_calls"] and all("--environment" not in a for a in s["lokal_calls"])
    assert "Ticket zu" in capsys.readouterr().out


@pytest.mark.parametrize("modus", ["done-offen", "done-zu"])
def test_3202_ende_rechner_done_sitzung_sperrt_nicht(fern_ende_3202, capsys, modus):
    """done-Sitzung (Chat offen oder zu) sperrt wie lokal nicht: Razer-Ende schliesst und raeumt."""
    f = fern_ende_3202
    f.konfigurieren(modus=modus)
    assert run(f.welt, "--rechner", "razer", "--hans-wort", "schliessen") == 0
    s = f.lesen()
    assert s["state"] == "CLOSED" and not f.ziel.exists() and ["worktree", "rm"] in s["effects"]
    assert "laeuft noch" not in capsys.readouterr().err


@pytest.mark.parametrize("modus", ["omitted", "truncated", "agent-omitted", "agent-truncated", "offline",
                                  "working", "repo-root"])
def test_3202_ende_rechner_unsicher_bricht_ohne_aenderung_ab(fern_ende_3202, capsys, modus):
    f = fern_ende_3202
    f.konfigurieren(modus=modus)
    assert run(f.welt, "--rechner", "razer", "--hans-wort", "schliessen") == 1
    s = f.lesen()
    assert s["state"] == "OPEN" and s["effects"] == [] and f.ziel.is_dir()
    assert f.welt.effects == []
    err = capsys.readouterr().err
    assert "ABBRUCH" in err and "Ersatz:" in err
    if modus == "offline":
        assert "remote_runtime_unavailable" in err
        assert not any(a[:2] == ["terminal", "create"] for a in s["calls"])
    if modus == "working":
        assert "Kind arbeitet wieder" in err   # Schutz liegt in beenden() wie lokal


@pytest.mark.parametrize("modus", ["wechselt", "wechselt_unlesbar"])
def test_e712f_fernweg_zustand_wechselt_nach_sitzungen_teilen(fern_ende_3202, capsys, modus):
    """Test (h3): wechselt der Zustand nach der Vorpruefung auf `working` (oder wird unlesbar),
    bricht der ferne Weg mit "Kind arbeitet wieder" bzw. "Orca-Zustand nicht bestimmbar" vor jeder
    Wirkung ab - nicht mit "Sitzung am Ordner ... laeuft noch" (Vorgabe (d))."""
    f = fern_ende_3202
    f.konfigurieren(modus=modus)
    assert run(f.welt, "--rechner", "razer", "--hans-wort", "schliessen") == 1
    err = capsys.readouterr().err
    s = f.lesen()
    assert s["effects"] == [] and s["state"] == "OPEN" and f.ziel.is_dir()
    if modus == "wechselt_unlesbar":
        assert "Orca-Zustand nicht bestimmbar" in err
    else:
        assert "Kind arbeitet wieder" in err
        assert "laeuft noch" not in err


def test_5982_abgebrochener_fernlauf_laesst_attrappe_benutzbar(fern_ende_3202):
    """Naechster: test_e712f_fernweg_lesungen_tragen_umgebung.

    Neu: harter Abbruch von terminal read darf den virtuellen Ort nicht fuer
    spaetere close-/Lese-Aufrufe festhalten. H1: os._exit nur im gehaltenen Kind;
    H6/V1: echte Prozessgrenze ist hier das gepruefte Verhalten, Deckel bleibt 30 s.
    """
    import base64

    f = fern_ende_3202
    code = base64.b64encode(b"import os; os._exit(23)").decode("ascii")
    f.konfigurieren(command="b64decode(''" + code + "'')")
    p = subprocess.run([*ot.ORCA_BEFEHL, "terminal", "read", "--environment", "razer"],
                       stdin=subprocess.DEVNULL, capture_output=True, text=True,
                       timeout=30, **verborgen_kwargs())
    assert p.returncode == 23, p.stdout + p.stderr
    f.welt.orca("terminal", "close", "--environment", "razer")
    f.welt.orca("agent", "list", "--environment", "razer")
    s = f.lesen()
    assert "vor_ort" not in s
    assert s["calls"][-2:] == [["terminal", "close", "--environment", "razer", "--json"],
                               ["agent", "list", "--environment", "razer", "--json"]]
    assert s["lokal_calls"] == []


def test_5982_leichte_aufrufe_laden_orca_ticket_nicht(fern_ende_3202):
    """Naechster: test_5982_abgebrochener_fernlauf_laesst_attrappe_benutzbar.

    Nur hier: echte leichte Attrappen-Aufrufe pruefen die Importgrenze statt Zeit.
    V1: ein frischer Interpreter je Aufruf ist genau die zu pruefende Ladegrenze.
    """
    code = (
        "import runpy, sys\n"
        "class ImportGrenze:\n"
        "    def find_spec(self, fullname, path=None, target=None):\n"
        "        if fullname in ('orca_ticket', 'scripts.orca_ticket'):\n"
        "            raise AssertionError('leichter Aufruf laedt orca_ticket')\n"
        "sys.meta_path.insert(0, ImportGrenze())\n"
        "programm = sys.argv.pop(1)\n"
        "runpy.run_path(programm, run_name='__main__')\n")
    for args in [("agent", "list"), ("worktree", "list"), ("terminal", "close")]:
        p = subprocess.run([sys.executable, "-c", code, ot.ORCA_BEFEHL[1], *args,
                            "--environment", "razer", "--json"],
                           stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           timeout=30, **verborgen_kwargs())
        assert p.returncode == 0, p.stdout + p.stderr
        assert json.loads(p.stdout)["ok"] is True
    assert len(fern_ende_3202.lesen()["calls"]) == 3


def test_e712f_fernweg_lesungen_tragen_umgebung(fern_ende_3202):
    """Test (h2): die Lesungen des fernen Wegs tragen `--environment <umgebung>`; die Lesungen
    innerhalb von `beenden` laufen am Klon lokal (ohne `--environment`, wie bisher)."""
    f = fern_ende_3202
    f.konfigurieren(modus="ok")
    assert run(f.welt, "--rechner", "razer", "--hans-wort", "schliessen") == 0
    s = f.lesen()
    aussen = [a for a in s["calls"] if a[:2] in (["agent", "list"], ["worktree", "list"])]
    assert aussen and all(a[a.index("--environment") + 1] == "razer" for a in aussen)
    innen = [a for a in s["lokal_calls"] if a[:2] == ["agent", "list"]]
    assert len(innen) >= 1                      # `beenden` liest den Zustand selbst
    assert all("--environment" not in a for a in s["lokal_calls"])


@pytest.mark.parametrize("werte", [{"dirty": " M wichtig.py"}, {"ancestor": 1}, {"stellung": "an"}])
def test_3202_ende_rechner_bestehende_sicherungen(fern_ende_3202, werte):
    f = fern_ende_3202
    f.konfigurieren(**werte)
    wort = [] if werte == {"stellung": "an"} else ["--hans-wort", "schliessen"]
    assert run(f.welt, "--rechner", "razer", *wort) == 1
    assert f.lesen()["effects"] == [] and f.ziel.is_dir()


def test_3202_ende_rechner_restzweig_nach_frischem_beleg(fern_ende_3202):
    f = fern_ende_3202
    f.konfigurieren(branch_bleibt=True)
    assert run(f.welt, "--rechner", "razer", "--hans-wort", "schliessen") == 0
    assert ["branch", "-D", "ticket/2118-test"] in f.lesen()["effects"]


def test_3202_ende_rechner_pruefen_ohne_wirkung(fern_ende_3202):
    f = fern_ende_3202
    assert run(f.welt, "--rechner", "razer", "--pruefen") == 0
    assert f.lesen()["effects"] == [] and f.ziel.is_dir()


@pytest.mark.parametrize("modus", ["omitted", "truncated", "offline"])
def test_3202_ende_rechner_fehlender_ordner_ist_kein_vollstaendigkeitsersatz(fern_ende_3202, modus, capsys):
    f = fern_ende_3202
    f.konfigurieren(present=False, entry=False, branch=False, modus=modus)
    # V7: #5329 E5 supersedes omitted permission; complete peer sight is mandatory.
    assert run(f.welt, "--rechner", "razer", "--hans-wort", "schliessen") == 1
    s = f.lesen()
    assert s["effects"] == [] and s["state"] == "OPEN"
    if modus == "omitted":
        assert "nicht belegbar" in capsys.readouterr().err
    assert not any(a[:2] == ["worktree", "rm"] for a in s["calls"])


@pytest.mark.parametrize("ancestor,erwartet", [(0, 0), (1, 1)])
def test_3202_ende_rechner_fehlender_ordner_restzweig(fern_ende_3202, ancestor, erwartet):
    f = fern_ende_3202
    f.konfigurieren(present=False, entry=False, branch=True, ancestor=ancestor)
    assert run(f.welt, "--rechner", "razer", "--hans-wort", "schliessen") == erwartet
    s = f.lesen()
    if erwartet:
        assert s["effects"] == [] and s["state"] == "OPEN"
    else:
        assert ["branch", "-D", "ticket/2118-test"] in s["effects"] and s["state"] == "CLOSED"
    assert not any(a[:2] == ["worktree", "rm"] for a in s["calls"])


def test_b6_b14_schliessen_raeumt_und_meldet_eine_zeile(welt, capsys):
    assert run(welt, "--hans-wort", "schliessen") == 0
    assert welt.state == "CLOSED" and not welt.target.is_dir()
    assert not welt.branch and not welt.entry
    assert welt.effects[-2:] == [("marke", "2118"), ("board",)]
    out = capsys.readouterr().out
    assert len(out.splitlines()) == 1
    assert "Ticket zu · Ordner weg · Zweig weg · Orca-Eintrag weg" in out
    assert welt.calls.index(("fetch",)) < next(i for i, c in enumerate(welt.calls) if c[0:2] == ("git", "merge-base"))


def test_b7_ungelandet_ohne_wirkung(welt, capsys):
    welt.ancestor = 1
    assert run(welt, "--hans-wort", "schliessen") == 1
    assert "ungelandet" in capsys.readouterr().out
    assert welt.effects == [] and welt.target.is_dir() and welt.state == "OPEN"


def test_ungesichert_liste_und_keine_wirkung(welt, capsys):
    welt.status = " M wichtige.py\n?? unbekannt.txt\n"
    assert run(welt, "--hans-wort", "schliessen") == 1
    assert "wichtige.py" in capsys.readouterr().out
    assert welt.effects == []


def test_ticket_sitzung_darf_nicht(welt, capsys):
    (welt.caller / "Auftrag.md").write_text("## Rolle\nTicket-Sitzung: Test\n", encoding="utf-8")
    assert run(welt, "--hans-wort", "ja") == 1
    assert "nur Manager oder Planer" in capsys.readouterr().err
    assert welt.calls == [] and welt.effects == []


def test_eigener_ordner_abbruch(welt, capsys):
    welt.ziele = [(welt.caller, welt.zweig)]
    assert run(welt, "--hans-wort", "ja") == 1
    assert "eigener Ordner" in capsys.readouterr().err
    assert welt.effects == []


@pytest.mark.parametrize("st,wort,loescht", [("an", "ja", True), ("aus", None, True),
                                           ("semi", None, False), ("semi", "ja", True)])
def test_b15_tafel_stellungen(welt, capsys, st, wort, loescht):
    welt.st = st
    assert run(welt, *(["--hans-wort", wort] if wort else [])) == 0
    assert welt.state == "CLOSED"
    assert welt.target.is_dir() is not loescht
    assert any(c[0] == "protokoll" for c in welt.effects) is (st != "an")
    output = capsys.readouterr()
    if not loescht:
        kommentar = next(c for c in welt.effects if c[:3] == ("gh", "issue", "comment"))[-1]
        assert "Ticket zu, Ordner noch da" in kommentar
        assert "semi: Loeschen braucht --hans-wort; Hans muss abhaken" in kommentar
        # #5586: stderr bleibt Urtext; nur der Versand traegt die exakte Endmarke.
        assert kommentar == output.err.removesuffix("\n") + "\n\n<!-- ks-sitzung ende-2118 -->"
        assert "Ticket zu · Ordner noch da" in output.out


def test_b15_an_braucht_wort_vor_fetch(welt, capsys):
    assert run(welt) == 1
    assert "Schließen braucht Hans' Wort" in capsys.readouterr().err
    assert not any(c[0:2] == ("git", "fetch") for c in welt.calls)
    assert welt.effects == []


def test_b8_alle_pruefen_ohne_fetch_oder_wirkung(welt, capsys):
    welt.state = "CLOSED"
    welt.ziele.append((welt.caller.parent / "detached", "fremder-zweig"))
    assert ot.main(["ende", "--alle-pruefen"], naht=welt) == 0
    out = capsys.readouterr().out
    assert "raeumbar · Ticket CLOSED" in out and "kein Ticket-Zweig" in out
    assert "Zusammenfassung: raeumbar 1 · raeumbar-offen 0" in out
    assert out.splitlines()[-1] == "--tickets 2118"
    assert welt.effects == [] and not any(c[0:2] == ("git", "fetch") for c in welt.calls)


@pytest.mark.parametrize("stellung", ["an", "semi"])
def test_b8_sammel_wort_raeumt_nur_gelistete(welt, capsys, stellung):
    welt.st = stellung
    welt.state = "CLOSED"
    assert ot.main(["ende", "--alle-pruefen"], naht=welt) == 0
    assert capsys.readouterr().out.splitlines()[-1] == "--tickets 2118"
    spaeter = welt.caller.parent / "spaeter raeumbar"
    spaeter.mkdir()
    welt.ziele.append((spaeter, "ticket/2119-spaeter"))
    welt.ziele.append((welt.caller.parent / "detached", "fremder-zweig"))
    welt.calls.clear()
    assert ot.main(["ende", "--alle-pruefen", "--sammel-wort", "Liste freigegeben",
                    "--tickets", "2118"], naht=welt) == 0
    assert not welt.target.exists()
    assert spaeter.is_dir()
    assert not any(c[:2] == ("stellung", "2119") for c in welt.calls)
    assert not any(c[:4] == ("gh", "issue", "close", "2119") for c in welt.effects)
    assert len([c for c in welt.effects if c[:3] == ("orca", "worktree", "rm")]) == 1
    assert not any(c[:3] == ("gh", "issue", "close") for c in welt.effects)
    assert ("fetch",) in welt.calls


def test_b8_sammel_ohne_tickets_bricht_vor_jeder_aenderung_ab(welt, capsys):
    with pytest.raises(SystemExit) as exc:
        ot.main(["ende", "--alle-pruefen", "--sammel-wort", "Liste freigegeben"], naht=welt)
    assert exc.value.code == 2
    assert "verlangt --tickets" in capsys.readouterr().err
    assert welt.calls == [] and welt.effects == []
    assert welt.target.is_dir() and welt.state == "OPEN" and welt.branch and welt.entry


@pytest.mark.parametrize("tickets", ["", "0", "-1", "2118,", "2118,fremd"])
def test_b8_ungueltige_ticketliste_ohne_wirkung(welt, tickets):
    with pytest.raises(SystemExit) as exc:
        ot.main(["ende", "--alle-pruefen", "--sammel-wort", "ja", "--tickets", tickets], naht=welt)
    assert exc.value.code == 2
    assert welt.calls == [] and welt.effects == [] and welt.target.is_dir()


def test_b8_gelistetes_nach_fetch_ungesichert_bleibt_stehen(welt, monkeypatch, capsys):
    welt.state = "CLOSED"
    git = welt.git

    def git_mit_aenderung(*args, **kwargs):
        if args[:2] == ("fetch", "origin"):
            welt.status = " M nachtraeglich.py\n"
        return git(*args, **kwargs)

    monkeypatch.setattr(welt, "git", git_mit_aenderung)
    assert ot.main(["ende", "--alle-pruefen", "--sammel-wort", "ja",
                    "--tickets", "2118"], naht=welt) == 0
    assert "ungesichert; bleibt stehen" in capsys.readouterr().out
    assert welt.effects == [] and welt.target.is_dir() and welt.state == "CLOSED"


def test_b8_fehlendes_gelistetes_ticket_wird_laut_uebersprungen(welt, capsys):
    assert ot.main(["ende", "--alle-pruefen", "--sammel-wort", "ja",
                    "--tickets", "2119"], naht=welt) == 0
    assert "#2119: kein registrierter Ticket-Worktree; uebersprungen" in capsys.readouterr().out
    assert welt.effects == [] and welt.target.is_dir()


def test_pruefen_an_braucht_kein_wort_und_aendert_nichts(welt):
    assert run(welt, "--pruefen") == 0
    assert welt.effects == [] and ("fetch",) not in welt.calls


@pytest.mark.parametrize("stellung", ["an", "semi"])
@pytest.mark.parametrize("sammel", [False, True])
def test_b9_ignoriertes_mit_hans_wort_vollstaendig_listen(welt, monkeypatch, capsys, stellung, sammel):
    welt.st = stellung
    if sammel:
        welt.state = "CLOSED"
    wert = welt.target / "unbekannte Datei.bin"
    wert.write_bytes(b"abc")
    welt.ignored = [wert.name]
    orca = welt.orca

    def orca_mit_testdatei(*args):
        if args[:2] == ("worktree", "rm"):
            wert.unlink()  # Ausschliesslich die selbst angelegte tmp_path-Testdatei.
        return orca(*args)

    monkeypatch.setattr(welt, "orca", orca_mit_testdatei)
    if sammel:
        assert ot.main(["ende", "--alle-pruefen", "--sammel-wort", "Liste freigegeben",
                        "--tickets", "2118"], naht=welt) == 0
    else:
        assert run(welt, "--hans-wort", "schliessen") == 0
    assert any(c[:3] == ("orca", "worktree", "rm") for c in welt.effects)
    assert not welt.target.exists() and not wert.exists()
    output = capsys.readouterr()
    assert "unbekannte Datei.bin (3 Bytes; unbekannt)" in output.err
    assert "1 ignorierte Dateien" in output.out


def test_b16_unbekannt_aus_schliesst_ohne_loeschen(welt, capsys):
    welt.st = "aus"
    p = welt.target / "fremde.bin"
    p.write_bytes(b"12345")
    welt.ignored = [p.name]
    assert run(welt) == 0
    assert welt.state == "CLOSED" and welt.target.is_dir()
    comment = next(c for c in welt.effects if c[:3] == ("gh", "issue", "comment"))
    assert "fremde.bin (5 Bytes; unbekannt)" in comment[-1]
    assert "fremde.bin (5 Bytes; unbekannt)" in capsys.readouterr().err
    assert not any(c[0] == "orca" for c in welt.effects)
    assert welt.effects[-2:] == [("marke", "2118"), ("board",)]


def test_b8_aus_unbekannt_vorschau_ist_nicht_raeumbar(welt, capsys):
    welt.st = "aus"
    welt.state = "CLOSED"
    p = welt.target / "fremde.bin"
    p.write_bytes(b"12345")
    welt.ignored = [p.name]
    assert ot.main(["ende", "--alle-pruefen"], naht=welt) == 0
    out = capsys.readouterr().out
    assert "Ordner bleibt stehen" in out and ": raeumbar ·" not in out
    assert "Ticket CLOSED" in out and "fremde.bin (5 Bytes; unbekannt)" in out
    assert welt.effects == [] and ("fetch",) not in welt.calls


@pytest.mark.parametrize("state", ["OPEN", "CLOSED"])
def test_b8_b16_sammelwort_aus_unbekannt_loescht_nicht(welt, capsys, state):
    welt.st, welt.state = "aus", state
    p = welt.target / "fremde.bin"
    p.write_bytes(b"12345")
    welt.ignored = [p.name]
    assert ot.main(["ende", "--alle-pruefen", "--sammel-wort", "Liste freigegeben",
                    "--tickets", "2118"], naht=welt) == 0
    assert welt.state == state and welt.target.is_dir() and p.read_bytes() == b"12345"
    assert welt.branch and welt.entry
    assert not any(c[0] == "orca" for c in welt.effects)
    output = capsys.readouterr()
    if state == "OPEN":
        assert welt.effects == []
        assert "übersprungen: Ticket offen" in output.out
        return
    kommentar = next(c for c in welt.effects if c[:3] == ("gh", "issue", "comment"))
    assert "fremde.bin (5 Bytes; unbekannt)" in kommentar[-1]
    assert any(c[0] == "protokoll" for c in welt.effects)
    assert welt.effects[-2:] == [("marke", "2118"), ("board",)]
    assert "Ticket zu · Ordner noch da" in output.out
    assert len(output.out.splitlines()) == 1
    assert "fremde.bin (5 Bytes; unbekannt)" in output.err


def test_b16_aus_unbekannt_einzelwort_erlaubt_loeschen(welt, monkeypatch, capsys):
    welt.st = "aus"
    p = welt.target / "fremde.bin"
    p.write_bytes(b"12345")
    welt.ignored = [p.name]
    # Nur den externen Loescheffekt simulieren, die Freigabe bleibt echt.
    monkeypatch.setattr(Path, "rmdir", lambda self: None)
    isdir = ot.os.path.isdir
    monkeypatch.setattr(ot.os.path, "isdir", lambda p: False if Path(p) == welt.target else isdir(p))
    assert run(welt, "--hans-wort", "fremde.bin mitloeschen") == 0
    assert any(c[0] == "orca" for c in welt.effects)
    assert "Ordner weg" in capsys.readouterr().out


@pytest.mark.parametrize("p,bekannt", [("regeln/MEMORY.md", True),
    ("docs/referenz/REFERENZ_Regelkarte-Uebersicht.md", True), ("scripts/regeln_lagen.json", True),
    ("_runtime/test.txt", True), ("x/__pycache__/a.pyc", True), ("Auftrag.md", True),
    ("Uebergabe.md", True), (".write.lock", True), ("plan/_runtime/test.txt", False),
    ("wertvoll.txt", False), (".opencode/node_modules/pkg/x.js", True),
    ("vendor/node_modules/pkg/x.js", False), ("web/node_modules/pkg/x.js", False),
    ("__pycache__/x.bin", True),
    ("x/.pytest_cache/v/cache", True), ("x/.ruff_cache/data", True),
    ("x/.mypy_cache/data.json", True), ("x/compiled.pyc", True),
    ("plan/_runtime/x", False), ("x/not_node_modules/data", False),
    ("x/cache.pyc.txt", False)])
def test_bekanntheit_aus_echter_legacy_liste(welt, p, bekannt):
    assert welt.bekannt(p) is bekannt


@pytest.mark.parametrize("p", ["plan/_runtime/x.pyc", "plan/_runtime/__pycache__/a.pyc",
                               "plan/_runtime/node_modules/pkg/x.js", "plan/_runtime/.pytest_cache/v",
                               "plan/_runtime/e13/.mypy_cache/data.json",
                               "plan/_runtime/regeln/MEMORY.md", "plan/_runtime/unter/Auftrag.md",
                               "plan/_runtime/.write.lock"])
def test_plan_runtime_bleibt_trotz_zusatz_ausnahmen_unbekannt(welt, p):
    """Einwand 3 (Runde 3): `plan/_runtime/**` ist unbekannt, auch wenn die Zusatz- oder
    Legacy-Liste (node_modules, .pyc, Erzeugnisse, Auftrag.md) den Pfad sonst "bekannt" saehe -
    sonst loeschte die Tafel `abschluss=aus` eine Datei darunter ohne Einzelwort (M9 offen)."""
    assert welt.bekannt(p) is False


def test_bekanntheit_grenzt_plan_runtime_praefix_scharf(welt):
    """Gegenprobe: uebersteuert wird nur `plan/_runtime` selbst und alles darunter - ein
    Nachbarpfad ohne diesen Praefix folgt weiter der normalen Regel (`x.pyc` bleibt bekannt)."""
    assert welt.bekannt("plan/_runtime") is False
    assert welt.bekannt("plan/_runtime/a.pyc") is False
    assert welt.bekannt("plan/runtime_alt/a.pyc") is True
    assert welt.bekannt("planX/_runtime/a.pyc") is True


def test_node_modules_nur_am_opencode_praefix_bekannt(welt):
    """Einwand 2 (Runde 5): nur das gemessene, vom Werkzeug erzeugte `.opencode/node_modules` ist
    bekannt (Messung 2026-11-24: 3668 Dateien je Ordner, von OpenCode beim Start installiert);
    eigene Arbeit in einem beliebigen anderen node_modules bleibt unbekannt und wuerde bei
    Tafel `abschluss=aus` ohne Einzelwort nicht geloescht."""
    assert welt.bekannt(".opencode/node_modules/x") is True
    assert welt.bekannt("x/.opencode/node_modules/y") is True
    assert welt.bekannt("node_modules/x") is False
    assert welt.bekannt("web/node_modules/x") is False


@pytest.mark.parametrize("sammel", [False, True])
def test_b16_nur_bekannte_aus_darf_loeschen(welt, monkeypatch, sammel):
    welt.st = "aus"
    if sammel:
        welt.state = "CLOSED"
    welt.ignored = ["Auftrag.md"]
    (welt.target / "Auftrag.md").write_bytes(b"x")
    monkeypatch.setattr(Path, "rmdir", lambda self: None)
    isdir = ot.os.path.isdir
    monkeypatch.setattr(ot.os.path, "isdir", lambda p: False if Path(p) == welt.target else isdir(p))
    if sammel:
        assert ot.main(["ende", "--alle-pruefen", "--sammel-wort", "Liste freigegeben",
                        "--tickets", "2118"], naht=welt) == 0
    else:
        assert run(welt) == 0
    assert any(c[0] == "orca" for c in welt.effects)


def test_orca_ausfall_vor_schliessen_laesst_alles(welt, capsys):
    welt.orca_fehler = True
    assert run(welt, "--hans-wort", "ja") == 1
    assert "Orca nicht erreichbar" in capsys.readouterr().err
    assert welt.effects == []


def test_ende_an_repo_wurzel_bricht_ohne_wirkung_ab(welt, capsys):
    """Befund Chef #867: `ende --ticket` an einem Ordner, der in Orca als Repo-Wurzel angemeldet
    ist, bricht vor jeder Aenderung ab - kein Schliessen, kein Raeumen."""
    welt.repos = [{"id": "wurzel-1", "path": str(welt.target), "kind": "git"}]
    assert run(welt, "--hans-wort", "ja") == 1
    err = capsys.readouterr().err
    assert "Repo-Wurzel angemeldet (wurzel-1)" in err
    assert "erst in Orca die Repo-Anmeldung umstellen" in err
    assert welt.effects == [] and welt.target.is_dir() and welt.state == "OPEN"
    assert not any(c[0] == "stellung" for c in welt.calls)


def test_ende_fremde_repo_wurzel_blockiert_nicht(welt, capsys):
    welt.repos = [{"id": "wurzel-1", "path": "X:/ganz-anderer-ort", "kind": "git"}]
    assert run(welt, "--hans-wort", "schliessen") == 0
    assert welt.state == "CLOSED" and not welt.target.is_dir()


def test_alle_pruefen_zeigt_orca_repo_wurzel_und_sammelt_nicht(welt, capsys):
    welt.repos = [{"id": "wurzel-1", "path": str(welt.target), "kind": "git"}]
    welt.state = "CLOSED"
    assert ot.main(["ende", "--alle-pruefen"], naht=welt) == 0
    out = capsys.readouterr().out
    assert "orca-repo-wurzel" in out
    assert "Keine Tickets zur Raeumung; keine --tickets-Zeile" in out
    assert welt.effects == [] and welt.target.is_dir()


def test_sammellauf_repo_wurzel_laut_uebersprungen_andere_geraeumt(welt, capsys):
    wurzel = welt.caller.parent / "repo-wurzel"
    wurzel.mkdir()
    welt.repos = [{"id": "wurzel-1", "path": str(wurzel), "kind": "git"}]
    welt.ziele.insert(0, (wurzel, "ticket/2119-wurzel"))
    welt.state = "CLOSED"
    assert ot.main(["ende", "--alle-pruefen", "--sammel-wort", "Liste freigegeben",
                    "--tickets", "2119,2118"], naht=welt) == 0
    out = capsys.readouterr().out
    assert "#2119: übersprungen: Ordner ist in Orca als Repo-Wurzel angemeldet (wurzel-1)" in out
    assert "Handgriff: erst in Orca die Repo-Anmeldung umstellen" in out
    assert wurzel.is_dir() and not welt.target.exists()
    assert not any(c[:3] == ("gh", "issue", "close") for c in welt.effects)
    rm = [c for c in welt.effects if c[:3] == ("orca", "worktree", "rm")]
    assert len(rm) == 1 and rm[0][4] == "id:repo-id::" + str(welt.target)
    assert not any("2119" in c for c in welt.calls)
    assert "#2118: Ticket zu · Ordner weg · Zweig weg" in out


@pytest.mark.parametrize("daten", [
    {}, {"repos": None}, {"repos": {}}, {"repos": "ungueltig"}, None,
    {"repos": [None]}, {"repos": [{"id": "r-1", "kind": "git"}]},
    {"repos": [{"id": "r-1", "path": None}]},
    {"repos": [{"id": "r-1", "path": ""}]},
    {"repos": [{"id": "r-1", "path": 42}]},
    {"repos": [{"path": "irgendein-ort"}]},
])
@pytest.mark.parametrize("modus", ["repo_id", "ende", "sammel"])
def test_unlesbare_repo_liste_bricht_ohne_wirkung_ab(welt, monkeypatch, capsys, daten, modus):
    """Absichtlich fehlerhafte Orca-Antworten; kein stilles Freigeben durch leere Listen."""
    orca = welt.orca
    monkeypatch.setattr(welt, "orca", lambda *a: daten if a == ("repo", "list") else orca(*a))
    if modus == "repo_id":
        haupt = welt.caller
        welt.legacy = SimpleNamespace(wurzeln=SimpleNamespace(DEFAULT_MAIN_ROOT=str(haupt)))
        git = welt.git
        monkeypatch.setattr(welt, "git", lambda *a, **k:
                            SimpleNamespace(stdout=str(haupt / ".git")) if a[0] == "rev-parse"
                            else git(*a, **k))
        with pytest.raises(ot.Abbruch, match="Orca-Repo-Liste unlesbar"):
            ot.Naht.repo_id(welt)
    else:
        args = (["--alle-pruefen", "--sammel-wort", "ja", "--tickets", "2118"]
                if modus == "sammel" else ["--ticket", "2118", "--hans-wort", "ja"])
        assert ot.main(["ende", *args], naht=welt) == 1
        assert "Orca-Repo-Liste unlesbar" in capsys.readouterr().err
    assert welt.effects == [] and welt.target.is_dir() and welt.state == "OPEN"
    assert not any(c[0] == "stellung" for c in welt.calls)


@pytest.mark.parametrize("huelle", [True, False])
def test_gueltige_leere_repo_liste_bleibt_erlaubt(welt, monkeypatch, huelle):
    monkeypatch.setattr(welt, "orca", lambda *a: {"repos": []} if huelle else [])
    assert ot.orca_repo_wurzeln(welt) == {}


def test_rm_fehler_zwischenstand_und_wiederholbar(welt, capsys):
    welt.rm_fehler = True
    assert run(welt, "--hans-wort", "ja") == 1
    assert "Ticket zu · Ordner unklar (Loeschung angefordert)" in capsys.readouterr().err
    welt.rm_fehler = False
    assert run(welt, "--hans-wort", "ja") == 0
    assert len([c for c in welt.effects if c[:3] == ("gh", "issue", "close")]) == 1


def test_zweig_rest_wird_nach_sicherung_1_entfernt(welt, capsys):
    welt.branch_bleibt = True
    assert run(welt, "--hans-wort", "ja") == 0
    assert ("git", "branch", "-D", welt.zweig) in welt.effects
    assert not welt.branch
    assert "Ordner weg · Zweig weg" in capsys.readouterr().out
    loeschindex = welt.calls.index(("git", "branch", "-D", welt.zweig))
    assert welt.calls[loeschindex - 1] == ("git", "merge-base", "--is-ancestor", welt.zweig, "origin/main")
    assert welt.calls[loeschindex + 1] == ("git", "branch", "--list", welt.zweig)


@pytest.mark.parametrize("lesend", [False, True])
def test_wiederholung_mit_zweig_rest(welt, capsys, lesend):
    welt.ziele = []
    welt.state, welt.entry = "CLOSED", False
    assert run(welt, *(["--pruefen"] if lesend else ["--hans-wort", "ja"])) == 0
    output = capsys.readouterr()
    if lesend:
        assert welt.branch and welt.effects == []
        assert ("fetch",) not in welt.calls
        assert "Zweig noch da" in output.out
    else:
        assert not welt.branch
        assert ("git", "branch", "-D", welt.zweig) in welt.effects
        assert "Zweig weg" in output.out
        assert welt.calls.index(("fetch",)) < welt.calls.index(("git", "branch", "-D", welt.zweig))


def test_zweig_rest_ohne_main_beleg_bleibt_mit_handgriff(welt, capsys):
    welt.ziele = []
    welt.state, welt.entry, welt.ancestor = "CLOSED", False, 1
    assert run(welt, "--hans-wort", "ja") == 1
    assert welt.branch and welt.effects == []
    err = capsys.readouterr().err
    assert "kein Beleg 'in origin/main'" in err
    assert f"git merge-base --is-ancestor {welt.zweig} origin/main" in err
    assert f"nur nach Exit 0: git branch -D {welt.zweig}" in err


def test_zweig_rest_nach_loeschung_ohne_erneuten_beleg_bleibt(welt, monkeypatch, capsys):
    welt.branch_bleibt = True
    orca = welt.orca

    def nach_rm_kein_beleg(*args):
        result = orca(*args)
        if args[:2] == ("worktree", "rm"):
            welt.ancestor = 1
        return result

    monkeypatch.setattr(welt, "orca", nach_rm_kein_beleg)
    assert run(welt, "--hans-wort", "ja") == 1
    assert welt.branch and not welt.target.exists()
    assert ("git", "branch", "-D", welt.zweig) not in welt.calls
    assert "kein Beleg 'in origin/main'" in capsys.readouterr().err


def test_zweig_rest_nach_branch_d_muss_wirklich_weg_sein(welt, monkeypatch, capsys):
    welt.branch_bleibt = True
    git = welt.git

    def bleibt(*args, **kwargs):
        result = git(*args, **kwargs)
        if args[:2] == ("branch", "-D"):
            welt.branch = True
        return result

    monkeypatch.setattr(welt, "git", bleibt)
    assert run(welt, "--hans-wort", "ja") == 1
    assert "nach git branch -D noch da" in capsys.readouterr().err


def test_git_fehler_nicht_ungelandet_oder_erfolg(welt, capsys):
    welt.ancestor = 128
    assert run(welt, "--hans-wort", "ja") == 1
    assert "Exit 128" in capsys.readouterr().err
    assert welt.effects == []


def test_gh_repo_bindung_ueber_legacy_naht(monkeypatch):
    n = ot.Naht()
    calls = []

    def gh(*args):
        calls.append(args)
        return ""

    monkeypatch.setattr(n, "_gh_original", gh)
    n.gh("issue", "close", "2118", "--comment", "ja")
    n.gh("issue", "comment", "2118", "--body", "Liste")
    # B'3 E15: kein repo view mehr; beide Ticket-Aufrufe tragen das feste Repo.
    import welle_merge as wm
    assert len(calls) == 2
    assert calls[0][-2:] == ("--repo", wm.TICKET_REPO)
    assert calls[1][-2:] == ("--repo", wm.TICKET_REPO)


def test_importierte_marke_laueft_durch_naht(monkeypatch):
    n = ot.Naht()
    calls = []
    monkeypatch.setattr(n, "gh", lambda *a: calls.append(a) or "")
    n.marke("2118")
    assert calls == [("issue", "edit", "2118", "--remove-label", "laeuft")]


@pytest.mark.parametrize("nachzug", [False, True])
def test_board_echter_aufrufpfad_ohne_repo_flag(welt, monkeypatch, capsys, nachzug):
    """Project-Lesung und Mutation echt fahren, gh und andere Abgleiche ersetzen.

    Marken-/Wartet-/Zu-Hans-Abgleiche sind getrennte Workflows, nicht dieser Regressionstest.
    Beide Ende-Pfade muessen nach dem Board-Nachzug genau eine Ergebniszeile liefern.
    """
    n = ot.Naht()
    board = n.legacy.board_abgleich
    monkeypatch.delenv(board.SPERR_VARIABLE, raising=False)
    monkeypatch.setattr(n.legacy, "_wartet_abgleich", lambda: None)
    monkeypatch.setattr(n.legacy, "_zu_hans_abgleich", lambda: None)
    calls = []
    reihenfolge = []

    # W-FD-4: Marken-Nachzug hat eigene CLI-Tests; hier isolieren und vor GraphQL belegen.
    def marken(naht, wirken, *, kurz):
        assert naht is n and wirken is True and kurz is True
        reihenfolge.append("marken")
        return [], []

    monkeypatch.setattr(ot, "marken_abgleich", marken)

    def gh(*args):
        reihenfolge.append("board")
        calls.append(args)
        assert args[:2] == ("api", "graphql")
        assert "--repo" not in args
        if "query=" + board.QUERY_FELD in args:
            assert "org=" + board.ORGANISATION in args
            assert "nr=" + str(board.PROJEKT_NR) in args
            project = {"id": "project", "field": {"id": "status", "options": [
                {"name": board.FERTIG, "id": "done"}]}}
        elif "query=" + board.QUERY_ITEMS in args:
            project = {"items": {"pageInfo": {"hasNextPage": False}, "nodes": [{
                "id": "item", "isArchived": False, "fieldValueByName": None,
                "content": {"__typename": "Issue", "number": 2118, "state": "CLOSED",
                            "labels": {"nodes": []}, "blockedBy": {"nodes": []}},
            }]}}
        else:
            assert "query=" + board.MUTATION in args
            assert "p=project" in args and "i=item" in args
            assert "f=status" in args and "o=done" in args
            return json.dumps({"data": {"updateProjectV2ItemFieldValue": {
                "projectV2Item": {"id": "item"}}}})
        return json.dumps({"data": {"organization": {"projectV2": project}}})

    monkeypatch.setattr(n, "_gh_original", gh)
    monkeypatch.setattr(welt, "board", n.board)
    if nachzug:
        welt.ziele = []
        welt.state, welt.branch, welt.entry = "CLOSED", False, False
    assert run(welt, "--hans-wort", "schliessen") == 0
    output = capsys.readouterr()
    assert len(output.out.splitlines()) == 1
    assert "Ticket zu" in output.out
    assert not output.err
    assert len(calls) == 3
    assert reihenfolge == ["marken", "board", "board", "board"]
    assert "query=" + board.MUTATION in calls[-1]


def test_importierter_nachzug_fehler_wird_warnung(monkeypatch):
    n = ot.Naht()

    def fehler(*a):
        raise ot.Abbruch("gh Fehler")

    monkeypatch.setattr(n, "gh", fehler)
    meldung = n.marke("2118")
    assert "WARNUNG: Marke" in meldung and "gh Fehler" in meldung


def test_orca_json_error_auch_bei_exit_null(monkeypatch):
    n = ot.Naht()
    monkeypatch.setattr(n, "prozess", lambda *a: SimpleNamespace(stdout='{"ok":false,"error":"kaputt"}'))
    with pytest.raises(ot.Abbruch, match="kaputt"):
        n.orca("worktree", "list")


def test_truncated_ist_blocker(welt, monkeypatch):
    monkeypatch.setattr(welt, "orca", lambda *a: {"truncated": True})
    assert run(welt, "--hans-wort", "ja") == 1
    assert welt.effects == []


# Nachzug E7.11h (2026-11-29): `ende` brach ab, solange ein zweiter Orca-Rechner gekoppelt ist
# (`hostScope.omittedHostIds` ist laut `orca agent list --help` der Normalfall). Das Raeumen
# uebergeht den ausgelassenen Fremdhost nur je zu raeumendem Ordner: der Ordner ist lokal
# (`hostId: local`, Beleg `orca worktree list --environment razer --json` 2026-11-29: dort
# genau 1 Worktree unter C:\Users\<Name> - Fremdhosts arbeiten nicht in lokalen G:-Ordnern),  # benutzerpfad-ok: Beleg-Kommentar, reiner Text
# gekuerzte Listen und fehlender Beleg brechen vor jeder Wirkung ab.

def orca_mit_fremdhost(welt, host_id, *, doppelt=False, truncated=False):
    """Gekoppelter Fremdhost in der Worktree-Liste; die Eintraege tragen die gegebene hostId.
    `doppelt` listet den Steuer-Ordner zweimal, `truncated` kuerzt die Liste."""
    orca = welt.orca

    def mit_host(*args):
        daten = orca(*args)
        if args[:2] == ("worktree", "list"):
            daten["hostScope"]["omittedHostIds"] = ["fremder-host"]
            if truncated:
                daten["truncated"] = True
            if doppelt and daten["worktrees"]:
                daten["worktrees"].append(dict(daten["worktrees"][0]))
            for e in daten["worktrees"]:
                e["hostId"] = host_id
        return daten

    return mit_host


def test_ende_ausgelassener_host_raeumt_lokal_belegten_ordner(welt, monkeypatch, capsys):
    monkeypatch.setattr(welt, "orca", orca_mit_fremdhost(welt, "local"))
    assert run(welt, "--hans-wort", "schliessen") == 0
    assert not welt.target.is_dir() and not welt.branch and not welt.entry
    assert welt.effects[-2:] == [("marke", "2118"), ("board",)]
    assert "Ticket zu · Ordner weg · Zweig weg · Orca-Eintrag weg" in capsys.readouterr().out


@pytest.mark.parametrize("fall", ["ordner-fehlt", "hostId-fremd", "doppelt", "truncated"])
def test_ende_ausgelassener_host_ohne_beleg_bricht_vor_wirkung_ab(welt, monkeypatch, capsys, fall):
    if fall == "ordner-fehlt":
        welt.target.rmdir()
        monkeypatch.setattr(welt, "orca", orca_mit_fremdhost(welt, "local"))
    elif fall == "hostId-fremd":
        monkeypatch.setattr(welt, "orca", orca_mit_fremdhost(welt, "fremder-host"))
    elif fall == "doppelt":
        monkeypatch.setattr(welt, "orca", orca_mit_fremdhost(welt, "local", doppelt=True))
    else:
        monkeypatch.setattr(welt, "orca", orca_mit_fremdhost(welt, "local", truncated=True))
    assert run(welt, "--hans-wort", "schliessen") == 1
    err = capsys.readouterr().err
    assert "unvollstaendig" in err
    # RV-3: ohne Selektor kein geratener Rechnername mehr (frueher fester Razer-Satz).
    assert "Rechner nicht bestimmbar" in err and "orca host list" in err and "razer" not in err.lower()
    # Abbruch ohne Loeschung und ohne Schliessen.
    assert welt.effects == [] and welt.state == "OPEN" and welt.branch


def test_ende_sammel_beleg_je_ordner_nicht_einmal_fuer_alle(welt, monkeypatch, capsys):
    """Sammel-Lauf: jeder zu raeumende Ordner belegt sich selbst lokal; nur ein Beleg fuer
    alle Ordner gaebe es nicht (Nachzug 2026-11-29)."""
    zweiter_ort = welt.caller.parent / "zweites"
    zweiter_ort.mkdir()
    zweites = Fake(zweiter_ort, monkeypatch)
    welt.state = zweites.state = "CLOSED"
    zweites.zweig = "ticket/2119-test"
    welt.ziele.append((zweites.target, zweites.zweig))
    orca, git, gh = welt.orca, welt.git, welt.gh

    def beide_git(*args, **kwargs):
        if kwargs.get("cwd") == zweites.target or zweites.zweig in args:
            return zweites.git(*args, **kwargs)
        return git(*args, **kwargs)

    def beide_orca(*args):
        if args[:2] == ("worktree", "list"):
            daten = orca(*args)
            daten["worktrees"] += zweites.orca(*args)["worktrees"]
            daten["hostScope"]["omittedHostIds"] = ["fremder-host"]
            for e in daten["worktrees"]:
                e["hostId"] = "local"
            return daten
        if args[:2] == ("repo", "list"):
            return orca(*args)
        return zweites.orca(*args) if args[3].endswith(str(zweites.target)) else orca(*args)

    monkeypatch.setattr(welt, "git", beide_git)
    monkeypatch.setattr(welt, "gh", lambda *a: zweites.gh(*a) if "2119" in a else gh(*a))
    monkeypatch.setattr(welt, "orca", beide_orca)
    assert ot.main(["ende", "--alle-pruefen", "--sammel-wort", "ja",
                    "--tickets", "2118,2119"], naht=welt) == 0
    out = capsys.readouterr().out
    assert len(out.splitlines()) == 2
    for nr in ("2118", "2119"):
        zeile = next(z for z in out.splitlines() if z.startswith(f"#{nr}:"))
        assert "Ticket zu · Ordner weg · Zweig weg · Orca-Eintrag weg" in zeile
    assert not welt.target.exists() and not zweites.target.exists()


# Rückverfolgung: test_schon_zu_braucht_bei_an_kein_wort_raeumt_erst_nach_kern | Hauptplan §4 Tabelle | „ist das Ticket `CLOSED`, entfällt die Wort-Pflicht“
def test_schon_zu_braucht_bei_an_kein_wort_raeumt_erst_nach_kern(welt, monkeypatch):
    # B2 (#4340): ein schon geschlossenes Ticket braucht kein Wort mehr (Halt 8 gilt nur fuers
    # Schliessen); bis zum Kern-Einbau B1 wird aber nichts geloescht oder geschlossen.
    monkeypatch.setattr(ot, "kern_raeum_orte_eingebaut", lambda *a, **k: False)
    welt.state = "CLOSED"
    assert run(welt) == 0
    assert welt.state == "CLOSED" and welt.target.is_dir()
    assert not any(e[:3] in (("orca", "worktree", "rm"), ("gh", "issue", "close")) for e in welt.effects)


def test_fehler_nach_rm_kann_marken_nachziehen(welt, monkeypatch, capsys):
    def fehler(nr):
        raise ot.Abbruch("Marke nicht entfernt")

    monkeypatch.setattr(welt, "marke", fehler)
    assert run(welt, "--hans-wort", "ja") == 0
    output = capsys.readouterr()
    assert "Ticket zu · Ordner weg" in output.out
    assert "WARNUNG" in output.out and "Marke nicht entfernt" in output.out
    assert ("board",) in welt.effects
    welt.ziele = []
    monkeypatch.setattr(welt, "marke", lambda nr: welt.effects.append(("marke", nr)))
    assert run(welt, "--hans-wort", "ja") == 0
    assert welt.effects[-2:] == [("marke", "2118"), ("board",)]
    assert "Ordner nicht registriert" in capsys.readouterr().out


@pytest.mark.parametrize("fehlerart", ["stderr", "systemexit", "abbruch"])
def test_board_warnung_nach_loeschung_sammellauf_geht_weiter(welt, monkeypatch, capsys, fehlerart):
    """Echter Sammel-Ablauf; nur GitHub/Orca/Git-Effekte sind ersetzt."""
    zweiter_ort = welt.caller.parent / "zweites"
    zweiter_ort.mkdir()
    zweites = Fake(zweiter_ort, monkeypatch)
    welt.state = zweites.state = "CLOSED"
    zweites.zweig = "ticket/2119-test"
    welt.ziele.append((zweites.target, zweites.zweig))
    n = ot.Naht()
    board = n.legacy.board_abgleich
    monkeypatch.delenv(board.SPERR_VARIABLE, raising=False)
    monkeypatch.setattr(n.legacy, "_wartet_abgleich", lambda: None)
    monkeypatch.setattr(n.legacy, "_zu_hans_abgleich", lambda: None)

    # W-FD-4: Dieser Test prueft Board-Ausfaelle, nicht den getrennt getesteten Marken-Nachzug.
    def marken(naht, wirken, *, kurz):
        assert naht is n and wirken is True and kurz is True
        return [], []

    monkeypatch.setattr(ot, "marken_abgleich", marken)

    def gh_fehler(*args):
        raise SystemExit("Board offline")

    monkeypatch.setattr(n, "_gh_original", gh_fehler)

    def board_fehler():
        if fehlerart == "stderr":
            return n.board()  # Echte Legacy-Warnung bei gh-SystemExit.
        if fehlerart == "systemexit":
            raise SystemExit("Board offline")
        raise ot.Abbruch("Board offline")

    monkeypatch.setattr(welt, "board", board_fehler)
    git, gh, orca = welt.git, welt.gh, welt.orca
    def beide_git(*args, **kwargs):
        if kwargs.get("cwd") == zweites.target or zweites.zweig in args:
            return zweites.git(*args, **kwargs)
        return git(*args, **kwargs)

    monkeypatch.setattr(welt, "git", beide_git)
    monkeypatch.setattr(welt, "gh", lambda *a: zweites.gh(*a) if "2119" in a else gh(*a))

    def beide_orca(*args):
        if args[:2] == ("worktree", "list"):
            result = orca(*args)
            result["worktrees"] += zweites.orca(*args)["worktrees"]
            return result
        if args[:2] == ("repo", "list"):
            return orca(*args)
        return zweites.orca(*args) if args[3].endswith(str(zweites.target)) else orca(*args)

    monkeypatch.setattr(welt, "orca", beide_orca)
    assert ot.main(["ende", "--alle-pruefen", "--sammel-wort", "ja",
                    "--tickets", "2118,2119"], naht=welt) == 0
    output = capsys.readouterr()
    assert len(output.out.splitlines()) == 2
    for nr in ("2118", "2119"):
        zeile = next(z for z in output.out.splitlines() if z.startswith(f"#{nr}:"))
        assert "Ticket zu · Ordner weg · Zweig weg" in zeile
        assert "WARNUNG" in zeile and "Board offline" in zeile
        assert "Wert: Exit 0; Quelle: Legacy-Abschluss-Nachzug" in zeile
        assert "Konsequenz:" in zeile and "Sammel-Lauf geht weiter" in zeile
    assert not welt.target.exists() and not zweites.target.exists()
    # Einwand 5: der wirkende Sammel-Lauf meldet je Ordner Fortschritt und Urteil auf stderr.
    err_zeilen = output.err.splitlines()
    assert len(err_zeilen) == 4
    assert "[1/2] pruefe" in err_zeilen[0] and "[2/2] pruefe" in err_zeilen[2]
    assert err_zeilen[1].endswith(" s)") and err_zeilen[3].endswith(" s)")


def test_fehlender_worktree_ist_keine_freigabe_fuer_offenes_ticket(welt):
    welt.ziele = []
    assert run(welt, "--hans-wort", "ja") == 1
    assert welt.effects == []


def test_chef_ist_erlaubter_delegator(welt):
    (welt.caller / "Auftrag.md").write_text("## Rolle\nManager: Test\n", encoding="utf-8")
    assert run(welt, "--hans-wort", "ja") == 0


@pytest.mark.parametrize("state", ["OPEN", "CLOSED"])
def test_fremdwerkstueck_wird_nicht_per_sammelwort_geraeumt(welt, capsys, state):
    welt.state = state
    welt.ziele = [(welt.target, "ticket/1831-fremd")]
    assert ot.main(["ende", "--alle-pruefen", "--sammel-wort", "Liste freigegeben",
                    "--tickets", "1831"], naht=welt) == 0
    output = capsys.readouterr()
    assert "Fremd-Werkstueck" in output.out + output.err
    if state == "OPEN":
        assert "übersprungen: Ticket offen" in output.out
    assert welt.effects == []


def test_echte_tafel_lesung_und_protokoll_repo_gebunden(monkeypatch):
    n = ot.Naht()
    calls = []

    def gh(*args, zeit=None):
        calls.append((args, zeit))
        # #5423: dieselben leeren Ticket-Daten jetzt als REST-Kopf/Seite liefern.
        if args[0] == "api":
            from _gh_kommentar_seiten import rest_antwort
            return json.dumps(rest_antwort(args, {"body": "", "comments": []}))
        if args[:2] == ("issue", "view"):
            return '{"body":"","comments":[]}'
        return "https://github.com/Hans-Henschel/kalter-stern/issues/2118#issuecomment-1"

    monkeypatch.setattr(n, "_gh_original", gh)
    assert n.stellung("2118")[0] == "an"
    n.protokoll("2118", "semi", "Test")
    assert any(a[:2] == ("issue", "comment") for a, _ in calls)
    # B'3 E15: dieselbe Repo-Bindung, jetzt an den Festwert statt repo view.
    import welle_merge as wm
    assert all(a[:2] != ("repo", "view") for a, _ in calls)
    assert all(a[-2:] == ("--repo", wm.TICKET_REPO) for a, _ in calls if a[0] == "issue")
    # #5423: URL statt GH_REPO bindet REST; Frist ist nun die Restzeit, nie groesser als 8 s.
    lesungen = [(a, t) for a, t in calls if a[0] == "api"]
    assert len(lesungen) == 4 and all(0 < t <= n.tafel.LESE_ZEIT for a, t in lesungen)
    assert all(a[1].startswith("repos/" + wm.TICKET_REPO + "/issues/") for a, _ in lesungen)


@pytest.mark.parametrize("st", ["an", "semi", "aus"])
def test_sammellauf_offenes_ticket_nie_schliessen_oder_loeschen(welt, capsys, st):
    welt.st = st
    assert ot.main(["ende", "--alle-pruefen", "--sammel-wort", "ja",
                    "--tickets", "2118"], naht=welt) == 0
    out = capsys.readouterr().out
    assert 'übersprungen: Ticket offen — Einzel-Wort nötig: ' in out
    assert 'python scripts/orca_ticket.py ende --ticket 2118 --hans-wort "…"' in out
    assert welt.effects == [] and welt.state == "OPEN"
    assert welt.target.is_dir() and welt.branch and welt.entry
    assert ("fetch",) not in welt.calls


def test_sammel_vorschau_raeumbar_offen_getrennt(welt, capsys):
    assert ot.main(["ende", "--alle-pruefen"], naht=welt) == 0
    out = capsys.readouterr().out
    assert "raeumbar-offen · Ticket OPEN" in out
    assert "Arbeit in main, Ticket offen" in out
    assert "Zusammenfassung: raeumbar 0 · raeumbar-offen 1" in out
    assert "--tickets 2118" not in out
    assert welt.effects == [] and ("fetch",) not in welt.calls


def test_sammel_frisch_wieder_offen_bleibt_stehen(welt, monkeypatch, capsys):
    welt.state = "CLOSED"
    gh = welt.gh
    lesungen = 0

    def wieder_offen(*args):
        nonlocal lesungen
        if args[:2] == ("issue", "view"):
            lesungen += 1
            if lesungen == 2:
                welt.state = "OPEN"
        return gh(*args)

    monkeypatch.setattr(welt, "gh", wieder_offen)
    assert ot.main(["ende", "--alle-pruefen", "--sammel-wort", "ja",
                    "--tickets", "2118"], naht=welt) == 0
    assert "übersprungen: Ticket offen" in capsys.readouterr().out
    assert welt.effects == [] and welt.target.is_dir() and welt.state == "OPEN"


def test_beenden_sammel_offen_auch_bei_altem_raeumbar_befund(welt):
    b = ot.Befund(ot.Ziel(welt.target, welt.zweig), "raeumbar", "OPEN", "an", "Test")
    assert "übersprungen: Ticket offen" in ot.beenden(welt, b, "ja", sammel=True)
    assert welt.calls == [] and welt.effects == [] and welt.target.is_dir()


@pytest.mark.parametrize("modus", ["vorschau", "stehenlassen", "loeschen"])
def test_unbekannte_gruppierung_im_echten_ablauf(welt, monkeypatch, capsys, modus):
    """Gruppierung erreicht Vorschau, stderr vor Loeschen und Ticket-Kommentar;
    vollstaendige Dateiliste bleibt erhalten. Nur externe Loescheffekte ersetzt.
    """
    welt.st = "aus"
    welt.ignored = [f"g{i}/unter/tief/x.bin" for i in range(10)]
    welt.ignored += ["g9/unter/zweite.bin", "wurzel.bin", ".opencode/node_modules/p/x.js"]
    for i, pfad in enumerate(welt.ignored):
        p = welt.target / pfad
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("wb") as f:
            f.truncate((i + 1) * 1_000_000)
    if modus == "vorschau":
        assert ot.main(["ende", "--alle-pruefen"], naht=welt) == 0
    elif modus == "stehenlassen":
        assert run(welt) == 0
    else:
        monkeypatch.setattr(Path, "rmdir", lambda self: None)
        isdir = ot.os.path.isdir
        monkeypatch.setattr(ot.os.path, "isdir", lambda p: False if Path(p) == welt.target else isdir(p))
        assert run(welt, "--hans-wort", "ja") == 0
    output = capsys.readouterr()
    text = output.out if modus == "vorschau" else output.err
    gruppen = text.split("MB = 1 000 000 Bytes):\n", 1)[1].splitlines()[:9]
    assert gruppen == ["g9/unter: 2 Dateien, 21.000 MB", ".: 1 Dateien, 12.000 MB",
                       "g8/unter: 1 Dateien, 9.000 MB", "g7/unter: 1 Dateien, 8.000 MB",
                       "g6/unter: 1 Dateien, 7.000 MB", "g5/unter: 1 Dateien, 6.000 MB",
                       "g4/unter: 1 Dateien, 5.000 MB", "g3/unter: 1 Dateien, 4.000 MB",
                       "übrige: 3 Dateien, 6.000 MB"]
    for pfad in welt.ignored:
        assert pfad + " (" in text
    if modus == "stehenlassen":
        kommentar = next(c[-1] for c in welt.effects if c[:3] == ("gh", "issue", "comment"))
        assert "\n".join(gruppen) in kommentar
        assert all(p + " (" in kommentar for p in welt.ignored)
    elif modus == "vorschau":
        assert welt.effects == []
    else:
        assert any(c[:3] == ("orca", "worktree", "rm") for c in welt.effects)


# --- E7.10d: `auf` (Ticket-Start nur ueber Orca), ausschliesslich ersetzte Naht ---------------------------------

class FakeAuf(Fake):
    """Fake-Naht fuer `auf`; `log` haelt die Reihenfolge aller Wirkungen."""

    def __init__(self, tmp_path, monkeypatch):
        super().__init__(tmp_path, monkeypatch)
        monkeypatch.setenv("ORCA_AGENT_SESSION_ID", "sess-mini-1")
        self.basis_dir = tmp_path / "worktrees"
        self.ziele = []
        self.log = []
        self.projekt_name = None
        self.create_ort = None
        self.create_fehler = self.launch_fehler = False
        self.repo_fehler = False
        self.marke_fehler = self.board_fehler = self.list_fehler = False
        self.laufende = []
        self.offen = {}
        # SYS-TICKET-DOPPEL-01: offene Tickets fuer die Treffersuche (`gh issue list`); Vorgabe leer =
        # kein Treffer. Die Suche liest nur und schreibt nichts ins `log` (nur wie bisher in `calls`).
        self.offene_liste = []
        self.github_parent = None
        # #6593: Vorfahren-Lesung je Nummer; {"parent": Nummer|None, "labels": [...]} oder Fehler.
        self.tickets = {}
        self.sub_issues = {"nodes": [], "totalCount": 0}
        self.sub_fehler = None
        self.parent_fehler = None
        self.orca_liste_leer = False
        self.orca_liste_gekuerzt = False
        # E7.11a: die startende Sitzung und ihr Worktree, Feldform aus e7_10_f9_pull_probe.json.
        from scripts import set_schalter
        self.starter_wt = "repo-uuid::" + set_schalter.TICKET_DACH + "872"
        self.starter_agenten = [{"orcaSessionId": "fremd", "worktreeId": "repo-uuid::X:/anderswo"},
                                {"orcaSessionId": "sess-mini-1", "worktreeId": self.starter_wt}]
        self.starter_eintraege = [{"id": self.starter_wt, "path": str(self.caller),
                                   "repoId": "repo-1",
                                   "branch": "refs/heads/ticket/872-mini"}]
        self.agenten_gekuerzt = False
        self.index_datei = tmp_path / "index"
        self.index_datei.touch()
        self.kind_eltern = self.starter_wt
        self.kind_lineage = None
        self.kind_sperre = None
        self.kind_set_fehler = False
        # #4649 E4: Antworten auf die neuen `git`-Aufrufe in `auf` (Erweiterung des Fakes, keine
        # Abschwaechung): lokale `ticket/<nr>-*` ohne Ordner, origin-Zweige Name -> SHA, Kopf und Zweig
        # des neu angelegten Ordners (None = wie von `create` verlangt) und der Kopf eines vorhandenen Ordners.
        self.lokale_ticket_zweige = []
        self.remote_zweige = {}
        self.ist_zweig = None
        self.ist_kopf = None
        self.angelegt = None
        self.ordner_kopf = "c" * 40
        self.ordner_enthaelt_remote = 0
        self.ruhe_vermerk = False
        self.fetch_kopf = None
        # E7.12-0: die acht IDs aus M25 (`orca agent installed --json`, 2026-11-28).
        self.installierte = [{"id": i, "name": i.title(), "default": i == "claude"} for i in (
            "claude", "codex", "opencode", "pi", "antigravity", "kimi", "hermes", "copilot")]
        self.installed_antwort = None       # None: die Liste oben; sonst die rohe Antwort
        # E7.12-0: `outcome.kind` der Launch-Antwort; `launch_ohne_outcome` laesst das Feld weg
        # (M25: "The result says which (`outcome.kind`) and why (`receipt.detail`)").
        self.launch_outcome = "chat"
        self.launch_ohne_outcome = False
        self.launch_receipt = None
        self.issue = {"number": "2700", "title": "Neuer Bau Test", "body": "Ziel X", "state": "OPEN",
                      "url": "https://github.com/o/r/issues/2700", "labels": []}
        # `_auftrag_offen` liest den `info/exclude`-Pfad ueber das Legacy-`git`; hier nur der Pfad
        # ohne echten Git-Aufruf (tmp-Ordner ist kein Repo).
        from scripts import ticket_sitzung
        self.legacy = ticket_sitzung
        monkeypatch.setattr(ticket_sitzung, "git",
                            lambda *a, cwd=None, check=True, **k:
                            SimpleNamespace(stdout=str(Path(cwd) / ".git" / "info" / "exclude"),
                                            returncode=0))

    def rolle(self, cwd):
        # Orca-Selektorpfad ist in dieser Naht ein logischer Pfad; Daten liegen unter tmp_path.
        if ot.norm(cwd) == ot.norm(self.starter_wt.partition("::")[2]):
            cwd = self.caller
        return super().rolle(cwd)

    def gh(self, *args):
        """SYS-TICKET-DOPPEL-01: `issue list` fuer die Treffersuche liefert `offene_liste` als JSON und ist
        eine reine Lesung (nur `calls`, kein `log`, kein `effects`)."""
        if args[:2] == ("repo", "view"):                      # #6506: Namensabfrage vor der PR-Suche
            return json.dumps({"nameWithOwner": args[2] if args[2] != "--json" else "Hans-Henschel/kalter-stern"})
        # V-1: auch Selbstmeldungen lesen bei fehlender lokaler Zeile das Issue nach.
        if args[:2] == ("issue", "view") and args[-1] == "body":
            self.calls.append(("gh", *args))
            return json.dumps({"body": ""})
        # V-1 ergaenzt die frische Zuständigkeitslesung. Altfaelle haben eine belegte Zuordnung;
        # neue Tests ersetzen diese gh-Grenze mit einem veraenderbaren Issue-Speicher.
        if args[:2] == ("issue", "view") and args[-1] == "body,parent,labels,state":
            self.calls.append(("gh", *args))
            delegator = nachzug._rolle(self.basis_dir / str(args[2])) in ot.ROLLEN_DELEGATOR
            return json.dumps({"body": "" if delegator else "Planer: #872", "parent": self.github_parent,
                               "labels": [], "state": "OPEN"})
        if args[:2] == ("label", "create") or (args[:2] == ("issue", "edit") and "--add-label" in args):
            self.calls.append(("gh", *args))
            return ""
        if args[:2] == ("issue", "list"):
            self.calls.append(("gh", *args))
            return json.dumps(self.offene_liste)
        if args[:2] == ("issue", "view") and "labels,comments" in args:
            # B'7.3b: `weg_von()` liest Marken und Kommentare mit EINEM Aufruf (wie `_ruhe_ticket`).
            self.calls.append(("gh", *args))
            return json.dumps({"labels": [], "comments": self.weg_kommentare(args[2])})
        if args[:2] == ("issue", "view") and args[-1] in ("subIssues", "subIssues,url"):
            self.calls.append(("gh", *args))
            if self.sub_fehler is not None:
                raise ot.Abbruch(self.sub_fehler)
            return json.dumps({"subIssues": self.sub_issues, "url": self.issue["url"]})
        if args[:2] == ("issue", "view") and args[-1] == "number,parent,labels":
            self.calls.append(("gh", *args))
            stand = self.tickets.get(int(args[2]), {"parent": None, "labels": []})
            if isinstance(stand, Exception):
                raise stand
            parent = stand["parent"]
            if parent is not None:
                parent = {"number": parent, "state": "OPEN",
                          "url": f"https://github.com/{self.bau_repo()}/issues/{parent}"}
            return json.dumps({"number": int(args[2]), "parent": parent,
                               "labels": [{"name": name} for name in stand["labels"]]})
        if args[:2] == ("issue", "view") and args[-1] == "number,parent":
            self.calls.append(("gh", *args))
            if self.parent_fehler is not None:
                raise ot.Abbruch(self.parent_fehler)
            return json.dumps({"number": int(args[2]), "parent": self.github_parent})
        if args[:2] == ("issue", "view") and args[-1] == "number,state,title,subIssuesSummary":
            self.calls.append(("gh", *args))
            return json.dumps({"number": int(args[2]), "state": "OPEN", "title": "Eltern",
                               "subIssuesSummary": {"total": 0}})
        if self.ruhe_vermerk and args[:2] == ("issue", "view") and "comments" in args:
            # #4649 E4 (d): das Ticket traegt einen Ruhe-Vermerk als erste Zeile eines Kommentars.
            self.calls.append(("gh", *args))
            nr = args[2]
            return json.dumps({"comments": [{"body": f"<!-- ks-ruht #{nr} {self.zweig}@{'b' * 40} -->\nRuhen",
                                             "createdAt": "2026-12-16T10:00:00Z"}]})
        return super().gh(*args)

    def ticket_holen(self, nr, titel, ziel, dringlichkeit, projekt, eltern=None):
        eintrag = ("ticket", nr, titel, ziel, dringlichkeit)
        if eltern is not None:
            eintrag += (("eltern", eltern),)
        self.log.append(eintrag)
        if nr:
            return dict(self.issue)
        return dict(self.issue, number="2701", title=titel, body=ziel or "")

    def projekt(self, issue):
        return self.projekt_name

    def kurzname(self, titel):
        from scripts import ticket_sitzung
        return ticket_sitzung.kurzname(titel)

    def basis(self):
        return self.basis_dir

    def repo_id(self):
        if self.repo_fehler:
            raise ot.Abbruch("Orca kennt den Hauptordner 0-mal (erwartet: 1)")
        return "repo-1"

    def auftrag_offen(self, ordner, nr):
        from scripts import ticket_sitzung
        return ticket_sitzung._auftrag_offen(Path(ordner), nr)

    def auftrag_schreiben(self, ordner, issue, rolle):
        """Einwand 5: laeuft ueber die ECHTE Naht-Huelle `Naht.auftrag_schreiben`, damit ein
        Produktionsfehler (z. B. ein Vertrauens-Aufruf) diesen Test rot macht."""
        self.log.append(("auftrag", rolle))
        ot.Naht.auftrag_schreiben(self, ordner, issue, rolle)

    def rolle_setzen(self, ordner, nr, rolle):
        from scripts import ticket_sitzung
        self.log.append(("rolle", str(nr), rolle))
        ticket_sitzung._rolle_setzen(Path(ordner), nr, rolle)

    def starter_setzen(self, datei, sitzung):
        """Einwand 1 (Runde 5): die Starter-Zeile ist eine Wirkung und steht im Reihenfolge-Log."""
        self.log.append(("starter",))
        ot.starter_setzen(datei, sitzung)

    def starter_ticket_setzen(self, datei, nummer):
        self.log.append(("starter-ticket", nummer))
        ot.starter_ticket_setzen(datei, nummer)

    def sitzungen_im(self, ordner):
        self.log.append(("sitzungen", str(ordner)))
        if self.list_fehler:
            raise ot.Abbruch("Orca-Sitzungsliste unvollstaendig; kein Launch auf ungepruefter Grundlage")
        return list(self.laufende)

    def sitzung_offen(self, sitzung):
        """Fake: `offen` sagt je Id, ob der Chat offen ist (Vorgabe offen: Messung 2026-11-24 zeigt
        fuer jede von `agent list` gefuehrte Sitzung genau einen Ort); ein Eintrag False heisst
        geschlossen und damit nicht mehr erreichbar."""
        self.log.append(("offen?", str(sitzung)))
        return self.offen.get(str(sitzung), True)

    def marke_setzen(self, nr):
        self.log.append(("marke", nr))
        return "gh kaputt" if self.marke_fehler else ""

    def board(self):
        self.log.append(("board",))
        return "Board offline" if self.board_fehler else ""

    def git(self, *args, **kwargs):
        if args == ("rev-parse", "--path-format=absolute", "--git-path", "index"):
            self.log.append(("index-pruefen", str(kwargs["cwd"])))
            return SimpleNamespace(stdout=str(self.index_datei), returncode=0)
        # #4649 E4: die neuen Lesungen der Wiederaufnahme; jede steht im Log (Reihenfolge pruefbar).
        if args[:2] == ("branch", "--list") and len(args) == 4 and args[2].endswith("-*"):
            self.calls.append(("git", *args))
            return SimpleNamespace(stdout="\n".join(self.lokale_ticket_zweige), returncode=0)
        if args[:3] == ("ls-remote", "--heads", "origin"):
            self.calls.append(("git", *args))
            return SimpleNamespace(stdout="".join(f"{sha}\trefs/heads/{n}\n"
                                                  for n, sha in self.remote_zweige.items()), returncode=0)
        if args[:2] == ("fetch", "origin") and len(args) == 3:
            self.calls.append(("git", *args))
            ref = args[2].split(":")[0].removeprefix("refs/heads/")
            self.fetch_kopf = self.remote_zweige.get(ref)
            return SimpleNamespace(stdout="", returncode=0)
        if args == ("rev-parse", "FETCH_HEAD"):
            self.calls.append(("git", *args))
            return SimpleNamespace(stdout=self.fetch_kopf or "", returncode=0)
        if args[:1] == ("rev-parse",) and len(args) == 2 and args[1].startswith("origin/"):
            self.calls.append(("git", *args))
            return SimpleNamespace(stdout=self.remote_zweige.get(args[1][7:], ""), returncode=0)
        if args == ("rev-parse", "--abbrev-ref", "HEAD"):
            self.calls.append(("git", *args, str(kwargs.get("cwd"))))
            return SimpleNamespace(stdout=self.ist_zweig or self.angelegt[0], returncode=0)
        if args == ("rev-parse", "HEAD"):
            self.calls.append(("git", *args, str(kwargs.get("cwd"))))
            if self.angelegt is not None and Path(kwargs["cwd"]) == self.angelegt[2]:
                return SimpleNamespace(stdout=self.ist_kopf or self.angelegt[1], returncode=0)
            return SimpleNamespace(stdout=self.ordner_kopf, returncode=0)
        if args[:2] == ("merge-base", "--is-ancestor") and args[3] == "HEAD":
            self.calls.append(("git", *args))
            return SimpleNamespace(stdout="", returncode=self.ordner_enthaelt_remote)
        return super().git(*args, **kwargs)

    def orca(self, *args):
        if args[:2] == ("repo", "list") and "--environment" in args:
            # #6080: neue rein lesende Code-Klon-Abfrage in den Fern-Start-Fakes.
            return {"repos": [{"id": "test-bau", "path": "D:/test/bau", "gitRemoteIdentity":
                               {"canonicalKey": ot.KS_BAU_KENNUNG}}]}
        self.log.append(("orca", *args))
        if args[:2] == ("worktree", "show"):
            selektor = args[args.index("--worktree") + 1]
            # show ist eine eigenstaendige CLI-Antwort, keine zusaetzliche list-Abfrage.
            eintraege = self.starter_eintraege + [
                {"id": "r::" + str(p), "path": str(p), "repoId": "repo-1", "hostId": "local"}
                for p, _z in self.ziele]
            treffer = [e for e in eintraege if
                       (selektor.startswith("id:") and e["id"] == selektor[3:]) or
                       (selektor.startswith("path:") and ot.norm(e["path"]) == ot.norm(selektor[5:]))]
            if len(treffer) != 1:
                raise ot.OrcaAusfall("Worktree nicht eindeutig vorhanden")
            wt = dict(treffer[0])
            ist_kind = any(ot.norm(wt["path"]) == ot.norm(p) for p, _z in self.ziele)
            wt.update(parentWorktreeId=self.kind_eltern if ist_kind else None,
                      crossStoreLineage=self.kind_lineage if ist_kind else None)
            return {"worktree": wt}
        if args[:2] == ("worktree", "set"):
            if self.kind_set_fehler:
                raise ot.OrcaAusfall("Set kaputt")
            self.kind_eltern = args[args.index("--parent-worktree") + 1][3:]
            return {}
        if args == ("agent", "installed"):
            return ({"agents": [dict(a) for a in self.installierte]}
                    if self.installed_antwort is None else self.installed_antwort)
        if args == ("agent", "list"):
            return {"agents": list(self.starter_agenten), "truncated": self.agenten_gekuerzt,
                    "hostScope": {"omittedHostIds": []}}
        if args[:2] == ("worktree", "list"):
            if self.orca_liste_gekuerzt:
                return {"worktrees": [], "truncated": True, "hostScope": {"omittedHostIds": []}}
            tickets = [] if self.orca_liste_leer else [
                {"id": "r::" + str(p), "path": str(p), "branch": "refs/heads/" + z,
                 "lockReason": self.kind_sperre, "repoId": "repo-1", "hostId": "local",
                 "parentWorktreeId": self.kind_eltern, "childWorktreeIds": []} for p, z in self.ziele]
            return {"worktrees": self.starter_eintraege + tickets, "truncated": False,
                    "hostScope": {"omittedHostIds": []}}
        if args[:2] == ("worktree", "create"):
            if self.create_fehler:
                raise ot.Abbruch("Orca kaputt")
            ordner = self.create_ort or self.basis_dir / args[args.index("--name") + 1]
            ordner.mkdir(parents=True)
            if args[args.index("--repo") + 1] == "id:repo-ks-bau":
                # B'7.3b: ein Ordner, den Orca im ks-bau-Repo anlegt, hat dessen origin (Herkunft fuer `weg_von()`).
                self.herkunft[ordner] = "https://github.com/Hans-Henschel/ks-bau.git"
            self.ziele.append((ordner, args[args.index("--branch") + 1]))
            selektor = None if "--no-parent" in args else args[args.index("--parent-worktree") + 1]
            self.kind_eltern = selektor[3:] if selektor is not None and selektor.startswith("id:") else None
            basis = args[args.index("--base-branch") + 1]
            self.angelegt = (args[args.index("--branch") + 1],
                             self.remote_zweige.get(basis[7:], "a" * 40) if basis != "origin/main" else "a" * 40,
                             ordner)
            return {"worktree": {"path": str(ordner)}}
        # E7.12l: der erfolgreiche Launch bekommt genau diesen neuen Chat-Namen.
        if args[:2] == ("chat", "rename"):
            assert args == ("chat", "rename", "--session", "neu-1", "--name",
                            self.launch_name)
            return {"ok": True}
        assert args[:2] == ("agent", "launch")
        auftrag = Path(args[args.index("--worktree") + 1][5:]) / "Auftrag.md"
        # E7.10c: Auftrag.md samt Starter-Zeile liegt vor dem Erwachen der Sitzung.
        # Abweichung (#4033, E1): bei `neustart --selbst` einer von Hand geoeffneten Sitzung gibt es
        # bewusst keine Starter-Zeile und `neustart` erfindet keine (T1.4, `ohne_starter`).
        if not getattr(self, "ohne_starter", False):
            assert "Starter: orca_session_id:" in auftrag.read_text(encoding="utf-8")
        if self.launch_fehler:
            raise ot.Abbruch("Start abgelehnt")
        self.launch_name = args[args.index("--prompt") + 1].split("\n", 1)[0]
        antwort = {"sessionId": "neu-1"}
        if not self.launch_ohne_outcome:
            antwort["outcome"] = {"kind": self.launch_outcome}
        if self.launch_receipt is not None:
            antwort["receipt"] = {"detail": self.launch_receipt}
        return antwort


class FakeB2Auf(FakeAuf):
    """B'2: nur Git/Orca/Unterlauf sind Fakes; Anlage-/Rollen-/Auftrag-Kern bleiben echt.

    Keine Aussage zum realen Orca-Anlageort (Plan Luecken 1/2).
    """
    def __init__(self, tmp_path, monkeypatch):
        super().__init__(tmp_path, monkeypatch)
        import ticket_sitzung as ts
        self.legacy = ts
        self.ablage = tmp_path / "ablage"
        self.haupt = tmp_path / "papier-haupt"
        self.klon = self.ablage / "ks-bau" / "_haupt"
        self.kinder = {}
        self.werk_fehler = False
        self.unterlaeufe = []
        self.repo_aufrufe = []
        for p in (self.haupt, self.klon, self.ablage / "hmdi" / "_haupt"):
            (p / ".git").mkdir(parents=True)
        monkeypatch.setenv("KS_FREMD_ABLAGE", str(self.ablage))
        monkeypatch.setattr(ts.wurzeln, "hauptordner_ort", lambda: str(self.haupt))
        monkeypatch.setattr(ts, "git", self.legacy_git)
        monkeypatch.setattr(ts, "_unterlauf", self.unterlauf)
        monkeypatch.setattr(ts, "_bau_repo", lambda: "Hans-Henschel/kalter-stern")
        self.zweig = "ticket/2700-neuer-bau-test"

    legacy_git = ot.Naht.legacy_git
    grundkopie_pfad = ot.Naht.grundkopie_pfad
    werkstueck_eintragen = ot.Naht.werkstueck_eintragen

    def gebunden(self):
        from contextlib import nullcontext
        return nullcontext()

    def werkstuecke(self, nr):
        return [p for p in self.kinder if p.name == nr]

    def repo_id(self, pfad=None, *, anlegen=False):
        self.repo_aufrufe.append((pfad, anlegen))
        return "repo-1" if pfad is None else "repo-" + Path(pfad).parent.name

    def repo_sichtbar(self, repo):
        return False

    def unterlauf(self, haupt, cmd, nr, kurz, flag, dach):
        self.unterlaeufe.append((haupt, cmd, nr, kurz, flag, dach))
        p = Path(dach) / nr
        p.mkdir(parents=True)
        self.kinder[p] = {"id": "kind::" + str(p), "path": str(p), "branch": "refs/heads/" + self.zweig,
                          "repoId": self.repo_id(haupt), "childWorktreeIds": [], "parentWorktreeId": None}
        return 0

    def werkstueck_anlegen(self, nr, projekt, zweig):
        self.log.append(("anlage", projekt))
        if projekt == "hmdi" and self.werk_fehler:
            raise ot.Abbruch("Werkstueck kaputt")
        return self.legacy._werkstueck_anlegen(nr, projekt, zweig)

    def git(self, *args, cwd=ot.ROOT, erlaubt=(0,), **kw):
        p = Path(cwd)
        if args[:2] == ("worktree", "list"):
            liste = (self.ziele if p == self.klon else
                     [(k, self.zweig) for k in self.kinder if k.parent.name == "kalter-stern"])
            if p == self.haupt:
                liste = [(k, self.zweig) for k in self.kinder if k.parent.name == "kalter-stern"]
            elif p not in (self.klon, ot.ROOT):
                liste = [(k, self.zweig) for k in self.kinder if k.parent == p.parent]
            return SimpleNamespace(stdout="".join(
                f"worktree {k}\0branch refs/heads/{z}\0\0" for k, z in liste), returncode=0)
        if args == ("rev-parse", "--abbrev-ref", "HEAD"):
            return SimpleNamespace(stdout=self.zweig if p in self.kinder else "main", returncode=0)
        if args == ("symbolic-ref", "--short", "HEAD"):
            return SimpleNamespace(stdout=self.zweig, returncode=0)
        if args == ("rev-parse", "--path-format=absolute", "--git-common-dir"):
            haupt = (self.haupt if p == self.haupt or p.parent.name == "kalter-stern" else
                     self.ablage / "hmdi" / "_haupt" if p.parent.name == "hmdi" else self.klon)
            return SimpleNamespace(stdout=str(haupt / ".git"), returncode=0)
        if args == ("rev-parse", "--git-path", "info/exclude"):
            return SimpleNamespace(stdout=str(self.haupt / ".git" / "info" / "exclude"), returncode=0)
        if args[0] == "merge":
            self.log.append(("merge", p))
            return SimpleNamespace(stdout="", returncode=0)
        return super().git(*args, cwd=cwd, erlaubt=erlaubt, **kw)

    def orca(self, *args):
        if args == ("repo", "list"):
            return {"repos": []}
        if args[:2] == ("worktree", "set") and args[3].startswith("id:kind::"):
            e = next(e for e in self.kinder.values() if "id:" + e["id"] == args[3])
            e["parentWorktreeId"] = args[5][3:]
            return {}
        daten = super().orca(*args)
        if args == ("worktree", "list"):
            for e in daten["worktrees"]:
                e.update(repoId="repo-ks-bau", childWorktreeIds=[k["id"] for k in self.kinder.values()
                         if k["parentWorktreeId"] == e["id"]])
            daten["worktrees"].extend(dict(e) for e in self.kinder.values())
        return daten


def test_auf_vorgabe_alt_aendert_nichts(tmp_path, monkeypatch):
    """B'2.3/19: alter Aufrufvertrag, kein Papier und kein Klon-Git."""
    monkeypatch.setenv("KS_TICKET_WEG", "alt")      # V7 (B′7.3 (c)): Alt-Weg ausdruecklich; Vorgabe ist jetzt ks-bau
    w = FakeAuf(tmp_path, monkeypatch)
    repos = []
    monkeypatch.setattr(w, "repo_id", lambda *a, **k: repos.append((a, k)) or "repo-1")
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert repos == [((), {})]
    create = orca_calls(w, "worktree", "create")[0]
    assert create[create.index("--repo") + 1] == "id:repo-1"
    assert not [c for c in w.calls if c[:2] == ("git", "fetch")]
    assert "## Papier" not in (w.basis_dir / "2700" / "Auftrag.md").read_text(encoding="utf-8")


def test_auf_schalter_an_legt_ticket_ordner_in_ks_bau_und_papier_an(tmp_path, monkeypatch):
    """B'2.3/20: echter Anlage-Kern bis zu den Git-/Orca-Systemgrenzen."""
    w = FakeB2Auf(tmp_path, monkeypatch)
    monkeypatch.setenv("KS_TICKET_WEG", "ks-bau")
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert w.repo_aufrufe[0] == (w.klon, True)
    create = orca_calls(w, "worktree", "create")[0]
    assert create[create.index("--repo") + 1] == "id:repo-ks-bau"
    assert [c for c in w.log if c[0] == "anlage"] == [("anlage", "kalter-stern")]
    assert len(w.unterlaeufe) == 1 and w.unterlaeufe[0][0] == w.haupt
    assert "## Papier" in (w.basis_dir / "2700" / "Auftrag.md").read_text(encoding="utf-8")
    assert not (w.ablage / "ks-bau" / "2700").exists()


def test_auf_fremd_schalter_an_drei_ordner_und_wiederholung(tmp_path, monkeypatch, capsys):
    w = FakeB2Auf(tmp_path, monkeypatch)
    w.projekt_name = "hmdi"
    w.werk_fehler = True
    monkeypatch.setenv("KS_TICKET_WEG", "ks-bau")
    assert ot.main(["auf", "2700"], naht=w) == 1
    assert "Werkstueck kaputt" in capsys.readouterr().err
    assert (w.basis_dir / "2700").is_dir() and (w.ablage / "kalter-stern" / "2700").is_dir()
    w.werk_fehler = False
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert "stand schon" in capsys.readouterr().out
    assert ot.main(["auf", "2700"], naht=w) == 0
    reihe = [c[1] for c in w.log if c[0] == "anlage"]
    assert reihe == ["kalter-stern", "hmdi", "hmdi"]
    assert len(orca_calls(w, "worktree", "create")) == 1
    assert len(w.unterlaeufe) == 2
    assert set(p.parent.name for p in w.kinder) == {"kalter-stern", "hmdi"}
    wirkungen = [c for c in w.log if c[0] == "anlage" or c[:3] == ("orca", "worktree", "create")]
    assert wirkungen[0][:3] == ("orca", "worktree", "create")


def test_auf_marke_ks_bau_zwei_ordner_und_sperre_bei_alt(tmp_path, monkeypatch, capsys):
    w = FakeB2Auf(tmp_path, monkeypatch)
    w.projekt_name = "ks-bau"
    monkeypatch.setenv("KS_TICKET_WEG", "alt")
    assert ot.main(["auf", "2700"], naht=w) == 1
    assert "KS_TICKET_WEG=ks-bau" in capsys.readouterr().err
    assert orca_calls(w, "worktree", "create") == []
    monkeypatch.setenv("KS_TICKET_WEG", "ks-bau")
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert [c for c in w.log if c[0] == "anlage"] == [("anlage", "kalter-stern")]
    assert not (w.ablage / "ks-bau" / "2700").exists()


def test_auf_schalter_an_papier_rest_bricht_vor_create_ab(tmp_path, monkeypatch, capsys):
    w = FakeB2Auf(tmp_path, monkeypatch)
    monkeypatch.setenv("KS_TICKET_WEG", "ks-bau")
    papier = w.ablage / "kalter-stern" / "2700"
    papier.mkdir(parents=True)
    assert ot.main(["auf", "2700"], naht=w) == 1
    assert str(papier) in capsys.readouterr().err
    assert orca_calls(w, "worktree", "create") == []
    # Ein registrierter Papier-Worktree laeuft im Wiederholungsfall von Test 21 weiter.


@pytest.mark.parametrize("wert,projekt", [("xyz", None), ("ks-bau", None), ("alt", "ks-bau")])
def test_auf_titel_prueft_schalter_klon_marke_vor_ticket_holen(tmp_path, monkeypatch, capsys, wert, projekt):
    w = FakeB2Auf(tmp_path, monkeypatch)
    monkeypatch.setenv("KS_TICKET_WEG", wert)
    if wert == "ks-bau":
        monkeypatch.setattr(w.legacy, "grundkopie_von", lambda p: tmp_path / "fehlt")
    args = ["auf", "--titel", "Neu", "--eigenstaendig"]
    if projekt:
        args += ["--projekt", projekt]
    assert ot.main(args, naht=w) == 1
    assert "ABBRUCH" in capsys.readouterr().err
    assert w.log == [] and w.effects == []


@pytest.mark.parametrize("argumente", [
    ["--starter", "orca_session_id:mini"], ["--ohne-start"],
    ["--starter", "kaputt", "--ohne-start"],
    ["--rechner", "razer", "--starter", "orca_session_id:mini", "--ohne-start"],
    ["--rechner", "razer", "--ohne-start"],
    ["--rechner", ""], ["--starter", "", "--ohne-start"], ["--starter", ""],
    ["--rechner", "razer", "--titel", "Nicht anlegen"],
    ["--rechner", "razer", "--model", "ein-modell"],
    ["--rechner", "razer", "--agent", "opencode"],
    ["--starter-ticket", "872"], ["--ohne-start", "--starter-ticket", "872"],
    ["--starter", "orca_session_id:mini", "--starter-ticket", "872"],
    ["--starter", "orca_session_id:mini", "--ohne-start", "--starter-ticket", "x"],
])
def test_3202_argument_regeln_vor_wirkung(auf_welt, argumente):
    with pytest.raises(SystemExit) as exc:
        ot.main(["auf", "2700", *argumente], naht=auf_welt)
    assert exc.value.code == 2
    assert auf_welt.log == [] and auf_welt.effects == []


def test_3202_fern_anlage_ohne_start(auf_welt, monkeypatch, capsys):
    w = auf_welt
    monkeypatch.delenv("ORCA_AGENT_SESSION_ID")
    monkeypatch.setattr(w, "rolle", lambda cwd: "ticket")
    def verboten(*a, **k):
        pytest.fail("Fern-Anlage darf weder Eltern-Sitzung noch Starter-Nummer ermitteln")
    monkeypatch.setattr(ot, "eltern_selektor", verboten)
    monkeypatch.setattr(ot, "starter_nummer", verboten)
    original_git = w.git
    def git(*a, **kw):
        if a == ("rev-parse", "--show-toplevel"):
            assert kw["cwd"] == Path.cwd()
            return SimpleNamespace(stdout=str(w.caller))
        return original_git(*a, **kw)
    monkeypatch.setattr(w, "git", git)
    assert ot.main(["auf", "2700", "--starter", "orca_session_id:mini-fern", "--ohne-start"], naht=w) == 0
    ordner = w.basis_dir / "2700"
    text = (ordner / "Auftrag.md").read_text(encoding="utf-8")
    assert "\nStarter: orca_session_id:mini-fern\n" in text
    assert "\nMeldeweg: kommentar\n" in text and "Meldeweg: worker" not in text   # GL-31: Weg per Kommentar
    assert capsys.readouterr().out.splitlines()[-1] == f"Ticket-Ordner: {ordner.resolve()}"
    create = orca_calls(w, "worktree", "create")[0]
    # #5444 V-3a-2: Worker startet ohne Eltern, niemals unter dem Ziel-Klon.
    assert "--no-parent" in create and "--parent-worktree" not in create
    assert not orca_calls(w, "agent", "launch")
    assert ("marke", "2700") in w.log and ("board",) in w.log
    assert [c for c in w.log if c[0] == "starter-ticket"] == [("starter-ticket", None)]


def test_auf_ohne_start_starter_ticket_meldeweg_kommentar(auf_welt, monkeypatch):
    """T7: `auf --ohne-start --starter X --starter-ticket 872` schreibt `Starter-Ticket: #872` und
    `Meldeweg: kommentar`, nie `Meldeweg: worker`."""
    w = auf_welt
    monkeypatch.delenv("ORCA_AGENT_SESSION_ID")
    monkeypatch.setattr(w, "rolle", lambda cwd: "ticket")
    assert ot.main(["auf", "2700", "--starter", "orca_session_id:fern-mini", "--ohne-start",
                    "--starter-ticket", "872"], naht=w) == 0
    text = (w.basis_dir / "2700" / "Auftrag.md").read_text(encoding="utf-8")
    assert "\nStarter-Ticket: #872\n" in text and "\nMeldeweg: kommentar\n" in text
    assert "Meldeweg: worker" not in text
    assert [c for c in w.log if c[0] == "starter-ticket"] == [("starter-ticket", "872")]


@pytest.mark.parametrize("mit_rolle", [True, False])
def test_3202_laufende_worker_sitzung_behaelt_auftrag(auf_welt, capsys, mit_rolle):
    from scripts import ticket_sitzung

    w = auf_welt
    assert ot.main(["auf", "2700"], naht=w) == 0
    datei = w.basis_dir / "2700" / "Auftrag.md"
    text = datei.read_text(encoding="utf-8").replace(
        "Starter: orca_session_id:sess-mini-1", "Starter: orca_session_id:urspruenglicher-mini")
    text += "Meldeweg: worker\n"
    datei.write_text(text, encoding="utf-8")
    vorher = datei.read_bytes()
    capsys.readouterr()
    w.laufende = [{"orcaSessionId": "kind-1", "state": "working"}]
    argumente = ["--starter", "orca_session_id:anderer-mini", "--ohne-start"]
    if mit_rolle:
        argumente += ["--rolle", "planer"]
    assert ot.main(["auf", "2700", *argumente], naht=w) == 1
    # #5593: Nur ausdrueckliches --rolle darf den Rollenblock aendern, nie Starter oder Meldeweg.
    if mit_rolle:
        alt = ticket_sitzung._rolle_block("ticket", "2700").replace("\n", os.linesep).encode("utf-8")
        neu = ticket_sitzung._rolle_block("planer", "2700").replace("\n", os.linesep).encode("utf-8")
        assert vorher.count(alt) == 1
        assert datei.read_bytes() == vorher.replace(alt, neu, 1)
    else:
        assert datei.read_bytes() == vorher
    assert len(orca_calls(w, "agent", "launch")) == 1
    capture = capsys.readouterr()
    assert "ist erreichbar (working)" in capture.out + capture.err
    assert "Ticket-Ordner:" not in capture.out


def test_3202_worker_bestandsordner_entfernt_starter_ticket(auf_welt, monkeypatch, capsys):
    w = auf_welt
    assert ot.main(["auf", "2700"], naht=w) == 0
    datei = w.basis_dir / "2700" / "Auftrag.md"
    assert "Starter-Ticket: #872\n" in datei.read_text(encoding="utf-8")
    capsys.readouterr()
    original_git = w.git
    def git(*a, **kw):
        if a == ("rev-parse", "--show-toplevel"):
            return SimpleNamespace(stdout=str(w.caller))
        return original_git(*a, **kw)
    monkeypatch.setattr(w, "git", git)
    def verboten(*a, **kw):
        pytest.fail("Worker darf keine Eltern-/Starter-Nummer abfragen")
    monkeypatch.setattr(ot, "eltern_selektor", verboten)
    monkeypatch.setattr(ot, "starter_nummer", verboten)
    assert ot.main(["auf", "2700", "--starter", "orca_session_id:fern-mini", "--ohne-start"], naht=w) == 0
    text = datei.read_text(encoding="utf-8")
    assert "Starter-Ticket:" not in text
    assert "Starter: orca_session_id:fern-mini\n" in text and "Meldeweg: kommentar\n" in text
    assert len(orca_calls(w, "agent", "launch")) == 1
    assert capsys.readouterr().out.splitlines()[-1] == f"Ticket-Ordner: {datei.parent.resolve()}"


@pytest.mark.parametrize("weg", ["worker", "kommentar"])
def test_3202_normales_auf_entfernt_worker_meldeweg(auf_welt, weg):
    """T8 (GL-31): das lokale `auf` entfernt auch `Meldeweg: kommentar` (sendet nie an den Starter)."""
    w = auf_welt
    assert ot.main(["auf", "2700"], naht=w) == 0
    datei = w.basis_dir / "2700" / "Auftrag.md"
    text = datei.read_text(encoding="utf-8")
    datei.write_text(text + f"Meldeweg: {weg}\n", encoding="utf-8")
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert datei.read_text(encoding="utf-8") == text
    assert len(orca_calls(w, "agent", "launch")) == 2


@pytest.mark.parametrize("weg", ["worker", "kommentar"])
def test_3202_neustart_entfernt_worker_meldeweg(neustart_welt, weg):
    w = neustart_welt
    datei = w.ordner / "Auftrag.md"
    datei.write_text(datei.read_text(encoding="utf-8") + f"Meldeweg: {weg}\n", encoding="utf-8")
    assert ot.main(["neustart", "2700"], naht=w) == 0
    assert "Meldeweg:" not in datei.read_text(encoding="utf-8")
    assert len(orca_calls(w, "agent", "launch")) == 1


# CLI-Grenze statt Orca: result.terminal aus dem lokalen Lauf in
# Ticket-Beleg pclast/gl11_e6_orca_json_roh.txt (2026-11-30, Ticket #3202).
# dispatchId: lokale Orca-CLI sowie K3/K5-Nutzlasten in
# Ticket-Beleg pclast/gl11_e6_k3k5_roh.txt:5-6,9-10,18-25.
FERN_ORCA_3202 = r'''
import json, os, sys
from pathlib import Path
args = sys.argv[1:]
spur = Path(os.environ["FERN_SPUR"])
with spur.open("a", encoding="utf-8") as f:
    f.write(json.dumps(args) + "\n")
modus = os.environ["FERN_MODUS"]
if args[:2] == ["agent", "installed"]:
    if modus == "orca-fehlt":
        sys.exit("orca nicht gefunden")
    result = {"agents": [{"id": "claude", "name": "Claude", "default": True}]}
elif args[:2] == ["agent", "list"] and "--environment" not in args:
    # Starter-Sitzung am Haupt-PC (#4029 Einhaenge-Selektor, GL-31 Starter-Ticket ueber Worktree).
    result = {"agents": [] if os.environ.get("FERN_KIND") == "starter-fehlt" else
              [{"orcaSessionId": "sess-mini-1", "worktreeId": os.environ["FERN_STARTER"]}],
              "truncated": False, "hostScope": {"omittedHostIds": []}}
elif args[:2] == ["worktree", "list"]:
    if "--environment" in args:
        host = args[args.index("--environment") + 1]
        klon = os.environ["FERN_RAZER_KLON"] if host == "razer" else "D:/ks/Bau_System"
        wt = {"id": "ziel-repo::" + klon, "path": klon, "repoId": "ziel-repo", "hostId": "local"}
    else:
        wt = {"id": os.environ["FERN_STARTER"], "path": os.environ["FERN_STARTER_PFAD"],
              "repoId": "repo-1", "hostId": "local", "branch": "refs/heads/ticket/872-mini"}
    result = {"worktrees": [wt], "truncated": False, "hostScope": {"omittedHostIds": []}}
elif args[:2] == ["worktree", "show"] and "--environment" not in args:
    result = {"worktree": {"id": os.environ["FERN_STARTER"], "path": os.environ["FERN_STARTER_PFAD"],
                           "repoId": "repo-1", "parentWorktreeId": None, "crossStoreLineage": None}}
elif args[:2] == ["worktree", "show"]:
    # Schema: read-only `orca worktree show --environment hans-mini --worktree name:3547 --json`,
    # 2026-12-10, Antwort de824150-ba63-4c6d-852b-c552f429a80d: result.worktree.
    # Die IDs/Pfade sind Testwerte; parentWorktreeId=Klon bildet den Ziel-Lauf ab (M3 offen).
    kind = os.environ.get("FERN_KIND", "ok")
    gesetzt = any(json.loads(z)[:2] == ["worktree", "set"]
                  for z in spur.read_text(encoding="utf-8").splitlines())
    key = None
    if kind == "schon-pfad":
        repo, pfad = os.environ["FERN_STARTER"].split("::", 1)
        key = "worktree:" + repo + "::" + pfad.upper().replace("/", "\\\\")
    elif kind == "fremdes-repo":
        repo, pfad = os.environ["FERN_STARTER"].split("::", 1)
        key = "worktree:" + repo.upper() + "::" + pfad
    elif kind == "beleg-fremd" and gesetzt:
        key = "worktree:fremdes-repo::C:/anderer-starter"
    elif kind == "schon" or (gesetzt and kind != "beleg-fehlt"):
        key = "worktree:" + os.environ["FERN_STARTER"]
    elif kind == "fremd":
        key = "worktree:fremdes-repo::C:/anderer-starter"
    lineage = None if key is None else {
        "childWorkspaceKey": r"worktree:ziel-repo::C:\ticket ordner\2700",
        "childInstanceId": "kind-instanz", "parent": {
            "installationId": "starter-installation", "workspaceKey": key, "instanceId": "starter-instanz"},
        "origin": "manual", "capture": {"source": "manual-action", "confidence": "explicit"},
        "createdAt": 1796897795494}
    # Der Platzhalter ist der tatsaechlich vom Terminal benutzte Klon, kein fester Host-Pfad.
    create = next(json.loads(z) for z in spur.read_text(encoding="utf-8").splitlines()
                  if json.loads(z)[:2] == ["terminal", "create"])
    klon = create[create.index("--worktree") + 1][5:]
    result = {"worktree": {"id": r"ziel-repo::C:\ticket ordner\2700",
                           "parentWorktreeId": "ziel-repo::" + klon, "crossStoreLineage": lineage}}
elif args[:2] == ["worktree", "set"]:
    if os.environ.get("FERN_KIND") == "set-fehler":
        sys.exit("Einhaengen kaputt")
    result = {"worktree": {"id": r"ziel-repo::C:\ticket ordner\2700"}}
elif args[:2] == ["repo", "list"]:
    # GL25-E1: Klon-Abfrage fuer Nicht-Razer-Rechner (Form: gl25_orca_repo_list_razer.json).
    result = {"repos": [{"id": "r1", "path": "D:/ks/Bau_System", "kind": "git",
                         "gitRemoteIdentity": {"canonicalKey": "github.com/Hans-Henschel/kalter-stern"}},
                        # #6080: zusaetzliche Code-Klon-Lesung in derselben synthetischen Testwelt.
                        {"id": "r-bau", "path": "D:/ks/Bau_System", "kind": "git",
                         "gitRemoteIdentity": {"canonicalKey": "github.com/Hans-Henschel/ks-bau"}}]}
elif args[:2] == ["terminal", "create"]:
    if modus == "unerreichbar":
        print(json.dumps({"ok": False, "error": {"code": "remote_runtime_unavailable",
            "message": "Could not connect to the remote Orca runtime at ws://razer:6768"}}))
        sys.exit(0)
    result = {"terminal": {"handle": "terminal-test"}}
elif args[:2] == ["terminal", "read"]:
    zaehler = Path(os.environ["FERN_ZAEHLER"])
    n = int(zaehler.read_text()) if zaehler.exists() else 0
    zaehler.write_text(str(n + 1))
    assert args[args.index("--cursor") + 1] == str(n)
    terminal = {"handle": "terminal-test", "status": "running", "nextCursor": str(n + 1),
                "latestCursor": str(n + 1)}
    if modus in ("echo", "echo-ohne-ende"):
        create = next(json.loads(z) for z in spur.read_text(encoding="utf-8").splitlines()
                      if json.loads(z)[:2] == ["terminal", "create"])
        befehl = create[create.index("--command") + 1]
        # Gemessene PSReadLine-Neuzeichnung: eine lange Zeile, zehn Befehls-Echos.
        terminal["tail"] = [r"PS C:\ks\Bau_System>" + befehl * 10, befehl,
                            r"PS C:\ks\Bau_System>", r"Ticket-Ordner: C:\ticket ordner\2700"]
        if modus == "echo":
            terminal["tail"] += ["WARNUNG: " + "w" * 230 + " ENDEWARN", "KS_AUF_ENDE 0"]
        else:
            terminal["status"] = "exited"  # KS_AUF_ENDE steht nur im Echo, kein echtes Ende.
    elif modus == "beendet":
        terminal.update(status="exited", tail=["ABBRUCH: Anlage kaputt"])
    elif modus == "schema":
        terminal["tail"] = None  # absichtlich ungueltiges Grenzschema
    elif modus == "lesen-weg" and n == 2:
        print(json.dumps({"ok": False, "error": {"code": "remote_runtime_unavailable",
            "message": "Could not connect to the remote Orca runtime at ws://razer:6768"}}))
        sys.exit(0)
    elif modus == "endfehler":
        terminal["tail"] = ["Set-Location: Pfad fehlt", "KS_AUF_ENDE 1"]
    elif modus == "spaeter-fehler":
        terminal["tail"] = [r"Ticket-Ordner: C:\ticket ordner\2700", "KS_AUF_ENDE 1"]
    elif n < 2:
        terminal["tail"] = []  # echtes auf druckt erst am Ende; running bleibt Lebenszeichen
    elif modus == "ohne-ende":
        terminal.update(status="exited", tail=[r"Ticket-Ordner: C:\ticket ordner\2700"])
    elif n == 2:
        terminal["tail"] = [r"Ticket-Ordner: C:\ticket ordner\2700"]
        if modus == "warnung":
            terminal["tail"][:0] = ["Ordner angelegt · WARNUNG: Board-Abgleich kaputt", "WARNUNG M5: falscher Ort"]
    else:
        terminal["tail"] = ["KS_AUF_ENDE 0"]
    result = {"terminal": terminal}
elif args[:2] == ["terminal", "close"]:
    if modus == "close":
        sys.exit("Schliessen kaputt")
    result = {"close": {"handle": "terminal-test", "ptyKilled": True}}
elif args[:2] == ["agent", "launch"]:
    # GL-31: gemessene Form (Probe P1, 2026-12-10): Sitzungs-Id unter result.outcome.sessionId.
    outcome = {"kind": "structured"} if modus == "ohne-id" else {"kind": "structured", "sessionId": "fern-1"}
    result = {"outcome": outcome, "worktreeId": "r1::C:/ks/Bau_System.worktrees/2700",
              "receipt": {"mode": "structured"}, "operationId": "op-test"}
elif args[:2] == ["chat", "rename"]:
    if modus in ("rename-fehler", "chat-pruefung-warnungen"):
        sys.exit("Umbenennen kaputt")
    result = {}
elif args[:2] == ["agent", "list"]:
    # Fern-Liste nach dem Start (`--environment <host>`): kind, state der Sitzung.
    eintrag = {"orcaSessionId": "fern-1", "kind": "terminal" if modus in ("kein-chat", "chat-pruefung-warnungen") else "chat",
               "state": "blocked" if modus == "bestaetigung" else "working",
               "worktreeId": "r1::C:/ks/Bau_System.worktrees/2700"}
    result = {"agents": [] if modus == "nicht-gelistet" else [eintrag]}
else:
    sys.exit("Unerwarteter Aufruf: " + repr(args))
print(json.dumps({"ok": True, "result": result}))
'''


@pytest.fixture
def fern_3202(auf_welt, tmp_path, monkeypatch):
    programm = tmp_path / "fern_orca.py"
    programm.write_text(FERN_ORCA_3202, encoding="utf-8")
    spur = tmp_path / "fern_spur.jsonl"
    monkeypatch.setenv("FERN_SPUR", str(spur))
    monkeypatch.setenv("FERN_RAZER_KLON", RAZER_KLON_DATEN)
    monkeypatch.setenv("FERN_ZAEHLER", str(tmp_path / "zaehler"))
    monkeypatch.setenv("FERN_MODUS", "ok")
    monkeypatch.setenv("FERN_KIND", "ok")
    monkeypatch.setenv("FERN_STARTER", auf_welt.starter_wt)
    monkeypatch.setenv("FERN_STARTER_PFAD", str(auf_welt.caller))
    monkeypatch.setenv("FERN_STARTER_WT", auf_welt.starter_wt)
    monkeypatch.setattr(ot, "ORCA_BEFEHL", (sys.executable, str(programm)))
    # V4: Nur Prozessgrenze ersetzt; produktive JSON-/Fehlerbehandlung bleibt echt.
    def prozess(argv, cwd, erlaubt=(0,), **kw):
        p = subprocess.run(argv, cwd=tmp_path, capture_output=True, text=True, encoding="utf-8", check=False,
                           stdin=subprocess.DEVNULL, timeout=30, **verborgen_kwargs())
        if p.returncode not in erlaubt:
            raise ot.Abbruch(p.stderr + p.stdout)
        return p
    monkeypatch.setattr(auf_welt, "prozess", prozess, raising=False)
    monkeypatch.setattr(auf_welt, "orca", ot.Naht.orca.__get__(auf_welt))
    # V3: Polling-Pause an der Zeit-Naht ersetzen; keine reale Wartezeit im Test.
    monkeypatch.setattr(ot.time, "sleep", lambda sekunden: None)
    _5442_fern_rollen_antwort(auf_welt, monkeypatch)
    return auf_welt, spur


# T1-T8 treiben main(), nicht den herausgeloesten Helper. Nur die CLI-Prozessgrenze ist ersetzt.
# Gefangene Fehler: fehlendes/falsches set, fehlender Beleg, stiller Fehler, Bestands-Ueberschreiben,
# unbestimmbarer Starter als Abbruch, lokaler Zuwachs, verlorene Warnung beim Worker-Abbruch.
def fern_calls_4029(spur):
    return [json.loads(z) for z in spur.read_text(encoding="utf-8").splitlines()]


def kind_set_4029(w, rechner="razer"):
    return ["worktree", "set", "--environment", rechner,
            "--worktree", r"path:C:\ticket ordner\2700", "--parent-worktree", "id:" + w.starter_wt,
            "--parent-environment", "local", "--json"]


@pytest.mark.parametrize("rechner", ["hans-mini", "razer"])
def test_4029_fern_haengt_kind_unter_starter(fern_3202, capsys, rechner):
    w, spur = fern_3202
    assert ot.main(["auf", "2700", "--rechner", rechner], naht=w) == 0
    calls = fern_calls_4029(spur)
    setzen = kind_set_4029(w, rechner)
    assert [c for c in calls if c[:2] == ["worktree", "set"]] == [setzen]
    show = ["worktree", "show", "--environment", rechner,
            "--worktree", r"path:C:\ticket ordner\2700", "--json"]
    # Audit Runde 3: Neuanlage ist kinderlos, deshalb keine Vorfahren-Lesung;
    # Vorher-/Nachher-Beleg des Kindes bleiben Pflicht (keine abgeschwaechte Set-Pruefung).
    assert [c for c in calls if c[:2] == ["worktree", "show"]] == [show, show]
    assert calls.index(next(c for c in calls if c[:2] == ["agent", "list"])) < calls.index(
        next(c for c in calls if c[:2] == ["terminal", "create"]))
    assert calls.index(next(c for c in calls if c[:2] == ["terminal", "close"])) < calls.index(show)
    assert calls.index(show) < calls.index(setzen) < len(calls) - 4
    assert calls[-4] == show and [c[:2] for c in calls[-3:]] == [
        ["agent", "launch"], ["chat", "rename"], ["agent", "list"]]
    create = next(c for c in calls if c[:2] == ["terminal", "create"])
    assert create[create.index("--worktree") + 1] == "path:" + (
        RAZER_KLON_DATEN if rechner == "razer" else "D:/ks/Bau_System")
    # #6080: auch ein konfigurierter Alt-Klon braucht die Code-Repo-Zuordnung.
    assert bool([c for c in calls if c[:2] == ["repo", "list"]])
    capture = capsys.readouterr()
    assert "WARNUNG" not in capture.out + capture.err
    assert "Sitzung: fern-1" in capture.out


@pytest.mark.parametrize("kind", ["beleg-fehlt", "beleg-fremd"])
def test_4029_fern_beleg_fehlt_warnt_laut(fern_3202, monkeypatch, capsys, kind):
    w, spur = fern_3202
    monkeypatch.setenv("FERN_KIND", kind)  # Absichtlich fehlender/abweichender Nachher-Beleg.
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=w) == 0
    capture = capsys.readouterr()
    # #5444 V-3a-2: parent:null ist belegt; der fehlende Starter-Beleg braucht
    # den direkten Set-Handgriff, nicht das hier wirkungslose einhaengen.
    assert "WARNUNG: Kind #2700 ohne Eltern-Eintrag" in capture.out
    assert "nicht belegt" in capture.out
    assert "kein Eltern-Ticket auf GitHub (parent:null belegt)" in capture.out
    assert "Starter nicht eingehaengt:" in capture.out
    assert "Eltern-Ticket nicht lesbar:" not in capture.out
    assert "python scripts/orca_ticket.py einhaengen 2700" not in capture.out
    assert subprocess.list2cmdline(["orca", *kind_set_4029(w)]) in capture.out
    assert "Sitzung: fern-1" in capture.out
    # Audit Runde 3: Neuanlage braucht keine Vorfahren-Lesung, beide Kind-Belege bleiben.
    shows = [c for c in fern_calls_4029(spur) if c[:2] == ["worktree", "show"]]
    assert len(shows) == 2
    assert shows[0] == shows[1] == ["worktree", "show", "--environment", "razer",
                                   "--worktree", r"path:C:\ticket ordner\2700", "--json"]


def test_4029_fern_set_scheitert_warnt_mit_handgriff(fern_3202, monkeypatch, capsys):
    w, spur = fern_3202
    monkeypatch.setenv("FERN_KIND", "set-fehler")
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=w) == 0
    capture = capsys.readouterr()
    # #5444 V-3a-2: bei parent:null ist der Starter das Soll, kein Ersatz.
    # Sein gescheitertes Set braucht den Handgriff mit dem belegten Selektor.
    assert "WARNUNG: Kind #2700 ohne Eltern-Eintrag" in capture.out and "Einhaengen kaputt" in capture.out
    assert "kein Eltern-Ticket auf GitHub (parent:null belegt)" in capture.out
    assert "Starter nicht eingehaengt:" in capture.out
    assert "Eltern-Ticket nicht lesbar:" not in capture.out
    assert "python scripts/orca_ticket.py einhaengen 2700" not in capture.out
    assert subprocess.list2cmdline(["orca", *kind_set_4029(w)]) in capture.out
    assert [c for c in fern_calls_4029(spur) if c[:2] == ["worktree", "set"]] == [kind_set_4029(w)]
    assert "Sitzung: fern-1" in capture.out
    assert [c[:2] for c in fern_calls_4029(spur)[-3:]] == [["agent", "launch"], ["chat", "rename"], ["agent", "list"]]


@pytest.mark.parametrize("kind", ["schon", "schon-pfad"])
def test_4029_fern_schon_eingehaengt_setzt_nicht_neu(fern_3202, monkeypatch, capsys, kind):
    w, spur = fern_3202
    monkeypatch.setenv("FERN_KIND", kind)
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=w) == 0
    calls = fern_calls_4029(spur)
    assert len([c for c in calls if c[:2] == ["worktree", "show"]]) == 1
    assert not [c for c in calls if c[:2] == ["worktree", "set"]]
    capture = capsys.readouterr()
    assert "WARNUNG" not in capture.out + capture.err
    assert "Sitzung: fern-1" in capture.out


@pytest.mark.parametrize("kind", ["fremd", "fremdes-repo"])
def test_4029_fern_fremder_eltern_wird_nicht_ueberschrieben(fern_3202, monkeypatch, capsys, kind):
    w, spur = fern_3202
    monkeypatch.setenv("FERN_KIND", kind)
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=w) == 0
    calls = fern_calls_4029(spur)
    assert not [c for c in calls if c[:2] == ["worktree", "set"]]
    capture = capsys.readouterr()
    assert "WARNUNG: Kind nicht eingehaengt" in capture.out
    erwartet = ("worktree:fremdes-repo::C:/anderer-starter" if kind == "fremd"
                else "worktree:" + w.starter_wt.replace("repo-uuid::", "REPO-UUID::", 1))
    assert erwartet in capture.out
    assert "nicht ueberschrieben" in capture.out
    assert subprocess.list2cmdline(["orca", *kind_set_4029(w)]) in capture.out
    assert "Sitzung: fern-1" in capture.out


def test_4029_fern_starter_nicht_bestimmbar_warnt_und_startet(fern_3202, monkeypatch, capsys):
    w, spur = fern_3202
    monkeypatch.setenv("FERN_KIND", "starter-fehlt")
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=w) == 0
    capture = capsys.readouterr()
    # #5444 V-3a-2: parent:null ist belegt; Starter bestimmen, dann direkt setzen.
    assert "WARNUNG: Kind #2700 ohne Eltern-Eintrag" in capture.out
    assert "sess-mini-1" in capture.out
    assert "python scripts/orca_ticket.py einhaengen 2700" not in capture.out
    assert "Eltern-Ticket nicht lesbar:" not in capture.out
    assert "kein Eltern-Ticket auf GitHub" in capture.out
    assert "orca agent list" in capture.out
    assert "--parent-worktree <Starter-Selektor>" in capture.out
    assert "Sitzung: fern-1" in capture.out
    calls = fern_calls_4029(spur)
    assert any(c[:2] == ["terminal", "create"] for c in calls)
    assert [c[:2] for c in calls[-3:]] == [["agent", "launch"], ["chat", "rename"], ["agent", "list"]]
    assert not [c for c in calls if c[:2] == ["worktree", "set"]]


def test_4029_fern_starter_lesefehler_warnt_und_startet(fern_3202, monkeypatch, capsys):
    # Fehler: OSError an der CLI-Grenze darf die Fern-Anlage nicht abbrechen.
    # Anders als starter-fehlt liefert agent list hier gar keine Antwort.
    w, spur = fern_3202
    orca = w.orca

    # #5444 V-3a-2: die Fern-Listengrenze zeit= bleibt eine funktionierende Systemgrenze.
    def lesefehler(*args, **kw):
        if args[:2] == ("agent", "list") and "--environment" not in args:   # nur das Starter-Lesen am Haupt-PC
            raise OSError("Starter-Lesen kaputt")
        return orca(*args, **kw)

    monkeypatch.setattr(w, "orca", lesefehler)
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=w) == 0
    capture = capsys.readouterr()
    # #5444 V-3a-2: GitHub ist lesbar; nur der Starter braucht den Handgriff.
    assert "WARNUNG: Kind #2700 ohne Eltern-Eintrag" in capture.out
    assert "Starter-Lesen kaputt" in capture.out
    assert "python scripts/orca_ticket.py einhaengen 2700" not in capture.out
    assert "Eltern-Ticket nicht lesbar:" not in capture.out
    assert "kein Eltern-Ticket auf GitHub" in capture.out
    assert "--parent-worktree <Starter-Selektor>" in capture.out
    assert "Sitzung: fern-1" in capture.out
    calls = fern_calls_4029(spur)
    assert any(c[:2] == ["terminal", "create"] for c in calls)
    assert any(c[:2] == ["terminal", "read"] for c in calls)
    assert [c[:2] for c in calls[-3:]] == [["agent", "launch"], ["chat", "rename"], ["agent", "list"]]
    assert not [c for c in calls if c[:2] == ["worktree", "set"]]


def test_4029_lokaler_start_ohne_rechner_unveraendert(auf_welt, capsys):
    assert ot.main(["auf", "2700"], naht=auf_welt) == 0
    calls = orca_calls(auf_welt)
    assert not [c for c in calls if c[:2] == ("worktree", "set")]
    assert not any("--parent-environment" in c for c in calls)
    create = orca_calls(auf_welt, "worktree", "create")
    assert len(create) == 1 and "--parent-worktree" in create[0]
    assert len(orca_calls(auf_welt, "agent", "launch")) == 1
    assert "WARNUNG" not in capsys.readouterr().out


def test_4029_fern_worker_start_scheitert_nach_einhaenge_warnung_traegt_warnung_mit(
        fern_3202, monkeypatch, capsys):
    w, spur = fern_3202
    monkeypatch.setenv("FERN_KIND", "set-fehler")
    monkeypatch.setenv("FERN_MODUS", "ohne-id")  # GL-31: Start ohne Sitzungs-Id = unklarer Start
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=w) == 1
    capture = capsys.readouterr()
    assert not capture.out
    # #5444 V-3a-2: auch der Abbruch behaelt bei parent:null den direkten
    # Starter-Handgriff; der bedingte Fern-Ersatztext allein belegt das nicht.
    assert "WARNUNG: Kind #2700 ohne Eltern-Eintrag" in capture.err and "Einhaengen kaputt" in capture.err
    assert "kein Eltern-Ticket auf GitHub (parent:null belegt)" in capture.err
    assert "Starter nicht eingehaengt:" in capture.err
    assert "Eltern-Ticket nicht lesbar:" not in capture.err
    assert subprocess.list2cmdline(["orca", *kind_set_4029(w)]) in capture.err
    assert "Start von Hand: orca agent launch --environment razer" in capture.err
    assert "Start-Zustand unklar" in capture.err
    calls = fern_calls_4029(spur)
    assert calls.index(kind_set_4029(w)) < len(calls) - 1
    assert calls[-1][:2] == ["agent", "launch"]


def test_gl31_chat_pruefung_fehler_behaelt_warnungen(fern_3202, monkeypatch, capsys):
    # Audit sol, #4046: Auch der Abbruch nach Launch/Umbenennen muss alle Warnungen tragen.
    w, spur = fern_3202
    monkeypatch.setenv("FERN_KIND", "set-fehler")
    monkeypatch.setenv("FERN_MODUS", "chat-pruefung-warnungen")
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=w) == 1
    capture = capsys.readouterr()
    assert not capture.out
    assert "Fern-Sitzung nicht als Chat gestartet (kind='terminal')" in capture.err
    assert "laeuft schon und wurde nicht beendet" in capture.err
    # #5444 V-3a-2: Chat-Pruefungsabbruch verliert bei belegtem parent:null
    # weder die Starter-Ursache noch den direkten Set-Handgriff.
    assert "WARNUNG: Kind #2700 ohne Eltern-Eintrag" in capture.err
    assert "Einhaengen kaputt" in capture.err
    assert "kein Eltern-Ticket auf GitHub (parent:null belegt)" in capture.err
    assert "Starter nicht eingehaengt:" in capture.err
    assert "Eltern-Ticket nicht lesbar:" not in capture.err
    assert "python scripts/orca_ticket.py einhaengen 2700" not in capture.err
    assert subprocess.list2cmdline(["orca", *kind_set_4029(w)]) in capture.err
    assert "WARNUNG: Chat-Name nicht gesetzt" in capture.err
    assert "Umbenennen kaputt" in capture.err
    assert [c[:2] for c in fern_calls_4029(spur)[-3:]] == [
        ["agent", "launch"], ["chat", "rename"], ["agent", "list"]]


@pytest.mark.parametrize("fehlt", ["sitzung", "rolle"])
def test_3202_rechner_prueft_mini_vor_orca(fern_3202, monkeypatch, capsys, fehlt):
    w, spur = fern_3202
    if fehlt == "sitzung":
        monkeypatch.delenv("ORCA_AGENT_SESSION_ID")
    else:
        monkeypatch.setattr(w, "rolle", lambda cwd: "ticket")
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=w) == 1
    capture = capsys.readouterr()
    assert not capture.out
    assert ("ORCA_AGENT_SESSION_ID fehlt" if fehlt == "sitzung" else "nur Manager oder Planer") in capture.err
    assert not spur.exists() and not w.effects and not w.ziele


# GL-31 (#4046): Nachfolger von test_3202_close_fehler_nach_anlage_startet_worker (Worker-Start entfallen).
def test_3202_close_fehler_nach_anlage_startet_chat(fern_3202, monkeypatch, capsys):
    w, spur = fern_3202
    monkeypatch.setenv("FERN_MODUS", "close")
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=w) == 0
    capture = capsys.readouterr()
    assert "Anlage am razer erfolgt (Ordner C:\\ticket ordner\\2700), Terminal-Schließen fehlgeschlagen:" in capture.out
    assert "Schliessen kaputt" in capture.out and "Sitzung: fern-1" in capture.out
    # #6080: Alt-Code-Wahl meldet ihren Klon; keine weitere Warnung darf hinzukommen.
    assert ohne_kontogrund(capture.err) == f"HINWEIS: Ticket #2700 am Rechner razer: Code aus kalter-stern ({RAZER_KLON_DATEN})\n"
    calls = [json.loads(z) for z in spur.read_text(encoding="utf-8").splitlines()]
    # E1 (#4029): show/set liegen zwischen close und Start; GL-31: Start ist agent launch, danach rename/list.
    # Audit Runde 3: Neuanlage ohne Vorfahren-Lesung; Kind-Belege umschliessen das Set.
    assert [c[:2] for c in calls[-7:]] == [["terminal", "close"], ["worktree", "show"],
        ["worktree", "set"], ["worktree", "show"],
        ["agent", "launch"], ["chat", "rename"], ["agent", "list"]]
    assert not any(c[:2] == ["orchestration", "worker-start"] for c in calls)
    assert not w.effects and not w.ziele


def test_3202_razer_warnungen_erreichen_mini(fern_3202, monkeypatch, capsys):
    w, _ = fern_3202
    monkeypatch.setenv("FERN_MODUS", "warnung")
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=w) == 0
    capture = capsys.readouterr()
    assert "Sitzung: fern-1" in capture.out
    # #6080: zusaetzlicher Alt-Code-Hinweis; beide Warnungen bleiben wortgleich geprueft.
    assert ohne_kontogrund(capture.err).splitlines() == [
        f"HINWEIS: Ticket #2700 am Rechner razer: Code aus kalter-stern ({RAZER_KLON_DATEN})",
        "Ordner angelegt · WARNUNG: Board-Abgleich kaputt", "WARNUNG M5: falscher Ort"]


def test_3202_stream_echo_gefiltert_warnung_einmal(fern_3202, monkeypatch, capsys):
    w, spur = fern_3202
    monkeypatch.setenv("FERN_MODUS", "echo")
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=w) == 0
    capture = capsys.readouterr()
    # #6080: Alt-Code-Hinweis ist kein Stream-Echo; die lange Warnung bleibt genau einmal.
    assert ohne_kontogrund(capture.err).splitlines() == [
        f"HINWEIS: Ticket #2700 am Rechner razer: Code aus kalter-stern ({RAZER_KLON_DATEN})",
        "WARNUNG: " + "w" * 230 + " ENDEWARN"]
    assert "Sitzung: fern-1" in capture.out
    assert r"Ticket-Ordner: C:\ticket ordner\2700" in capture.out
    assert "$ksExit" not in capture.out + capture.err
    assert "PS " not in capture.out + capture.err
    calls = [json.loads(z) for z in spur.read_text(encoding="utf-8").splitlines()]
    reads = [c for c in calls if c[:2] == ["terminal", "read"]]
    assert len(reads) == 1 and reads[0][reads[0].index("--cursor") + 1] == "0"


def test_3202_ende_nur_im_echo_ist_kein_erfolg(fern_3202, monkeypatch, capsys):
    w, spur = fern_3202
    monkeypatch.setenv("FERN_MODUS", "echo-ohne-ende")
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=w) == 1
    capture = capsys.readouterr()
    assert not capture.out
    assert "ohne erfolgreiches Endsignal" in capture.err
    assert "$ksExit" not in capture.err and "PS " not in capture.err
    assert "    Ticket-Ordner:" in capture.err
    calls = [json.loads(z) for z in spur.read_text(encoding="utf-8").splitlines()]
    assert not any(c[:2] in (["orchestration", "worker-start"], ["agent", "launch"]) for c in calls)
    assert calls[-1][:2] == ["terminal", "close"]


@pytest.mark.parametrize("worker", [False, True])
def test_3202_meldeweg_im_ziel_bleibt_unveraendert(auf_welt, monkeypatch, worker):
    w = auf_welt
    w.issue["body"] = "Zieltext\nMeldeweg: worker\nMeldeweg: per Mail\nEnde"
    assert ot.main(["auf", "2700"], naht=w) == 0
    datei = w.basis_dir / "2700" / "Auftrag.md"
    vorher = datei.read_text(encoding="utf-8").partition("## Erster Schritt\n")[0]
    if worker:
        original_git = w.git
        def git(*a, **kw):
            if a == ("rev-parse", "--show-toplevel"):
                return SimpleNamespace(stdout=str(w.caller))
            return original_git(*a, **kw)
        monkeypatch.setattr(w, "git", git)
    argumente = ["--starter", "orca_session_id:mini-fern", "--ohne-start"] if worker else []
    assert ot.main(["auf", "2700", *argumente], naht=w) == 0
    text = datei.read_text(encoding="utf-8")
    assert text.partition("## Erster Schritt\n")[0] == vorher
    assert "Meldeweg: worker\nMeldeweg: per Mail\n" in vorher
    steuer = text.partition("## Erster Schritt\n")[2]
    assert ("Meldeweg: kommentar\n" in steuer) == worker      # GL-31: Fern-Anlage schreibt `kommentar`
    assert "Meldeweg: worker\n" not in steuer


def test_3202_werkstueck_endet_vor_meldeweg(tmp_path, monkeypatch):
    n = ot.Naht()
    datei = tmp_path / "Auftrag.md"
    datei.write_text("## Werkstück\nalt\nMeldeweg: worker\nStarter: orca_session_id:mini\n", encoding="utf-8")
    monkeypatch.setattr(n.legacy, "_werkstueck_abschnitt", lambda *a: "## Werkstück\nneu\n")
    n.werkstueck_eintragen(tmp_path, {"number": 2700, "url": "url"}, "spiel", tmp_path)
    assert datei.read_text(encoding="utf-8") == (
        "## Werkstück\nneu\nMeldeweg: worker\nStarter: orca_session_id:mini\n")


@pytest.mark.parametrize("starter_bekannt", [True, False])
def test_gl31_fern_ersatz_nennt_starter_ticket(auf_welt, capsys, starter_bekannt):
    """Install-Fehler: Ersatz behaelt den Weckruf; unbekannter Starter wird laut benannt.

    Gegenueber test_3202_fern_fehler_laut_ohne_lokale_aenderung prueft dies ausdruecklich
    `--starter-ticket` im Ersatz des fruehen Install-Fehlers, nicht nur den Ersatz-Aufruf.
    """
    w = auf_welt
    w.installierte = []
    if not starter_bekannt:
        w.starter_agenten = []
    assert ot.main(["auf", "2700", "--rechner", "razer", "--rolle", "planer"], naht=w) == 1
    capture = capsys.readouterr()
    assert not capture.out
    assert "in Orca nicht installiert" in capture.err
    ersatz = capture.err.split("Ersatz: ", 1)[1]
    assert f"ssh {RAZER_SSH_DATEN}" in ersatz
    assert "--starter orca_session_id:sess-mini-1 --ohne-start --rolle planer" in ersatz
    if starter_bekannt:
        assert '--rolle planer --starter-ticket 872"' in ersatz
    else:
        assert "--starter-ticket" not in ersatz
        assert "Starter-Ticket nicht eingetragen (kein Weckruf des Starters bei FERTIG)" in capture.err
    assert not w.effects and not w.ziele
    assert not any(c[0] in ("ticket", "auftrag", "marke", "board") for c in w.log)
    assert not orca_calls(w, "terminal", "create") and not orca_calls(w, "agent", "launch")


def test_3202_ersatz_behaelt_rolle():
    assert "--ohne-start --rolle planer" in ot.fern_ersatz("2700", "mini", "planer", "razer", RAZER_KLON_DATEN)


# GL-31 (#4046): Nachfolger von test_3202_rechner_terminal_und_worker[ok-ready|bestaetigung-starting]; Chat-Zustaende working/blocked statt Worker ready/starting.
@pytest.mark.parametrize("modus,state", [("ok", "working"), ("bestaetigung", "blocked")])
def test_fern_start_agent_launch(fern_3202, monkeypatch, capsys, modus, state):
    """T1/T3/T5/T6 (GL-31, ersetzt `test_3202_rechner_terminal_und_worker`; alle Pruefungen der Anlage
    bleiben): Spur nach der Anlage ist `agent launch --environment razer ... --surface chat` statt
    `worker-start`; Ausgabe mit Sitzung, Host und `Folgeauftrag:`; `blocked` meldet die Bestaetigung."""
    w, spur = fern_3202
    monkeypatch.setenv("FERN_MODUS", modus)
    # Mehrere running-Antworten ohne neue Zeile sind Lebenszeichen, kein Stille-Abbruch.
    def keine_stoppuhr():
        pytest.fail("Fern-Anlage darf keine Gesamt- oder Stille-Stoppuhr verwenden")
    monkeypatch.setattr(ot.time, "monotonic", keine_stoppuhr)
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=w) == 0
    alle = [json.loads(z) for z in spur.read_text(encoding="utf-8").splitlines()]
    # Audit Runde 3: Ziel-Liste erkennt Bestand; bei Neuanlage entfaellt nur Eltern-show,
    # die genaue Reihenfolge und beide Kind-Belege um das Set bleiben geprueft.
    # E1 (#4029): Starter-Pruefung; GL-31: agent launch/rename/list statt worker-start.
    # V7 #6080: genaue Zahl der Repo-/Worktree-Listen ist kein Vertrag; Wirkungsfolge bleibt geprueft.
    listen = (["worktree", "list"], ["repo", "list"])
    assert [c[:2] for c in alle if c[:2] not in listen] == [["agent", "installed"], ["agent", "list"],
        ["terminal", "create"], ["terminal", "read"], ["terminal", "read"], ["terminal", "read"],
        ["terminal", "read"], ["terminal", "close"], ["worktree", "show"], ["worktree", "set"],
        ["worktree", "show"], ["agent", "launch"], ["chat", "rename"], ["agent", "list"]]
    anlage = next(i for i, c in enumerate(alle) if c[:2] == ["terminal", "create"])
    assert ["worktree", "list", "--environment", "razer", "--limit", str(ot.ORCA_LISTEN_GRENZE), "--json"] in alle[:anlage]
    calls = alle[anlage:]
    create = calls[0]
    assert create[create.index("--environment") + 1] == "razer"
    assert create[create.index("--shell") + 1] == "powershell.exe"
    assert create[create.index("--worktree") + 1] == "path:" + RAZER_KLON_DATEN
    command = create[create.index("--command") + 1]
    assert RAZER_KLON_DATEN in command and "'--starter' 'orca_session_id:sess-mini-1' '--ohne-start'" in command
    assert "try {" in command and "catch {" in command and "finally {" in command
    assert 'Write-Output ("KS_AUF_ENDE " + $ksExit)' in command
    reads = [c for c in calls if c[:2] == ["terminal", "read"]]
    assert [c[c.index("--cursor") + 1] for c in reads] == ["0", "1", "2", "3"]
    assert "'--starter-ticket' '872'" in command                       # T6: Starter-Ticket geht an den Host
    for c in calls[1:6]:                                               # Lesungen und Schliessen am Host
        assert c[c.index("--environment") + 1] == "razer"
        assert c[c.index("--terminal") + 1] == "terminal-test"
    # #5327: Eltern-show vor set fuegt eine Lesung ein; der letzte Start-Dreischritt bleibt gleich.
    launch, rename, liste = calls[-3:]
    for flag, wert in [("--environment", "razer"), ("--worktree", r"path:C:\ticket ordner\2700"),
                       ("--agent", "claude"), ("--surface", "chat")]:
        assert launch[launch.index(flag) + 1] == wert
    assert "--keep-open" not in launch and "--spec" not in launch      # kein Worker-Rest
    assert launch[launch.index("--prompt") + 1] == ot.sitzungs_prompt(
        "ticket", "2700", w.issue["title"], r"C:\ticket ordner\2700")
    assert rename[rename.index("--environment") + 1] == "razer"        # T4: Name am Host
    assert rename[rename.index("--session") + 1] == "fern-1"
    assert liste[liste.index("--environment") + 1] == "razer"
    assert liste[liste.index("--worktree") + 1] == r"path:C:\ticket ordner\2700"
    out = capsys.readouterr()
    assert "Sitzung: fern-1 · Host: razer" in out.out and "Ticket-Ordner:" in out.out
    # V7 #6080: Alt-Code hat jetzt einen Pflicht-Hinweis; keine sonstigen stderr-Meldungen erlauben.
    warnungen = ohne_kontogrund(out.err)
    assert len(warnungen.splitlines()) == 1
    assert warnungen.startswith("HINWEIS: ") and "Code aus kalter-stern" in warnungen
    assert "Dispatch" not in out.out
    assert out.out.splitlines()[-1] == ('Folgeauftrag: orca agent send --environment razer '
                                        'orca_session_id:fern-1 "<Text>"')
    if state == "blocked":
        assert "wartet auf Bestätigung am razer (state=blocked)" in out.out
    else:
        assert "wartet auf Bestätigung" not in out.out
    assert w.ziele == [] and not w.effects
    assert not any(c[0] in ("auftrag", "marke", "board") for c in w.log)


@pytest.mark.parametrize("modus,erwartet", [
    ("orca-fehlt", "orca nicht gefunden"),
    ("unerreichbar", "remote_runtime_unavailable"), ("beendet", "ABBRUCH: Anlage kaputt"),
    ("schema", "tail"), ("ohne-id", "Start-Zustand unklar"),
    ("endfehler", "Exit 1"), ("spaeter-fehler", "Exit 1"),
    ("ohne-ende", "ohne erfolgreiches Endsignal"), ("lesen-weg", "remote_runtime_unavailable"),
])
def test_3202_fern_fehler_laut_ohne_lokale_aenderung(fern_3202, monkeypatch, capsys, modus, erwartet):
    w, spur = fern_3202
    monkeypatch.setenv("FERN_MODUS", modus)
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=w) == 1
    capture = capsys.readouterr()
    assert not capture.out  # insbesondere keine Ticket-Ordner-Erfolgszeile
    err = capture.err
    assert not any(z.startswith("Ticket-Ordner:") for z in err.splitlines())
    if modus in ("spaeter-fehler", "ohne-ende"):
        assert "razer-Ausgabe:\n" in err and "    Ticket-Ordner:" in err
    if modus == "lesen-weg":
        assert "razer-Stand unklar (Anlage evtl. teilweise erfolgt)" in err
    if modus == "ohne-id":
        assert "Angelegter razer-Ordner:" in err and "nichts geloescht" in err
        assert "Start von Hand: orca agent launch --environment razer" in err
        assert "agent list --environment razer" in err and "kein zweiter Start" in err
        assert "--prompt" in err and "--surface chat" in err
    assert erwartet in err and f"Ersatz: ssh {RAZER_SSH_DATEN}" in err
    assert "orca agent launch --environment razer" in err and "worker-start" not in err
    assert not w.effects and not w.ziele
    calls = [json.loads(z) for z in spur.read_text(encoding="utf-8").splitlines()]
    if modus not in ("unerreichbar", "orca-fehlt"):
        assert any(c[:2] == ["terminal", "close"] for c in calls)
    # Kein stiller Rueckfall auf den Worker-Weg; ein Start (hoechstens ein launch), kein zweiter.
    assert not any(c[:2] == ["orchestration", "worker-start"] for c in calls)
    assert len([c for c in calls if c[:2] == ["agent", "launch"]]) == (1 if modus == "ohne-id" else 0)


def test_fern_start_ohne_sitzungs_id_laut(fern_3202, monkeypatch, capsys):
    """T2: Antwort ohne Sitzungs-Id: Abbruch `Start-Zustand unklar`, Handgriff mit `agent launch
    --environment`, kein zweiter Aufruf, kein rename."""
    w, spur = fern_3202
    monkeypatch.setenv("FERN_MODUS", "ohne-id")
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=w) == 1
    capture = capsys.readouterr()
    assert not capture.out
    assert "Start-Zustand unklar" in capture.err and "agent list --environment razer" in capture.err
    calls = [json.loads(z) for z in spur.read_text(encoding="utf-8").splitlines()]
    assert len([c for c in calls if c[:2] == ["agent", "launch"]]) == 1
    assert not any(c[:2] == ["chat", "rename"] for c in calls)


def test_fern_start_chat_name_am_host_fehler_nur_warnung(fern_3202, monkeypatch, capsys):
    """T4: `chat rename` traegt `--environment`; sein Fehler ist Warnung, der Start gelingt (Exit 0)."""
    w, spur = fern_3202
    monkeypatch.setenv("FERN_MODUS", "rename-fehler")
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=w) == 0
    capture = capsys.readouterr()
    assert "WARNUNG: Chat-Name nicht gesetzt:" in capture.out and "Umbenennen kaputt" in capture.out
    assert "Sitzung: fern-1" in capture.out and "Folgeauftrag:" in capture.out
    calls = [json.loads(z) for z in spur.read_text(encoding="utf-8").splitlines()]
    rename = [c for c in calls if c[:2] == ["chat", "rename"]][0]
    assert rename[rename.index("--environment") + 1] == "razer"


@pytest.mark.parametrize("modus,erwartet", [("kein-chat", "kind='terminal'"),
                                            ("nicht-gelistet", "0-mal in `agent list`")])
def test_fern_start_kein_chat_bricht_laut_ab(fern_3202, monkeypatch, capsys, modus, erwartet):
    """T16: `agent list` nach dem Start liefert `kind: terminal` (oder die Sitzung fehlt): Exit != 0, kein
    Erfolgstext, keine `Folgeauftrag:`-Zeile; Text nennt kind, `agent list --environment` und dass die
    Sitzung schon laeuft und Hans sie schliessen muss (sonst blockt die Wiederholung)."""
    w, spur = fern_3202
    monkeypatch.setenv("FERN_MODUS", modus)
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=w) == 1
    capture = capsys.readouterr()
    assert "Sitzung:" not in capture.out and "Folgeauftrag:" not in capture.out + capture.err
    assert erwartet in capture.err and "agent list --environment razer" in capture.err
    assert "fern-1" in capture.err and "laeuft schon" in capture.err and "Sitzung erreichbar" in capture.err
    calls = [json.loads(z) for z in spur.read_text(encoding="utf-8").splitlines()]
    assert len([c for c in calls if c[:2] == ["agent", "launch"]]) == 1   # nichts beendet, nichts neu gestartet


def test_fern_anlage_reicht_starter_ticket_durch(fern_3202, monkeypatch, capsys):
    """T6: Ohne bestimmbare Starter-Nummer: Warnung, kein `--starter-ticket` im Anlage-Befehl, Start laeuft."""
    w, spur = fern_3202
    monkeypatch.setattr(ot, "starter_nummer", lambda selektor: (None, "Pfad ist kein Ticket-Ordner (x)"))
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=w) == 0
    out = capsys.readouterr().out
    assert "WARNUNG: Starter-Ticket nicht eingetragen" in out and "kein Weckruf" in out
    calls = [json.loads(z) for z in spur.read_text(encoding="utf-8").splitlines()]
    create = [c for c in calls if c[:2] == ["terminal", "create"]][0]
    assert "--starter-ticket" not in create[create.index("--command") + 1]


def test_rechner_argumentfehler_text_ohne_worker(auf_welt, capsys):
    """T17: `auf --rechner razer --model x` endet mit Exit 2 und dem neuen Text ohne Worker."""
    with pytest.raises(SystemExit) as exc:
        ot.main(["auf", "2700", "--rechner", "razer", "--model", "x"], naht=auf_welt)
    assert exc.value.code == 2
    err = capsys.readouterr().err
    assert "startet eine Claude-Sitzung ohne --model" in err and "Worker" not in err


def test_launch_sitzungs_id_probe_form_haupt_pc_und_fern():
    """E1 (Router-Entscheid): eine Hilfsfunktion liest die Id aus der gemessenen Probe-Form
    (`outcome.sessionId`) und, wie bisher, aus `sessionId`/`id`."""
    probe = {"outcome": {"kind": "structured", "sessionId": "s-1", "handle": "h"},
             "worktreeId": "w", "receipt": {"mode": "structured"}, "operationId": "op"}
    assert ot.launch_sitzungs_id(probe) == "s-1"
    assert ot.launch_sitzungs_id({"sessionId": "s-2"}) == "s-2"
    assert ot.launch_sitzungs_id({"id": "s-3"}) == "s-3"
    assert ot.launch_sitzungs_id({"outcome": {"kind": "structured"}}) is None
    assert ot.launch_sitzungs_id(None) is None and ot.launch_sitzungs_id({"sessionId": ""}) is None


def test_haupt_pc_start_liest_id_aus_outcome(auf_welt, monkeypatch, capsys):
    """E1: der Haupt-PC-Pfad setzt den Chat-Namen auch bei der Probe-Form (heute: Warnung
    `Chat-Name nicht gesetzt: Launch-Antwort ohne Sitzungs-Id`)."""
    w = auf_welt
    original = w.orca
    def orca(*args, **kw):
        if args[:2] == ("agent", "launch"):
            original(*args, **kw)
            return {"outcome": {"kind": "structured", "sessionId": "neu-1"}}
        return original(*args, **kw)
    monkeypatch.setattr(w, "orca", orca)
    assert ot.main(["auf", "2700"], naht=w) == 0
    out = capsys.readouterr().out
    assert "Sitzung gestartet (neu-1)" in out and "Chat-Name nicht gesetzt" not in out
    assert orca_calls(w, "chat", "rename")[0][2:4] == ("--session", "neu-1")


@pytest.fixture
def auf_welt(tmp_path, monkeypatch):
    return FakeAuf(tmp_path, monkeypatch)


def eltern_5165(w, repo="repo-1", host="local"):
    w.github_parent = {"number": 3330}
    e = {"id": "repo-1::eltern-3330", "path": str(w.basis_dir / "3330"),
         "repoId": repo, "hostId": host, "branch": "refs/heads/ticket/3330-eltern"}
    w.starter_eintraege.append(e)
    # #5444 V-3a-2: oertliche Eintraege brauchen auch den Platten-Beleg.
    Path(e["path"]).mkdir(parents=True, exist_ok=True)
    return e


def parent_aufrufe_5165(w):
    return [c for c in w.calls if c[:3] == ("gh", "issue", "view") and c[-1] == "number,parent"]


def create_eltern_5165(w):
    c = orca_calls(w, "worktree", "create")[0]
    return c[c.index("--parent-worktree") + 1]


def test_5165_1_github_eltern_statt_starter(auf_welt):
    # Fehler: #4975 haengt unter Starter #867 statt GitHub-Eltern #3330.
    w = auf_welt
    e = eltern_5165(w)
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert create_eltern_5165(w) == "id:" + e["id"]
    assert len(parent_aufrufe_5165(w)) == 1


@pytest.mark.parametrize("mit_titel", [False, True], ids=["nummer", "titel-eltern"])
def test_5165_11_ausgelassene_fern_hosts_mit_lokalem_starter(auf_welt, monkeypatch, mit_titel):
    # Fehler R1: Eltern-Suche ohne lokalen Beleg bricht bei gekoppelten Fernhosts ab.
    # Naechster Test: T5165-1/5 pruefen die Wahl, aber nur mit vollstaendiger Host-Liste.
    w = auf_welt
    e = eltern_5165(w)
    w.starter_eintraege[0]["hostId"] = "local"
    original = w.orca

    def orca(*args):
        antwort = original(*args)
        if args in (("worktree", "list"), ("agent", "list")):
            antwort["hostScope"]["omittedHostIds"] = ["runtime:fern-1", "runtime:fern-2"]
        return antwort

    monkeypatch.setattr(w, "orca", orca)
    args = (["auf", "--titel", "Neuer Bau", "--eltern", "3330"] if mit_titel
            else ["auf", "2700"])
    assert ot.main(args, naht=w) == 0
    assert create_eltern_5165(w) == "id:" + e["id"]
    assert len(parent_aufrufe_5165(w)) == (0 if mit_titel else 1)
    assert len(orca_calls(w, "worktree", "create")) == 1
    assert len(orca_calls(w, "agent", "launch")) == 1


def test_5165_2_kein_eltern_ticket(auf_welt):
    w = auf_welt
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert create_eltern_5165(w) == "id:" + w.starter_wt
    assert len(parent_aufrufe_5165(w)) == 1


def test_5165_3_kein_eltern_ordner(auf_welt):
    w = auf_welt
    w.github_parent = {"number": 3330}
    assert ot.main(["auf", "2700"], naht=w) == 0
    # #5444 V-3a-2: fehlende Eltern blockieren das spaetere Nachhaengen nicht.
    assert "--no-parent" in orca_calls(w, "worktree", "create")[0]
    assert w.kind_eltern is None


@pytest.mark.parametrize("repo,host", [("anderes-repo", "local"), ("repo-1", "remote")])
def test_5165_4_eltern_repo_und_host_eingrenzen(auf_welt, repo, host):
    w = auf_welt
    e = eltern_5165(w, repo, host)
    assert ot.main(["auf", "2700"], naht=w) == 0
    # #5444 V-3a-2: Repo ist frei, der lokale Host-Beleg bleibt zwingend.
    if host == "local":
        assert create_eltern_5165(w) == "id:" + e["id"]
    else:
        assert "--no-parent" in orca_calls(w, "worktree", "create")[0]
        assert w.kind_eltern is None


def test_5165_5_titel_eltern_ohne_parent_abruf(auf_welt):
    w = auf_welt
    e = eltern_5165(w)
    assert ot.main(["auf", "--titel", "Neuer Bau", "--eltern", "3330"], naht=w) == 0
    assert create_eltern_5165(w) == "id:" + e["id"]
    assert not parent_aufrufe_5165(w)


@pytest.mark.parametrize("quelle", ["gh kaputt", "parent-Feld unlesbar"])
def test_5165_6_gh_grenze_warnt_mit_handgriff(auf_welt, capsys, quelle):
    w = auf_welt
    if quelle == "gh kaputt":
        w.parent_fehler = quelle
    else:
        w.github_parent = {"number": "unlesbar"}
    assert ot.main(["auf", "2700"], naht=w) == 0
    # #5444 V-3a-2: Lesefehler ist kein parent:null; Wiederholung genau einmal.
    assert "--no-parent" in orca_calls(w, "worktree", "create")[0]
    assert w.kind_eltern is None and len(parent_aufrufe_5165(w)) == 2
    out = capsys.readouterr().out
    for teil in ("WARNUNG:", "Eltern-Ticket nicht lesbar", quelle,
                 "ohne Eltern-Eintrag", "python scripts/orca_ticket.py einhaengen 2700"):
        assert teil in out
    assert "Eltern = startende Sitzung" not in out


def test_5165_7_starter_ticket_bleibt_starter(auf_welt):
    w = auf_welt
    eltern_5165(w)
    assert ot.main(["auf", "2700"], naht=w) == 0
    text = (w.basis_dir / "2700" / "Auftrag.md").read_text(encoding="utf-8")
    assert "Starter-Ticket: #872\n" in text
    assert "Starter-Ticket: #3330" not in text


def test_5165_8_gleiches_repo_kein_werkstueck(auf_welt):
    w = auf_welt
    e = eltern_5165(w)
    assert ot.main(["auf", "2700"], naht=w) == 0
    selektor = create_eltern_5165(w)
    assert selektor == "id:" + e["id"]
    eintraege = w.orca("worktree", "list")["worktrees"]
    kind = ot.eintrag_finden(eintraege, w.basis_dir / "2700")
    assert kind["parentWorktreeId"] == e["id"]
    e["childWorktreeIds"] = [kind["id"]]
    assert ot.werkstueck_eltern({e["id"]: e}, kind) is None
    ziel = SimpleNamespace(pfad=Path(e["path"]), nr="3330")
    assert ot.werkstuecke_finden(w, ziel, [e, kind]) == []


# #5329 E6: Abhaengigkeiten: werkstuecke_finden -> ruhen_kern,
# verworfen_vorpruefung, werkstuecke_pruefen, werkstueck_starten; lage bleibt gleich.
# Regeln, Orca-Schreibwege, #5325/#5327: Aenderungsbedarf leer.
def unter_kind5329(w, monkeypatch):
    """Nur Orcas Listen-Grenze erweitern; Erkennung und Raeumen bleiben echt."""
    import ticket_sitzung
    monkeypatch.setattr(ticket_sitzung, "_ablage", lambda: w.ablage)
    kind_pfad = w.target.parent / "5280"
    kind_pfad.mkdir()
    kind = {"id": "unter-id", "repoId": "werkzeug-repo", "path": str(kind_pfad),
            "branch": "refs/heads/ticket/5280-unter", "hostId": "local",
            "isMainWorktree": False,
            "parentWorktreeId": "repo-id::" + str(w.target), "childWorktreeIds": []}
    original = w.orca

    def orca(*args):
        daten = original(*args)
        if args == ("worktree", "list"):
            steuer = ot.eintrag_finden(daten["worktrees"], w.target)
            if steuer is not None:
                steuer["childWorktreeIds"].append(kind["id"])
            daten["worktrees"].append(dict(kind))
        return daten

    monkeypatch.setattr(w, "orca", orca)
    return kind


@pytest.fixture
def unter5329(tmp_path, monkeypatch):
    w = FakeFremdEnde(tmp_path, monkeypatch)
    w.w_entry = False
    monkeypatch.setattr(w, "werkstuecke", lambda nr: [])
    unter_kind5329(w, monkeypatch)
    eintraege = w.orca("worktree", "list")["worktrees"]
    return w, eintraege[0], eintraege[-1], eintraege


def test_5329_t19_unter_ticket_finden(unter5329):
    """T19 | E6: wie test_5165_8, neu andere repoId: kein Fremd-Kind-Abbruch."""
    w, steuer, kind, eintraege = unter5329
    assert steuer["repoId"] != kind["repoId"]
    assert ot.werkstuecke_finden(w, ot.Ziel(w.target, w.zweig), eintraege) == []
    assert w.effects == []


def test_5329_t19c_ende_gleiche_raeumliste(unter5329, monkeypatch, capsys):
    """T19c | E6: test_5165_8 prueft nicht ende/werkstuecke_pruefen.
    Paar-Test: Unter-Ticket mit gleicher/fremder repoId -> identische Raeumliste.
    """
    w, steuer, kind, eintraege = unter5329
    original = FakeFremdEnde.orca.__get__(w)
    monkeypatch.setattr(w, "orca", lambda *a: {"worktrees": eintraege, "truncated": False,
                        "hostScope": {"omittedHostIds": []}}
                        if a == ("worktree", "list") else original(*a))
    listen = []
    echt = ot.werkstuecke_pruefen

    def pruefen(*a, **k):
        b = echt(*a, **k)
        listen.append([ot.norm(f.ziel.pfad) for f in b.werkstuecke])
        return b

    monkeypatch.setattr(ot, "werkstuecke_pruefen", pruefen)
    for repo in (steuer["repoId"], "werkzeug-repo"):
        kind["repoId"] = repo
        assert run(w, "--pruefen") == 0, capsys.readouterr()
    assert listen == [[], []]
    assert w.effects == []


def test_5329_t20_ablage_bleibt_fremd(unter5329, monkeypatch):
    """T20 | E6: gegen T19 isoliert nur Bedingung 3 (beide Geschwister unter Ablage)."""
    import ticket_sitzung
    w, _steuer, _kind, eintraege = unter5329
    monkeypatch.setattr(ticket_sitzung, "_ablage", lambda: w.target.parent)
    with pytest.raises(ot.Abbruch, match="Fremdes Orca-Kind"):
        ot.werkstuecke_finden(w, ot.Ziel(w.target, w.zweig), eintraege)
    assert w.effects == []


@pytest.mark.parametrize("feld,wert", [
    ("repoId", None), ("repoId", ""), ("path", ""), ("path", None), ("path", 42),
    ("path", "fehlt"),
])
def test_5329_t20e_schema_bleibt_abbruch(unter5329, feld, wert):
    """T20e | E6: T19 hat gueltige Felder; nie TypeError oder stille Freigabe."""
    w, steuer, kind, eintraege = unter5329
    if wert == "fehlt":
        del kind[feld]
    else:
        kind[feld] = wert
    assert ot.unter_ticket_kind(kind, steuer, w.ablage) is False
    with pytest.raises(ot.Abbruch):
        ot.werkstuecke_finden(w, ot.Ziel(w.target, w.zweig), eintraege)
    assert w.effects == []


@pytest.mark.parametrize("fehler", ["ordnername", "oberordner", "gleiche-nummer", "kein-ticket"])
def test_5329_t20b_pfad_zweig_widerspruch(unter5329, fehler):
    """T20b | E6: T19 prueft keine Pfad-/Zweig-Widersprueche."""
    w, _steuer, kind, eintraege = unter5329
    if fehler == "ordnername":
        kind["path"] = str(w.target.parent / "falscher-name")
    elif fehler == "oberordner":
        # Bedingung (2) isolieren: ausserhalb der Ablage bleibt (3) erfuellt.
        kind["path"] = str(w.target.parent / "anders" / "5280")
        assert not Path(kind["path"]).is_relative_to(w.ablage)
    elif fehler == "gleiche-nummer":
        kind["branch"] = "ticket/2118-kind"
        kind["path"] = str(w.target.parent / "2118")
    else:
        kind["branch"] = "main"
    with pytest.raises(ot.Abbruch):
        ot.werkstuecke_finden(w, ot.Ziel(w.target, w.zweig), eintraege)
    assert w.effects == []


def test_5329_t20c_werkstueck_neben_unter_ticket(tmp_path, monkeypatch):
    """T20c | E6: test_finden_drei_ordner hat kein Unter-Ticket neben dem Werkstueck."""
    w = FakeFremdEnde(tmp_path, monkeypatch)
    kind = unter_kind5329(w, monkeypatch)
    eintraege = w.orca("worktree", "list")["worktrees"]
    funde = ot.werkstuecke_finden(w, ot.Ziel(w.target, w.zweig), eintraege)
    assert [ot.norm(f.ziel.pfad) for f in funde] == [ot.norm(w.werk)]
    assert ot.norm(kind["path"]) not in [ot.norm(f.ziel.pfad) for f in funde]
    assert w.effects == []


@pytest.mark.parametrize("fehler", ["id-fehlt", "hin-fehlt", "rueck-fehlt"])
def test_5329_t20d_kette_bleibt_streng(unter5329, fehler):
    """T20d | E6: T19 hat beidseitige Verweise; unlesbare Kette bleibt Abbruch."""
    w, steuer, kind, eintraege = unter5329
    if fehler == "id-fehlt":
        del kind["id"]
    elif fehler == "hin-fehlt":
        steuer["childWorktreeIds"] = []
    else:
        kind["parentWorktreeId"] = None
    with pytest.raises(ot.Abbruch):
        ot.werkstuecke_finden(w, ot.Ziel(w.target, w.zweig), eintraege)
    assert w.effects == []


def test_5165_9_worker_ohne_parent_abruf(auf_welt, monkeypatch):
    w = auf_welt
    eltern_5165(w)
    original = w.git
    def git(*args, **kwargs):
        if args == ("rev-parse", "--show-toplevel"):
            return SimpleNamespace(stdout=str(w.caller))
        return original(*args, **kwargs)
    monkeypatch.setattr(w, "git", git)
    assert ot.main(["auf", "2700", "--ohne-start", "--starter", "orca_session_id:mini"], naht=w) == 0
    # #5444 V-3a-2: Worker legt nie den Klon als Eltern ein.
    assert "--no-parent" in orca_calls(w, "worktree", "create")[0]
    assert "--parent-worktree" not in orca_calls(w, "worktree", "create")[0]
    assert not parent_aufrufe_5165(w)


@pytest.mark.parametrize("vorhandener_verweis", [None, "fremd::bestehend"])
def test_5165_10_nachsetzen_nur_ohne_verweis(wiederholung_4029, vorhandener_verweis):
    w = wiederholung_4029
    e = eltern_5165(w)
    w.kind_eltern = vorhandener_verweis
    assert ot.main(["auf", "2700"], naht=w) == 0
    setzen = orca_calls(w, "worktree", "set")
    if vorhandener_verweis is None:
        assert len(setzen) == 1
        assert setzen[0][-1] == "id:" + e["id"]
        assert w.kind_eltern == e["id"]
        assert len(parent_aufrufe_5165(w)) == 1
    else:
        assert not setzen and w.kind_eltern == vorhandener_verweis
        # Auch vorhandene Verweise werden gegen das GitHub-Eltern-Ziel geprueft.
        assert len(parent_aufrufe_5165(w)) == 1


@pytest.mark.parametrize("verweis", ["github", "lineage", "fremd"])
def test_5165_12_wiederanlauf_prueft_github_eltern(wiederholung_4029, capsys, verweis):
    # Fehler: korrekte GitHub-Eltern gelten als fremd; Handgriff zeigt auf Starter.
    # Naechster Test: T5165-10 schuetzt nur vor Ueberschreiben, nicht vor falschen Warnungen.
    w = wiederholung_4029
    e = eltern_5165(w)
    if verweis == "lineage":
        w.kind_lineage = {"parent": {"workspaceKey": "worktree:" + e["id"]}}
    else:
        w.kind_eltern = e["id"] if verweis == "github" else "fremd::bestehend"
    assert ot.main(["auf", "2700"], naht=w) == 0
    out = capsys.readouterr().out
    assert not orca_calls(w, "worktree", "set")
    if verweis == "fremd":
        assert "fremder Eltern-Verweis" in out
        assert "--parent-worktree id:" + e["id"] in out
        assert "--parent-worktree id:" + w.starter_wt not in out
        assert w.kind_eltern == "fremd::bestehend"
    else:
        assert "Kind nicht eingehaengt" not in out
        assert "Handgriff:" not in out
        if verweis == "github":
            assert w.kind_eltern == e["id"]
        else:
            assert w.kind_lineage["parent"]["workspaceKey"] == "worktree:" + e["id"]
    assert len(parent_aufrufe_5165(w)) == 1


@pytest.mark.parametrize("quelle", ["gh kaputt", "parent-Feld unlesbar"])
@pytest.mark.parametrize("verweis", ["github", "lineage", "fremd", "fehlend"])
def test_5165_13_wiederanlauf_gh_ausfall_bewahrt_verweis(
        wiederholung_4029, capsys, quelle, verweis):
    # Fehler R2: unbekannte Eltern erzeugen eine falsche Reparaturanweisung auf Starter.
    # Naechster Test T5165-12 kennt das gh-Ziel; T5165-6 prueft nur Neuanlage.
    w = wiederholung_4029
    e = eltern_5165(w)
    if verweis == "lineage":
        w.kind_lineage = {"parent": {"workspaceKey": "worktree:" + e["id"]}}
    elif verweis != "fehlend":
        w.kind_eltern = e["id"] if verweis == "github" else "fremd::bestehend"
    if quelle == "gh kaputt":
        w.parent_fehler = quelle
    else:
        w.github_parent = {"number": "unlesbar"}
    vorher = (w.kind_eltern, w.kind_lineage)
    assert ot.main(["auf", "2700"], naht=w) == 0
    out = capsys.readouterr().out
    assert quelle in out and "WARNUNG" in out
    # #5444 V-3a-2: ein frischer zweiter Versuch, kein Starter-Ersatz.
    assert len(parent_aufrufe_5165(w)) == 2
    # Audit R2-4: auch ohne Verweis ist ein unbekanntes Soll-Ziel kein Starter-Beleg.
    assert not orca_calls(w, "worktree", "set")
    assert (w.kind_eltern, w.kind_lineage) == vorher
    # #5444 V-3a-2: einheitliche laute Zeile statt blindem Set-Handgriff.
    assert "Eintrag unveraendert" in out
    assert "python scripts/orca_ticket.py einhaengen 2700" in out
    assert "fremder Eltern-Verweis" not in out
    assert "Ordner haengt unter der startenden Sitzung" not in out
    assert "Eltern = startende Sitzung" not in out
    assert "--parent-worktree" not in out


@pytest.mark.parametrize("fehler", ["gh", "parent", "trunkiert", "orca"])
@pytest.mark.parametrize("verweis", ["github", "fehlend"])
def test_5165_12_unbestimmtes_ziel_ohne_set_handgriff(
        wiederholung_4029, monkeypatch, capsys, fehler, verweis):
    # Fehler: Lesefehler lassen Starter als scheinbar belegtes Reparatur-Ziel stehen.
    # Naechster Test: T5165-13 prueft gh, nicht die Orca-Grenze der Eltern-Wahl.
    w = wiederholung_4029
    e = eltern_5165(w)
    w.kind_eltern = e["id"] if verweis == "github" else None
    vorher = w.kind_eltern
    if fehler == "gh":
        w.parent_fehler = "gh kaputt"
    elif fehler == "parent":
        w.github_parent = {"number": "unlesbar"}
    original_gh, original_orca = w.gh, w.orca
    eltern_lesen = False

    def gh(*args):
        nonlocal eltern_lesen
        if args == ("issue", "view", "2700", "--json", "number,parent"):
            eltern_lesen = True
        return original_gh(*args)

    def orca(*args):
        nonlocal eltern_lesen
        if eltern_lesen and args == ("worktree", "list") and fehler in ("trunkiert", "orca"):
            eltern_lesen = False
            if fehler == "orca":
                raise ot.Abbruch("Orca-Eltern-Lesung ausgefallen")
            antwort = original_orca(*args)
            antwort["truncated"] = True
            return antwort
        return original_orca(*args)

    monkeypatch.setattr(w, "gh", gh)
    monkeypatch.setattr(w, "orca", orca)
    assert ot.main(["auf", "2700"], naht=w) == 0
    out = capsys.readouterr().out
    assert not orca_calls(w, "worktree", "set")
    assert w.kind_eltern == vorher
    assert "--parent-worktree" not in out
    assert "fremder Eltern-Verweis" not in out
    # #5444 V-3a-2: ein frischer zweiter Versuch endet mit Selbstheil-Befehl.
    assert "Eintrag unveraendert" in out
    assert "python scripts/orca_ticket.py einhaengen 2700" in out
    assert len(parent_aufrufe_5165(w)) == 2
    assert len(orca_calls(w, "agent", "launch")) == 1


@pytest.fixture
def wiederholung_4029(auf_welt):
    """Vollstaendiger Bestandsordner ohne Eltern, nur externe Naht gefaelscht."""
    w = auf_welt
    ordner = w.basis_dir / "2700"
    ordner.mkdir(parents=True)
    w.ziele.append((ordner, "ticket/2700-neuer-bau-test"))
    w.kind_eltern = None
    return w


def test_4029_w2_vorhanden_ohne_eltern_setzt_eltern_und_belegt(wiederholung_4029, capsys):
    w = wiederholung_4029
    assert ot.main(["auf", "2700"], naht=w) == 0
    setzen = ("worktree", "set", "--worktree", f"path:{w.ziele[0][0]}",
              "--parent-worktree", "id:" + w.starter_wt)
    assert orca_calls(w, "worktree", "set") == [setzen]
    shows = orca_calls(w, "worktree", "show")
    # #5327: vor dem Set wird zusaetzlich die Eltern-Kette gelesen, Kind-Belege bleiben zwei.
    assert len(shows) == 3
    assert shows[1] == ("worktree", "show", "--worktree", "id:" + w.starter_wt)
    assert w.log.index(("sitzungen", str(w.ziele[0][0]))) < w.log.index(("orca", *setzen))
    assert w.log.index(("orca", *setzen)) < w.log.index(("orca", *shows[-1]), w.log.index(("orca", *setzen)))
    assert "Sitzung gestartet" in capsys.readouterr().out


def test_4029_w2_erfolg_schreibt_beleg_zeile_in_start_ausgabe(wiederholung_4029, capsys):
    w = wiederholung_4029
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert f"Eltern nachgesetzt: id:{w.starter_wt}, geprueft" in capsys.readouterr().out


def test_4029_w2_vorhanden_gleicher_eltern_setzt_nicht_neu(wiederholung_4029, capsys):
    w = wiederholung_4029
    w.kind_eltern = w.starter_wt
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert not orca_calls(w, "worktree", "set")
    assert "Kind nicht eingehaengt" not in capsys.readouterr().out


def test_4029_w2_vorhanden_fremder_eltern_bleibt_und_warnt(wiederholung_4029, capsys):
    w = wiederholung_4029
    w.kind_eltern = "fremd::pfad"
    assert ot.main(["auf", "2700"], naht=w) == 0
    out = capsys.readouterr().out
    assert "fremder Eltern" in out and "Handgriff:" in out and "Sitzung gestartet" in out
    assert not orca_calls(w, "worktree", "set") and w.kind_eltern == "fremd::pfad"


def test_4029_w2_set_scheitert_warnt_und_startet(wiederholung_4029, capsys):
    w = wiederholung_4029
    w.kind_set_fehler = True
    assert ot.main(["auf", "2700"], naht=w) == 0
    out = capsys.readouterr().out
    assert "Set kaputt" in out and "Handgriff:" in out and "Sitzung gestartet" in out
    assert "Eltern nachgesetzt:" not in out


def test_4029_w2_starter_nicht_bestimmbar_warnt_und_startet(wiederholung_4029, capsys):
    w = wiederholung_4029
    w.starter_agenten = []
    assert ot.main(["auf", "2700"], naht=w) == 0
    out = capsys.readouterr().out
    # #5444 V-3a-2: parent:null ist belegt; unbekannten Starter offen mit Set-Handgriff nennen.
    assert "WARNUNG: Kind #2700 Eintrag unveraendert" in out and "Sitzung gestartet" in out
    assert "kein Eltern-Ticket auf GitHub (parent:null belegt)" in out
    assert "Starter nicht eingehaengt" in out
    assert "Handgriff: orca worktree set --worktree" in out
    assert "--parent-worktree <Starter-Selektor> --json" in out
    assert "Eltern-Ticket nicht lesbar" not in out and "einhaengen 2700" not in out
    assert not orca_calls(w, "worktree", "set")


def test_4029_w2_warnung_bleibt_im_abbruch_nach_launch_fehler(wiederholung_4029, capsys):
    w = wiederholung_4029
    w.kind_set_fehler = w.launch_fehler = True
    assert ot.main(["auf", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Start-Zustand unklar" in err and "Set kaputt" in err and "Handgriff:" in err


def test_4029_w2_neustart_setzt_keine_eltern(neustart_welt, capsys):
    w = neustart_welt
    w.kind_eltern = None
    assert ot.main(["neustart", "2700"], naht=w) == 0
    assert "Sitzung gestartet" in capsys.readouterr().out
    assert not orca_calls(w, "worktree", "set")


def test_4029_w2_laufende_sitzung_wird_nie_umgehaengt(wiederholung_4029, capsys):
    w = wiederholung_4029
    w.laufende = [{"orcaSessionId": "kind-1", "state": "working"}]
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert "nichts gestartet" in capsys.readouterr().out
    assert not orca_calls(w, "worktree", "set") and not orca_calls(w, "worktree", "show")


def wiederaufnahme_pruefen(text):
    assert "Zur Wiederaufnahme:" in text
    assert "--retry-request <id aus der urspruenglichen Fehlermeldung>" in text
    assert "greift nur, solange Orca das Anlegen noch fuehrt" in text
    assert "retry_not_replayable" in text
    assert ("Der Besitzer prueft den Ordner und sichert erhaltenswerte Aenderungen; "
            "danach reparieren oder neu anlegen.") in text
    assert "reset" not in text and "checkout ." not in text and "worktree ps" not in text


def test_4029_w2_halbfertig_index_fehlt_bricht_ab_ohne_sitzung(wiederholung_4029, capsys):
    w = wiederholung_4029
    # Fehlender Pfad statt Loeschen einer Datei: fehlender Index ist das einzige Kriterium.
    w.index_datei = w.index_datei.parent / "fehlender-index"
    assert ot.main(["auf", "2700"], naht=w) == 1
    wiederaufnahme_pruefen(capsys.readouterr().err)
    assert not orca_calls(w, "agent", "launch") and not orca_calls(w, "worktree", "show")
    assert not [c for c in w.log if c[0] in ("auftrag", "starter", "marke")]


def test_4029_w2_vollstaendig_mit_initializing_sperre_startet_mit_warnung(wiederholung_4029, capsys):
    w = wiederholung_4029
    w.kind_sperre = "initializing"
    assert ot.main(["auf", "2700"], naht=w) == 0
    out = capsys.readouterr().out
    assert "liegengebliebene Orca-Sperre" in out and "initializing" in out and "Sitzung gestartet" in out


def test_4029_w2_vorhanden_crossstorelineage_gefuellt_setzt_nicht(wiederholung_4029, capsys):
    w = wiederholung_4029
    w.kind_lineage = {"parent": {"workspaceKey": "worktree:fremd::pfad"}}
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert orca_calls(w, "worktree", "show") and not orca_calls(w, "worktree", "set")
    assert "fremder Eltern" in capsys.readouterr().out


def test_4029_w2_vollstaendiger_ordner_ohne_createdat_startet(wiederholung_4029, capsys):
    w = wiederholung_4029
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert "Sitzung gestartet" in capsys.readouterr().out


def test_4029_w2_andere_lockreason_warnt_ohne_abbruch(wiederholung_4029, capsys):
    w = wiederholung_4029
    w.kind_sperre = "fremder-sperrgrund"
    assert ot.main(["auf", "2700"], naht=w) == 0
    out = capsys.readouterr().out
    assert "WARNUNG" in out and "fremder-sperrgrund" in out and "Sitzung gestartet" in out


def test_4029_w2_create_timeout_meldung_traegt_handgriff_und_volle_antwort(auf_welt, monkeypatch, capsys):
    w = auf_welt
    original = w.orca
    antwort = 'orca: {"error":"runtime_timeout","requestId":"kennung-unverkuerzt"}'
    def orca(*args):
        if args[:2] == ("worktree", "create"):
            raise ot.OrcaAusfall(antwort)
        return original(*args)
    monkeypatch.setattr(w, "orca", orca)
    assert ot.main(["auf", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert antwort in err
    wiederaufnahme_pruefen(err)
    assert not orca_calls(w, "agent", "launch")


def test_4029_w2_worker_und_fern_pfad_unveraendert(wiederholung_4029, request, monkeypatch):
    w = wiederholung_4029
    original = w.git
    def git(*args, **kwargs):
        if args == ("rev-parse", "--show-toplevel"):
            return SimpleNamespace(stdout=str(w.caller))
        return original(*args, **kwargs)
    monkeypatch.setattr(w, "git", git)
    assert ot.main(["auf", "2700", "--ohne-start", "--starter", "orca_session_id:mini"], naht=w) == 0
    assert not orca_calls(w, "worktree", "show") and not orca_calls(w, "worktree", "set")
    assert not [c for c in w.log if c[0] == "index-pruefen"]
    fern, spur = request.getfixturevalue("fern_3202")
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=fern) == 0
    assert not [c for c in fern.log if c[0] == "index-pruefen"]
    assert len([c for c in fern_calls_4029(spur) if c[:2] == ["worktree", "set"]]) == 1


def orca_calls(welt, *praefix):
    return [c[1:] for c in welt.log if c[0] == "orca" and c[1:1 + len(praefix)] == praefix]


def test_auf_reihenfolge_flags_starter_und_ergebniszeile(auf_welt, capsys):
    w = auf_welt
    assert ot.main(["auf", "2700"], naht=w) == 0
    # Reihenfolge: create < Auftrag + Starter-Zeile < Sitzungs-Pruefung < Marke < Board < launch
    # (Einwand 2: die Pruefung laeuft vor jedem Launch; Einwand 1 Runde 5: die Starter-Zeile liegt
    # zusammen mit Auftrag.md in Schritt (3), VOR Marke/Board)
    art = [c[0] if c[0] != "orca" else "orca:" + c[2] for c in w.log if c[0] != "orca" or c[2] in ("create", "launch")]
    assert art == ["ticket", "orca:create", "auftrag", "starter", "starter-ticket", "sitzungen", "marke", "board",
                   "orca:launch"]
    # E7.12-0: die Werkzeug-Pruefung ist der erste Orca-Aufruf, also vor jeder Aenderung.
    assert w.log[0] == ("orca", "agent", "installed")
    assert w.log.index(("orca", "agent", "installed")) < w.log.index(next(c for c in w.log if c[0] == "ticket"))
    create = orca_calls(w, "worktree", "create")[0]
    assert not {"--agent", "--prompt", "--activate"} & set(create)
    for flag, wert in (("--name", "2700"), ("--repo", "id:repo-1"), ("--branch", "ticket/2700-neuer-bau-test"),
                       ("--base-branch", "origin/main"), ("--issue", "2700"), ("--setup", "skip"),
                       ("--parent-worktree", "id:" + w.starter_wt)):
        assert create[create.index(flag) + 1] == wert
    ordner = w.basis_dir / "2700"
    launch = orca_calls(w, "agent", "launch")[0]
    assert launch[launch.index("--worktree") + 1] == f"path:{ordner}"
    assert launch[launch.index("--agent") + 1] == "claude" and launch[launch.index("--surface") + 1] == "chat"
    assert "ks-ticket.md" in launch[launch.index("--prompt") + 1]
    text = (ordner / "Auftrag.md").read_text(encoding="utf-8")
    assert "\nStarter: orca_session_id:sess-mini-1\n" in text and "Ticket-Sitzung:" in text
    out = capsys.readouterr()
    assert len(out.out.splitlines()) == 1 and "Zweig ticket/2700-neuer-bau-test" in out.out
    assert "Marke laeuft gesetzt · Sitzung gestartet (neu-1)" in out.out
    assert ohne_kontogrund(out.err) == ""


def test_auf_fasst_claude_json_und_vertrauen_nicht_an(auf_welt, monkeypatch, tmp_path):
    """Echte Pruefung (Einwand 7): der ganze `auf` laeuft, waehrend ein Vertrauens-Aufruf und
    jeder Datei-Zugriff auf `.claude.json` laut fehlschlagen wuerden; seit E7.11d importiert
    `ticket_sitzung` das Vertrauens-Modul nicht mehr."""
    import sys

    from scripts import ticket_sitzung
    assert not hasattr(ticket_sitzung, "claude_vertrauen")

    class _Falle:
        def __getattr__(self, name):
            raise AssertionError("ein Vertrauens-Aufruf darf nicht laufen")

    monkeypatch.setitem(sys.modules, "claude_vertrauen", _Falle())
    home = tmp_path / "home"
    home.mkdir()
    cfg = home / ".claude.json"
    cfg.write_text('{"x": 1}', encoding="utf-8")
    vorher = cfg.stat().st_mtime_ns
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("HOME", str(home))

    def verweigert_fuer(methode):
        original = getattr(Path, methode)

        def verweigert(self, *a, **k):
            if self.name == ".claude.json":
                raise AssertionError(".claude.json wurde angefasst")
            return original(self, *a, **k)

        return verweigert

    for methode in ("read_text", "write_text", "is_file"):
        monkeypatch.setattr(Path, methode, verweigert_fuer(methode))
    assert ot.main(["auf", "2700"], naht=auf_welt) == 0
    assert cfg.stat().st_mtime_ns == vorher and cfg.read_bytes() == b'{"x": 1}'


def test_auf_ohne_session_variable_bricht_vor_jedem_aufruf_ab(auf_welt, monkeypatch, capsys):
    monkeypatch.delenv("ORCA_AGENT_SESSION_ID")
    assert ot.main(["auf", "2700"], naht=auf_welt) == 1
    assert "ORCA_AGENT_SESSION_ID fehlt" in capsys.readouterr().err
    assert auf_welt.log == [] and auf_welt.calls == []


def test_auf_projekt_ohne_titel_bricht_vor_jedem_aufruf_ab(auf_welt, capsys):
    with pytest.raises(SystemExit) as exc:
        ot.main(["auf", "2700", "--projekt", "spiel"], naht=auf_welt)
    assert exc.value.code == 2
    assert "--projekt gehoert nur zu --titel" in capsys.readouterr().err
    assert auf_welt.log == [] and auf_welt.calls == [] and auf_welt.effects == []


@pytest.mark.parametrize("projekt", ["", "../spiel", "spiel/repo", "spiel repo", "-spiel"])
def test_auf_projekt_name_ungueltig_ohne_wirkung(auf_welt, capsys, projekt):
    with pytest.raises(SystemExit) as exc:
        ot.main(["auf", "--titel", "Spiel", "--projekt=" + projekt, "--eigenstaendig"], naht=auf_welt)
    assert exc.value.code == 2
    assert "keinen gueltigen Projekt-Namen" in capsys.readouterr().err
    assert auf_welt.log == [] and auf_welt.calls == [] and auf_welt.effects == []


def test_auf_ticket_sitzung_darf_nicht(auf_welt, capsys):
    (auf_welt.caller / "Auftrag.md").write_text("## Rolle\nTicket-Sitzung: Test\n", encoding="utf-8")
    assert ot.main(["auf", "2700"], naht=auf_welt) == 1
    assert "nur Manager oder Planer" in capsys.readouterr().err and auf_welt.log == []


def test_auf_projekt_orca_ausfall_vor_anlage_ohne_legacy_rueckfall(auf_welt, monkeypatch, capsys):
    auf_welt.projekt_name = "fremd"
    original = auf_welt.orca

    def ausfall(*args):
        if args == ("repo", "list"):
            raise ot.OrcaAusfall("Fremd-Repo-Liste nicht erreichbar")
        return original(*args)

    monkeypatch.setattr(auf_welt, "orca", ausfall)
    assert ot.main(["auf", "2700"], naht=auf_welt) == 1
    assert "Fremd-Repo-Liste nicht erreichbar" in capsys.readouterr().err
    assert orca_calls(auf_welt, "worktree", "create") == [] and not auf_welt.basis_dir.exists()


def test_auf_titel_repo_liste_unbrauchbar_nennt_nummer_und_kein_doppel_anlegen(auf_welt, monkeypatch, capsys):
    """Audit 2918db6ca856/146201867a05: `--titel` legt das Ticket an, bevor die Orca-Repo-Liste
    geprueft wird. Ist sie danach unbrauchbar, nennt die Meldung die angelegte Nummer und den
    Fortsetzungsbefehl; der Lauf legt kein zweites Ticket und keinen Ordner an."""
    w = auf_welt
    w.projekt_name = "fremd"
    original = w.orca

    def unbrauchbar(*args):
        if args == ("repo", "list"):
            return {"repos": "kaputt"}
        return original(*args)

    monkeypatch.setattr(w, "orca", unbrauchbar)
    assert ot.main(["auf", "--titel", "Spiel", "--projekt", "fremd", "--eigenstaendig"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Orca-Repo-Liste unlesbar" in err
    assert "Ticket #2701 angelegt" in err
    assert "python scripts/orca_ticket.py auf 2701" in err
    assert len([e for e in w.log if e[0] == "ticket"]) == 1   # genau eine Anlage, kein Doppel
    assert orca_calls(w, "worktree", "create") == []


def test_auf_orca_fehler_bricht_laut_ab_ohne_rueckfall(auf_welt, capsys):
    auf_welt.create_fehler = True
    assert ot.main(["auf", "2700"], naht=auf_welt) == 1
    assert "Orca kaputt" in capsys.readouterr().err
    assert not [c for c in auf_welt.log if c[0] in ("auftrag", "marke", "board")]
    assert orca_calls(auf_welt, "agent", "launch") == []


def test_auf_ok_ohne_result_bricht_benannt_ab_vor_jeder_wirkung(auf_welt, monkeypatch, capsys):
    """Einwand 2 (Audit 5b9f6030a67d): an der echten Huelle ist `ok:true` ohne `result` ein
    benannter Abbruch (kein KeyError); fuer `auf` bleibt es der Abbruch wie bisher - vor der
    ersten Wirkung, nichts ist geaendert. E7.12-0: die erste Orca-Abfrage ist `agent installed`."""
    w = auf_welt
    monkeypatch.setattr(w, "prozess", lambda argv, cwd, erlaubt=(0,): SimpleNamespace(
        returncode=0, stdout='{"id": "e1", "ok": true}', stderr=""), raising=False)
    monkeypatch.setattr(FakeAuf, "orca", ot.Naht.orca)   # echte Huelle, Fake-Naht bleibt
    assert ot.main(["auf", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "ABBRUCH: orca agent installed: ok:true, aber result fehlt; Orca-Antwort-Schema pruefen" in err
    assert not [e for e in w.log if e[0] in ("auftrag", "starter", "marke", "board")]
    assert orca_calls(w, "worktree", "create") == [] and orca_calls(w, "agent", "launch") == []


def test_ende_ok_ohne_result_bricht_benannt_ab_vor_jeder_wirkung(welt, monkeypatch, capsys):
    """Einwand 2 (Audit 5b9f6030a67d): fuer `ende` bleibt `ok:true` ohne `result` ein Abbruch -
    vor jeder Wirkung (Schliessen/Loeschen), nichts ist veraendert."""
    monkeypatch.setattr(welt, "prozess", lambda argv, cwd, erlaubt=(0,): SimpleNamespace(
        returncode=0, stdout='{"id": "e1", "ok": true}', stderr=""), raising=False)
    monkeypatch.setattr(Fake, "orca", ot.Naht.orca)      # echte Huelle, Fake-Naht bleibt
    assert run(welt, "--hans-wort", "schliessen") == 1
    err = capsys.readouterr().err
    assert "ABBRUCH: orca repo list: ok:true, aber result fehlt; Orca-Antwort-Schema pruefen" in err
    assert welt.effects == [] and welt.state == "OPEN" and welt.target.is_dir()


def test_auf_launch_fehler_start_zustand_unklar_und_wiederholbar(auf_welt, capsys):
    """Einwand 2: nach einem Launch-Aufruf ist der Zustand unklar; die Starter-Zeile bleibt stehen
    (eine unlesbare oder ok:false-Antwort kann eine gestartete Sitzung meinen), und die
    Wiederholung prueft selbst auf laufende Sitzung, statt blind doppelt zu starten."""
    w = auf_welt
    w.launch_fehler = True
    assert ot.main(["auf", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Start-Zustand unklar: Start abgelehnt" in err
    assert "Wiederholung prueft selbst auf laufende Sitzung" in err and "orca_ticket.py auf 2700" in err
    assert "Starter: orca_session_id:sess-mini-1" in (w.basis_dir / "2700" / "Auftrag.md").read_text(encoding="utf-8")
    w.launch_fehler = False
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert len(orca_calls(w, "worktree", "create")) == 1  # nicht doppelt angelegt
    assert len(orca_calls(w, "agent", "launch")) == 2
    assert "Sitzung gestartet (neu-1)" in capsys.readouterr().out


def test_auf_laufende_sitzung_startet_nicht_nochmal(auf_welt, capsys):
    """Einwand 2: maessgeblich ist die Sitzungs-Pruefung in Orca, nicht die `Starter:`-Zeile."""
    w = auf_welt
    assert ot.main(["auf", "2700"], naht=w) == 0
    capsys.readouterr()
    w.laufende = [{"orcaSessionId": "kind-1", "state": "working"}]
    assert ot.main(["auf", "2700"], naht=w) == 0
    out = capsys.readouterr().out
    assert "Sitzung kind-1 ist erreichbar (working); nichts gestartet" in out
    assert "orca orchestration send" in out
    assert len(orca_calls(w, "agent", "launch")) == 1
    assert len(orca_calls(w, "worktree", "create")) == 1


def test_auf_prueft_sitzung_nach_abgleich_erneut(auf_welt, capsys):
    """RED: Eine waehrend des Treue-Abgleichs entstandene Sitzung fuehrt zu einem zweiten Start."""
    w = auf_welt

    def abgleich(nr, body):
        w.laufende = [{"orcaSessionId": "zwischen-1", "state": "working"}]
        return [], ""

    w.treue_abgleich = abgleich
    assert ot.main(["auf", "2700"], naht=w) == 0
    out = capsys.readouterr().out
    assert "Sitzung zwischen-1 ist erreichbar (working); nichts gestartet" in out
    assert "orca orchestration send" in out
    assert orca_calls(w, "agent", "launch") == []
    # Fern-Anlage: derselbe Fund muss als Beleg samt Rolle beim Koordinator ankommen.
    w.laufende = []
    assert ot.main(["auf", "2700", "--rolle", "planer", "--ohne-start",
                    "--starter", "orca_session_id:probe"], naht=w) == 1
    zeile = [z for z in capsys.readouterr().out.splitlines() if z.startswith("KS_AUF_ERREICHBAR ")]
    beleg = json.loads(zeile[0].split(" ", 1)[1])
    assert "zwischen-1" in beleg["sitzungen"] and beleg["rolle"] == "planer"


def test_auf_done_mit_offenem_chat_ist_erreichbar(auf_welt, capsys):
    """Einwand 1: `done` heisst nicht "nie wieder" - eine fertige Sitzung mit offenem Chat nimmt
    Nachrichten an (M14) und darf deshalb nicht zu einem zweiten Start fuehren."""
    w = auf_welt
    assert ot.main(["auf", "2700"], naht=w) == 0
    capsys.readouterr()
    w.laufende = [{"orcaSessionId": "alt-1", "state": "done"}]
    w.offen = {"alt-1": True}
    assert ot.main(["auf", "2700"], naht=w) == 0
    out = capsys.readouterr().out
    assert "Sitzung alt-1 ist erreichbar (done); nichts gestartet" in out
    assert len(orca_calls(w, "agent", "launch")) == 1


def test_auf_done_mit_geschlossenem_chat_startet_wieder(auf_welt, capsys):
    """Einwand 1: nur eine beendete UND nicht mehr erreichbare Sitzung (geschlossener Chat, M15)
    laesst den Ordner wieder starten - sonst waere er fuer immer gesperrt."""
    w = auf_welt
    assert ot.main(["auf", "2700"], naht=w) == 0
    capsys.readouterr()
    w.laufende = [{"orcaSessionId": "alt-1", "state": "done"}]
    w.offen = {"alt-1": False}
    assert ot.main(["auf", "2700"], naht=w) == 0
    out = capsys.readouterr().out
    assert "Sitzung gestartet (neu-1)" in out
    assert "alte Sitzung alt-1 (done) beendet und geschlossen" in out
    assert len(orca_calls(w, "agent", "launch")) == 2


@pytest.mark.parametrize("sitzung", [
    {"orcaSessionId": "k-1", "state": "done"},
    {"state": "done"},
    {"orcaSessionId": "k-1", "state": "blocked"},
    {"orcaSessionId": "k-1", "state": "waiting"},
])
def test_auf_grenzfaelle_ohne_id_oder_erreichbarer_zustand(auf_welt, capsys, sitzung):
    """Einwand 1: fehlt die Id, ist der Chat-Zustand nicht pruefbar -> erreichbar (nie doppelt
    starten) mit Grund; blocked/waiting heissen "Zug laeuft noch" und sind erreichbar."""
    w = auf_welt
    assert ot.main(["auf", "2700"], naht=w) == 0
    capsys.readouterr()
    w.laufende = [sitzung]
    assert ot.main(["auf", "2700"], naht=w) == 0
    out = capsys.readouterr().out
    if "orcaSessionId" not in sitzung:
        assert "Sitzung ohne Id ist erreichbar (done; Chat-Zustand nicht prüfbar)" in out
    else:
        assert f"ist erreichbar ({sitzung['state']})" in out
    assert len(orca_calls(w, "agent", "launch")) == 1


def test_auf_unbekannter_sitzungszustand_bricht_vor_launch_ab(auf_welt, capsys):
    """Einwand 1: ein Zustand ausserhalb der belegten vier ist ein Schema-Fehler - kein
    geratener Start."""
    w = auf_welt
    assert ot.main(["auf", "2700"], naht=w) == 0
    capsys.readouterr()
    w.laufende = [{"orcaSessionId": "k-1", "state": "schlafend"}]
    assert ot.main(["auf", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "unbekannter Zustand 'schlafend'" in err and "Sitzung nicht gestartet" in err
    assert len(orca_calls(w, "agent", "launch")) == 1


def test_auf_sitzungspruefung_gescheitert_bricht_vor_launch_ab(auf_welt, capsys):
    """Einwand 2: die Lese-Pruefung ist Voraussetzung - scheitert sie, gibt es kein Raten."""
    w = auf_welt
    w.list_fehler = True
    assert ot.main(["auf", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Orca-Sitzungsliste" in err and "Sitzung nicht gestartet" in err
    assert orca_calls(w, "agent", "launch") == []
    assert not any(c[0] == "marke" for c in w.log)


def test_auf_auftrag_pruefung_gescheitert_meldet_zwischenstand(auf_welt, capsys):
    """Einwand 2 (Runde 3): scheitert schon die Pruefung von `Auftrag.md`, bevor `stand` je
    gesetzt wurde, nennt die Fehlerbehandlung den echten Zwischenstand statt mit einem
    `UnboundLocalError` abzubrechen (frueher: `stand` erst im try zugewiesen)."""
    w = auf_welt
    assert ot.main(["auf", "2700"], naht=w) == 0   # Ordner mit Auftrag.md anlegen
    capsys.readouterr()
    w.log.clear()

    def kaputt(ordner, nr):
        raise OSError("Auftrag.md nicht lesbar")

    w.auftrag_offen = kaputt
    assert ot.main(["auf", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Auftrag.md nicht lesbar" in err
    assert ("Zwischenstand: Ordner stand schon, Auftrag.md unklar (Prüfung oder Schreiben nicht "
            "abgeschlossen), Sitzung nicht gestartet") in err
    assert orca_calls(w, "agent", "launch") == []
    assert not any(c[0] in ("marke", "board") for c in w.log)


def test_auf_auftrag_schreiben_gescheitert_meldet_zwischenstand(auf_welt, capsys):
    """Einwand 2 (Runde 3), zweiter Zweig: auch ein Fehler im Schreiben von `Auftrag.md` meldet
    den Zwischenstand (kein ungefangener Fehler), und die Sitzung startet nicht."""
    w = auf_welt

    def kaputt(ordner, issue, rolle):
        raise OSError("Auftrag.md nicht schreibbar")

    w.auftrag_schreiben = kaputt
    assert ot.main(["auf", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Auftrag.md nicht schreibbar" in err
    assert "Zwischenstand: Ordner angelegt, Auftrag.md unklar" in err
    assert orca_calls(w, "agent", "launch") == []



def test_auf_unlesbarer_sitzungszustand_bricht_vor_launch_ab(auf_welt, capsys):
    """Einwand 3 (Runde 3), echter Start: meldet `orca agent show` keinen lesbaren Ort (`places`
    null/kein Array), bricht der Start vor dem Launch ab statt den Ordner als geschlossen zu
    lesen und doppelt zu starten."""
    w = auf_welt
    assert ot.main(["auf", "2700"], naht=w) == 0
    capsys.readouterr()
    w.laufende = [{"orcaSessionId": "alt-1", "state": "done"}]

    def unlesbar(sitzung):
        raise ot.Abbruch(f"Orca-Sitzung {sitzung}: Sitzungszustand nicht lesbar")

    w.sitzung_offen = unlesbar
    assert ot.main(["auf", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Sitzungszustand nicht lesbar" in err and "Sitzung nicht gestartet" in err
    assert len(orca_calls(w, "agent", "launch")) == 1


@pytest.mark.parametrize("phase", ["edit", "labels", "state", "closed", "closed_read"])
def test_T_E2_20_auf_nach_setzen_nur_gegenlesung_warnt(auf_welt, monkeypatch, capsys, phase):
    """Echter auf-/Naht-Setzpfad: Edit-Fehler stoppt, reine Nachlese-Fehler nicht."""
    import ticket_sitzung as ts
    w = auf_welt
    gesetzt = []

    def gh(*args):
        if args[1] == "edit":
            if phase == "edit":
                raise ot.Abbruch("Probe Setzen")
            gesetzt.append(args)
            return ""
        assert args[1] == "view"
        abgenommen = any("--remove-label" in a for a in gesetzt)
        if args[-1] == phase or (phase == "closed_read" and abgenommen):
            raise ot.Abbruch("Probe Gegenlesung")
        return json.dumps({"labels": [] if abgenommen else [{"name": "laeuft"}]}
                          if args[-1] == "labels" else
                          {"state": "CLOSED" if phase.startswith("closed") else "OPEN"})

    n = object.__new__(ot.Naht)
    n.legacy = ts
    n.tafel = SimpleNamespace(_gh=None)
    monkeypatch.setattr(n, "gh", gh)
    monkeypatch.setattr(w, "marke_setzen", n.marke_setzen)
    rc = ot.main(["auf", "2700"], naht=w)
    ausgabe = capsys.readouterr()
    if phase == "edit":
        assert rc == 1 and not gesetzt
        assert not orca_calls(w, "agent", "launch")
        assert "Marke laeuft nicht gesetzt" in ausgabe.err
    elif phase.startswith("closed"):
        assert rc == 1 and gesetzt
        assert not orca_calls(w, "agent", "launch")
        assert "geschlossen" in ausgabe.err
    else:
        assert rc == 0 and gesetzt
        assert len(orca_calls(w, "agent", "launch")) == 1
        assert "WARNUNG" in ausgabe.err and "Gegenlesung" in ausgabe.err


def test_auf_marke_fehler_bricht_vor_launch_ab_und_ist_wiederholbar(auf_welt, capsys):
    """Einwand 1: die Marke ist Voraussetzung fuer den Launch - scheitert sie, bricht der Lauf
    vorher ab (Zwischenstand, wiederholbar); die Ergebnis-Zeile behauptet nichts Falsches."""
    w = auf_welt
    w.marke_fehler = True
    assert ot.main(["auf", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Marke laeuft nicht gesetzt: gh kaputt" in err
    assert ("Zwischenstand: Ordner angelegt, Auftrag.md geschrieben, Starter-Zeile gesetzt, "
            "Sitzung nicht gestartet") in err
    # Einwand 1 (Runde 5): die Starter-Zeile liegt in Schritt (3) - die Marke scheitert erst,
    # wenn Auftrag.md sie bereits traegt.
    assert "Starter: orca_session_id:sess-mini-1" in (w.basis_dir / "2700" / "Auftrag.md").read_text(encoding="utf-8")
    assert orca_calls(w, "agent", "launch") == []
    w.marke_fehler = False
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert len(orca_calls(w, "worktree", "create")) == 1  # wiederholbar, nicht doppelt angelegt
    assert "Sitzung gestartet" in capsys.readouterr().out


def test_auf_wiederholung_setzt_starter_zeile_aktuell_und_einmal(auf_welt, capsys):
    """Einwand 1 (Runde 5): bei vorhandenem Auftrag setzt die Wiederholung die Starter-Zeile auf
    die aktuelle ORCA_AGENT_SESSION_ID - genau eine Zeile, nicht doppelt; eine alte Zeile eines
    frueheren Laufs wird ersetzt."""
    w = auf_welt
    assert ot.main(["auf", "2700"], naht=w) == 0
    capsys.readouterr()
    datei = w.basis_dir / "2700" / "Auftrag.md"
    text_alt = datei.read_text(encoding="utf-8")
    datei.write_text(text_alt.replace("Starter: orca_session_id:sess-mini-1",
                                      "Starter: orca_session_id:alter-lauf-99"), encoding="utf-8")
    assert ot.main(["auf", "2700"], naht=w) == 0
    danach = datei.read_text(encoding="utf-8")
    starter_zeilen = [z for z in danach.splitlines() if z.startswith("Starter: orca_session_id:")]
    assert starter_zeilen == ["Starter: orca_session_id:sess-mini-1"]
    assert danach.splitlines()[-2:] == ["Starter: orca_session_id:sess-mini-1", "Starter-Ticket: #872"]
    assert danach.count("Starter-Ticket:") == 1
    assert "alter-lauf-99" not in danach
    assert len(orca_calls(w, "agent", "launch")) == 2


def test_auf_board_fehler_ist_nur_warnung(auf_welt, capsys):
    """Einwand 1: ein Board-Abgleich-Fehler bricht nicht ab (wie Legacy) und steht laut in der Zeile."""
    w = auf_welt
    w.board_fehler = True
    assert ot.main(["auf", "2700"], naht=w) == 0
    out = capsys.readouterr()
    assert "WARNUNG: Board-Abgleich: Board offline" in out.out and "Sitzung gestartet (neu-1)" in out.out


def test_auf_schreibt_planer_zeile(auf_welt, capsys):
    """E1e: Alt-Wert entfernt (Gegentest T4); neue Dateien und Rollen-Wechsel schreiben Planer/Manager."""
    w = auf_welt
    assert ot.main(["auf", "2700", "--rolle", "planer"], naht=w) == 0
    datei = w.basis_dir / "2700" / "Auftrag.md"
    text = datei.read_text(encoding="utf-8")
    assert "## Rolle\nPlaner: Du führst dieses Ticket als Delegator" in text
    assert "## Rolle\nMini:" not in text
    # Bestandsdatei: auch der alte Anfang muss beim Rollen-Wechsel ersetzt werden.
    datei.write_text(text.replace("Planer:", "Mini:"), encoding="utf-8")
    assert ot.main(["auf", "2700", "--rolle", "manager"], naht=w) == 0
    assert "## Rolle\nManager:" in datei.read_text(encoding="utf-8")
    assert ot.main(["auf", "2700", "--rolle", "planer"], naht=w) == 0
    assert "## Rolle\nPlaner:" in datei.read_text(encoding="utf-8")
    assert "Rolle gesetzt, Auftrag.md blieb sonst unverändert" in capsys.readouterr().out


def test_auf_vorhandener_ordner_rolle_laeuft_schon_meldet_ohne_start(auf_welt, capsys):
    """Einwand 3: Bestandsordner mit voller Auftragsdatei - `--rolle` ersetzt NUR den Rollen-Abschnitt;
    laeuft schon eine Sitzung, meldet es das und startet nicht nochmal."""
    w = auf_welt
    assert ot.main(["auf", "2700", "--rolle", "planer"], naht=w) == 0
    capsys.readouterr()
    w.laufende = [{"orcaSessionId": "kind-1", "state": "working"}]
    datei = w.basis_dir / "2700" / "Auftrag.md"
    vorher = datei.read_text(encoding="utf-8")
    assert ot.main(["auf", "2700", "--rolle", "manager"], naht=w) == 0
    out = capsys.readouterr().out
    assert "Rolle gesetzt, Auftrag.md blieb sonst unverändert" in out
    assert "Sitzung kind-1 ist erreichbar (working); nichts gestartet" in out
    danach = datei.read_text(encoding="utf-8")
    unterschiede = [i for i, (a, b) in enumerate(zip(vorher.splitlines(), danach.splitlines())) if a != b]
    assert len(vorher.splitlines()) == len(danach.splitlines()) and len(unterschiede) == 1
    zeile = unterschiede[0]
    assert "Manager:" in danach.splitlines()[zeile] and "Planer:" not in danach.splitlines()[zeile]
    assert len(orca_calls(w, "agent", "launch")) == 1
    assert not any(c[0] == "marke" for c in w.log[-2:])


def test_auf_vorhandener_ordner_rolle_gesetzt_und_startet_ohne_laufende(auf_welt, capsys):
    """Einwand 3: keine laufende Sitzung - derselbe Aufruf setzt nur die Rolle und startet."""
    w = auf_welt
    assert ot.main(["auf", "2700"], naht=w) == 0
    capsys.readouterr()
    datei = w.basis_dir / "2700" / "Auftrag.md"
    vorher = datei.read_text(encoding="utf-8")
    assert ot.main(["auf", "2700", "--rolle", "planer"], naht=w) == 0
    out = capsys.readouterr().out
    assert "Rolle gesetzt, Auftrag.md blieb sonst unverändert" in out and "Sitzung gestartet (neu-1)" in out
    danach = datei.read_text(encoding="utf-8")
    unterschiede = [i for i, (a, b) in enumerate(zip(vorher.splitlines(), danach.splitlines())) if a != b]
    assert len(vorher.splitlines()) == len(danach.splitlines()) and len(unterschiede) == 1
    zeile = unterschiede[0]
    assert "Planer:" in danach.splitlines()[zeile] and "Ticket-Sitzung:" not in danach.splitlines()[zeile]
    assert danach.splitlines()[-2:] == ["Starter: orca_session_id:sess-mini-1", "Starter-Ticket: #872"]
    assert len(orca_calls(w, "agent", "launch")) == 2
    assert len(orca_calls(w, "worktree", "create")) == 1


# Parameter-IDs fest und ortsneutral (W-KSBAU-2): kein Werkstatt-Pfad im ID-Namen; Faelle unveraendert.
@pytest.mark.parametrize("laeuft_schon", [False, True])
@pytest.mark.parametrize("fall, grund", [
    pytest.param("kein-ticket-ordner", "ist kein Ticket-Ordner (X:/anderswo)",
                 id="kein-ticket-ordner"),
    ("unbekannte-sitzung", "fuehrt die startende Sitzung sess-mini-1 nicht"),
])
def test_auf_ohne_bestimmbare_starter_nummer_warnt_entfernt_alte_zeile_und_startet(
        auf_welt, capsys, fall, grund, laeuft_schon):
    """E7.11k: Bestandsordner ohne `--titel` - keine Nummer heisst keine Zeile, eine alte geht weg,
    WARNUNG in der Ergebniszeile (auch ohne Launch), kein neuer Abbruch."""
    w = auf_welt
    assert ot.main(["auf", "2700"], naht=w) == 0
    capsys.readouterr()
    datei = w.basis_dir / "2700" / "Auftrag.md"
    assert "Starter-Ticket: #872\n" in datei.read_text(encoding="utf-8")
    if fall == "unbekannte-sitzung":
        w.starter_agenten = []
    else:
        wt = "repo-uuid::X:/anderswo"
        w.starter_agenten = [{"orcaSessionId": "sess-mini-1", "worktreeId": wt}]
        w.starter_eintraege = [{"id": wt, "path": "X:/anderswo", "branch": "refs/heads/x"}]
    if laeuft_schon:
        w.laufende = [{"orcaSessionId": "kind-1", "state": "working"}]
    assert ot.main(["auf", "2700"], naht=w) == 0
    out = capsys.readouterr().out
    text = datei.read_text(encoding="utf-8")
    assert "Starter-Ticket:" not in text and text.splitlines()[-1] == "Starter: orca_session_id:sess-mini-1"
    assert "WARNUNG: Starter-Ticket nicht eingetragen: " in out and grund in out
    assert ("nichts gestartet" if laeuft_schon else "Sitzung gestartet (neu-1)") in out


def test_starter_nummer_liest_orcas_pfad_schreibweise():
    """Selektor-Form aus `e7_10_f9_pull_probe.json`: Vorwaerts-Schraegstriche, Gross/Klein wie Orca."""
    from scripts import set_schalter, wurzeln
    # Pannenhilfe #5280: `DEFAULT_MAIN_ROOT` ist nicht env-abhaengig, `TICKET_DACH` folgt `KS_SYSTEM_ORT` (auf dem
    # Rechner dauerhaft gesetzt); der Test prueft nur das Lesen der Orca-Schreibweise, daher der Ort aus derselben
    # Quelle wie das Dach (`hauptordner_ort()`). Aussage unveraendert.
    pfad = wurzeln.hauptordner_ort().replace("\\", "/") + ".worktrees/2388"
    assert ot.starter_nummer("id:2b6b55b1::" + pfad) == ("2388", None)
    assert ot.starter_nummer("id:2b6b55b1::" + set_schalter.TICKET_DACH + "mini")[0] is None


# Betroffene Stellen und Abhaengigkeiten (#4610): praxis_freigabe -> _leer_fall /
# _papier_seite_pruefen -> beenden/ohne_ordner_beenden; starten/fern_starten ->
# sitzung_starten -> sitzung_vorbereiten. Prozess-Naht: Git/gh/Orca.
# Andere Produktionsdateien, Regeln, Konfiguration und externe Schreiber: leer.
def _ort_ausweg_pruefen(text, nr, monkeypatch, *, rechner=None):
    """Die gedruckten Befehle durch den echten Parser, ohne ihre Wirkungen."""
    import argparse
    import shlex
    fern = f" --rechner {rechner}" if rechner else ""
    ruhen = f'python scripts/orca_ticket.py ruhen --ticket {nr} --hans-wort "<Hans\' Wort>"{fern}'
    auf = f"python scripts/orca_ticket.py auf {nr}{fern}"
    assert f"`{ruhen}` und dann `{auf}`" in text
    assert "Stand-Notiz am Ticket" in text
    assert "Workspaces-Ordner in Orca" in text and "nestWorkspaces (aus)" in text
    assert "KS_TICKET_WORKTREES/KS_SYSTEM_ORT" in text
    original = argparse.ArgumentParser.parse_args

    class Gelesen(Exception):
        pass

    def lesen(parser, *a, **kw):
        daten = original(parser, *a, **kw)
        raise Gelesen(daten)

    with monkeypatch.context() as m:
        m.setattr(argparse.ArgumentParser, "parse_args", lesen)
        for befehl in (ruhen, auf):
            with pytest.raises(Gelesen) as exc:
                ot.main(shlex.split(befehl)[2:])
            daten = exc.value.args[0]
            assert daten.rechner == rechner
            if befehl == ruhen:
                assert str(daten.ticket) == str(nr) and daten.hans_wort == "<Hans' Wort>"
            else:
                assert str(daten.nr) == str(nr)


def _ohne_landung_welt(tmp_path, monkeypatch):
    """Vorhandene Ende-Naht wiederverwenden; nur neue Git-Lesungen ergaenzen."""
    from test_wksbau6_b7_u3 import _FakeTor
    w = _FakeTor(tmp_path, monkeypatch)
    w.code_prs = w.papier_prs = []
    w.praxis = [{"body": "PRAXIS-LAUF GRUEN commit=" + "a" * 40
                 + " datum=2026-12-06 art=papier", "createdAt": "2026-12-06T00:00:00Z"}]
    w.neu_fehler = None
    original = w.git

    def git(*args, **kw):
        cwd = Path(kw.get("cwd", ot.ROOT))
        if args[:2] == ("rev-list", "--count"):
            w.protokoll_git.append((args, dict(kw)))
            if w.neu_fehler == "unlesbar":
                return SimpleNamespace(stdout="unlesbar", returncode=0)
            vor = (w.neu_fehler == "code-commit" and cwd == w.target
                   or w.neu_fehler == "papier-commit" and cwd == w.papier)
            return SimpleNamespace(stdout="1" if vor else "0", returncode=0)
        if args == ("status", "--porcelain", "--untracked-files=all") and cwd in (w.target, w.klon):
            # #5826 E1 R2: vorhandene Marken werden auch ordnerlos geprueft;
            # die Naht kennt deshalb den sauberen gemeinsamen Klon ebenfalls.
            w.protokoll_git.append((args, dict(kw)))
            return SimpleNamespace(stdout="?? neu.txt" if w.neu_fehler == "schmutzig" else "", returncode=0)
        return original(*args, **kw)

    monkeypatch.setattr(w, "git", git)
    original_gh = w.gh

    def gh(*args):
        if args[:2] == ("issue", "view") and "labels" in args:
            return json.dumps({"labels": [{"name": m} for m in w.marken]})
        return original_gh(*args)

    monkeypatch.setattr(w, "gh", gh)
    return w


def test_ende_ks_bau_ohne_landung_schliesst_mit_gruener_marke_am_stehenden_ordner(tmp_path, monkeypatch, capsys):
    """T7-106 | P-B'7m / M17: echte Ende-Kette, keine Landung in beiden Repos."""
    w = _ohne_landung_welt(tmp_path, monkeypatch)
    frei, grund = ot.praxis_freigabe(w, "2118", code=ot.code_seite(w, w.target))
    assert frei and "auf keiner Seite etwas gelandet oder begonnen" in grund
    assert ot.main(["ende", "--ticket", "2118", "--hans-wort", "ja"], naht=w) == 0
    assert w.state == "CLOSED"
    assert any(e[:3] == ("gh", "issue", "close") for e in w.effects)
    for cwd in (w.target, w.papier):
        assert any(a == ("rev-list", "--count", "origin/main..HEAD") and k.get("cwd") == cwd
                   for a, k in w.protokoll_git)


def test_ende_ks_bau_ohne_landung_schliesst_ohne_ordner_trotz_gruener_marke(tmp_path, monkeypatch, capsys):
    """T7-107 | P-B'7m / M17: #4324 auch nach gruenem Papier-Lauf."""
    w = _ohne_landung_welt(tmp_path, monkeypatch)
    # Eigene leere Test-Ordner nur verschieben, nicht loeschen: der reale Ordner-Test bleibt echt.
    w.target.rename(tmp_path / "unbeteiligter-code-ordner")
    w.papier.rename(tmp_path / "unbeteiligter-papier-ordner")
    w.p_reg = w.p_branch = w.klon_wt = w.entry = w.branch = False
    w.zweig_im_ordner = False
    w.marken = ["projekt:ks-bau"]
    assert ot.main(["ende", "--ticket", "2118", "--hans-wort", "ja"], naht=w) == 0
    assert w.state == "CLOSED"
    assert any(e[:3] == ("gh", "issue", "close") for e in w.effects)
    assert "auf keiner Seite etwas gelandet oder begonnen" in capsys.readouterr().out


@pytest.mark.parametrize("fall", ["code-commit", "papier-commit", "schmutzig", "origin-zweig", "rot", "unlesbar"])
def test_ende_ks_bau_ohne_landung_bleibt_zu_bei_ungelandeter_arbeit_oder_roter_marke(tmp_path, monkeypatch, capsys, fall):
    """T7-108 | P-B'7m / M17: freies Tor als Kontrolle, danach jeder Gegenbeleg sperrt."""
    w = _ohne_landung_welt(tmp_path, monkeypatch)
    # Belegt Erreichbarkeit von Gruen; ein Dauer-Rot-Tor darf den Negativtest nicht erfuellen.
    assert ot.praxis_freigabe(w, "2118", code=ot.code_seite(w, w.target))[0]
    w.neu_fehler = fall
    if fall == "origin-zweig":
        w.fern_sha = "d" * 40
    elif fall == "rot":
        w.praxis.append({"body": w.praxis[0]["body"].replace("GRUEN", "ROT"),
                         "createdAt": "2026-12-07T00:00:00Z"})
    frei, grund = ot.praxis_freigabe(w, "2118", code=ot.code_seite(w, w.target))
    # V7: #5826 E1, Hans 2026-12-29: nur die rote Marke meldet und gibt frei.
    assert frei is (fall == "rot") and "Praxis-Lauf" in grund
    if fall == "rot":
        assert "Hinweis" in grund
        assert ot.main(["ende", "--ticket", "2118", "--hans-wort", "ja"], naht=w) == 0
        assert w.state == "CLOSED" and not w.target.exists() and not w.papier.exists()
        return
    if fall == "unlesbar":
        # V7 #5826 W13-D4: unlesbare Git-Antwort ist Ausfall, kein lesbarer Fund;
        # nur Schliessen mit belegtem Vermerk, niemals Raeumen, wird freigegeben.
        assert ot.main(["ende", "--ticket", "2118", "--hans-wort", "ja"], naht=w) == 0
        assert w.state == "CLOSED" and w.target.exists() and w.papier.exists()
        assert any("<!-- ks-praxis-ausfall #2118 " in k["body"] for k in w.praxis)
        assert w.branch and w.entry and w.p_reg and w.p_branch
        assert not any(e[:3] == ("orca", "worktree", "rm") or e[:3] == ("git", "branch", "-D") for e in w.effects)
        return
    assert ot.main(["ende", "--ticket", "2118", "--hans-wort", "ja"], naht=w) == 1
    assert w.state == "OPEN" and w.effects == []


def test_auf_fern_alt_ordner_am_falschen_ort_startet(welt_5327, tmp_path, monkeypatch, capsys):
    """T7-109 | Audit -2: vorhandener Alt-Ordner bleibt auch beim Worker nutzbar."""
    w = welt_5327
    falsch = tmp_path / "anderswo" / "2700"
    falsch.mkdir(parents=True)
    w.ziele.append((falsch, "ticket/2700-neuer-bau-test"))
    # Vollstaendiger Alt-Auftrag unterscheidet Bestand von einem abgelehnten Startrest.
    w.auftrag_schreiben(falsch, w.issue, "ticket")
    assert not w.auftrag_offen(falsch, "2700")
    original = w.git

    def git(*args, **kw):
        if args == ("rev-parse", "--show-toplevel"):
            return SimpleNamespace(stdout=str(w.caller), returncode=0)
        return original(*args, **kw)

    monkeypatch.setattr(w, "git", git)
    assert ot.main(["auf", "2700", "--starter", "orca_session_id:mini-fern", "--ohne-start"], naht=w) == 0
    cap = capsys.readouterr()
    assert "WARNUNG M5" in cap.err
    assert f"Ticket-Ordner: {falsch.resolve()}" in cap.out
    assert "KS_AUF_ORT_FALSCH" not in cap.out
    assert (falsch / "Auftrag.md").is_file()
    assert ("marke", "2700") in w.log
    assert orca_calls(w, "agent", "launch") == []  # der Koordinator startet, nicht der Worker


def test_auf_falscher_ort_abgelehnter_start_schreibt_nichts(tmp_path, monkeypatch, capsys):
    """T7-110 | Audit -3: M5 nach Sitzungslesung, vor Papier/Auftrag/Marke/Board."""
    w = FakeB2Auf(tmp_path, monkeypatch)
    monkeypatch.setenv("KS_TICKET_WEG", "ks-bau")
    falsch = tmp_path / "anderswo" / "2700"
    w.create_ort = falsch
    assert ot.main(["auf", "2700"], naht=w) == 1
    assert "Sitzung nicht gestartet" in capsys.readouterr().err
    assert any(c[0] == "sitzungen" for c in w.log)
    assert not (falsch / "Auftrag.md").exists()
    assert w.kinder == {} and w.unterlaeufe == []
    assert not any(c[0] in ("auftrag", "starter", "starter-ticket", "marke", "board", "anlage") for c in w.log)
    assert orca_calls(w, "agent", "launch") == []


def test_auf_falscher_ort_gesichertes_papier_schreibt_nichts(tmp_path, monkeypatch, capsys):
    """T7-111 | ec8a0c067bba deepseek: Papier-Wiederaufnahme erst nach M5."""
    w = FakeB2Auf(tmp_path, monkeypatch)
    monkeypatch.setenv("KS_TICKET_WEG", "ks-bau")
    falsch = tmp_path / "anderswo" / "2700"
    w.create_ort = falsch
    papier = w.papier_soll("2700")
    monkeypatch.setattr(ot, "_papier_gesichert_suchen", lambda *a, **k: (w.zweig, "papier-kopf"))
    original_git = w.git
    schreibungen = []

    def git(*args, **kw):
        if args[:2] == ("worktree", "add"):
            schreibungen.append(args)
            papier.mkdir(parents=True)
            return SimpleNamespace(stdout="", returncode=0)
        if args == ("rev-parse", "HEAD") and Path(kw["cwd"]) == papier:
            return SimpleNamespace(stdout="papier-kopf", returncode=0)
        return original_git(*args, **kw)

    monkeypatch.setattr(w, "git", git)
    assert ot.main(["auf", "2700"], naht=w) == 1
    assert "Code-Ordner liegt am falschen Ort" in capsys.readouterr().err
    assert schreibungen == [] and not papier.exists()
    assert any(c[0] == "sitzungen" for c in w.log)
    assert not (falsch / "Auftrag.md").exists()
    assert not any(c[0] in ("auftrag", "starter", "marke", "board", "anlage") for c in w.log)
    assert orca_calls(w, "agent", "launch") == []
    # Auch ein gesicherter Papier-Zweig darf bei erreichbarer Sitzung nichts anlegen.
    w.laufende = [{"orcaSessionId": "alt-1", "state": "working"}]
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert "erreichbar" in capsys.readouterr().out
    assert schreibungen == [] and not papier.exists()


def test_auf_falscher_ort_alt_wiederholen_bleibt_gesperrt(tmp_path, monkeypatch, capsys):
    """T7-112 | ec8a0c067bba Fund 1: Alt-Rest ist kein vollstaendiges Alt-Ticket."""
    w = FakeAuf(tmp_path, monkeypatch)
    falsch = tmp_path / "anderswo" / "2700"
    w.create_ort = falsch
    codes, meldungen = [], []
    for _ in range(2):
        codes.append(ot.main(["auf", "2700"], naht=w))
        meldungen.append(capsys.readouterr().err)
    assert codes == [1, 1]
    assert all("Code-Ordner liegt am falschen Ort" in m and "Wiederholen:" not in m for m in meldungen)
    assert len(orca_calls(w, "worktree", "create")) == 1
    assert not (falsch / "Auftrag.md").exists()
    assert not any(c[0] in ("auftrag", "starter", "marke", "board") for c in w.log)
    assert orca_calls(w, "agent", "launch") == []
    # Ein bloss vorhandener, aber unvollstaendiger Auftrag reicht ebenfalls nicht.
    (falsch / "Auftrag.md").write_text("# Unvollstaendig\n", encoding="utf-8")
    assert ot.main(["auf", "2700"], naht=w) == 1
    assert "Wiederholen:" not in capsys.readouterr().err
    assert (falsch / "Auftrag.md").read_text(encoding="utf-8") == "# Unvollstaendig\n"
    assert orca_calls(w, "agent", "launch") == []


@pytest.mark.parametrize("fern", [False, True], ids=["lokal", "fern"])
def test_auf_falscher_ort_ausweg_erhaelt_aufruf(welt_5327, tmp_path, monkeypatch, capsys, fern):
    """T7-116 | d27df354e27b Fund -1: ruhen, dann auf mit den urspruenglichen Angaben.

    Betroffen: starten -> Wiederholungsbefehl -> _ort_ausweg; fern_starten -> _ort_ausweg.
    Dateien: scripts/orca_ticket.py, tests/test_orca_ticket.py; weitere Abhaengigkeiten: leer.
    Naechster Test: test_fern_auf_falscher_ort_nennt_ist_soll_und_ausweg_statt_fern_ersatz
    bzw. test_auf_falscher_ort_alt_wiederholen_bleibt_gesperrt; nur hier mit Start-Angaben.
    Grenze: echte main-/Ort-Abbruch-Ausgabe, keine Ausfuehrung von ruhen/Neustart oder Fern-CLI.
    """
    import modellkarte
    monkeypatch.setattr(modellkarte, "routing_freigegebene", lambda: {("codex", "test-modell")})
    monkeypatch.setattr(modellkarte, "kategorie_quelle", lambda: {
        ("codex", "test-modell"): dict(freigabe={"routing"})})
    if fern:
        w = welt_5327
        original_orca = w.orca

        def orca(*args, **kw):
            if args[:2] == ("terminal", "read"):
                return {"terminal": {"tail": [
                    "KS_AUF_ORT_FALSCH " + json.dumps({"ist": "X:/anderswo/2700", "soll": "X:/worktrees/2700"}),
                    "KS_AUF_ENDE 1"], "nextCursor": 1, "status": "exited"}}
            return original_orca(*args, **kw)

        monkeypatch.setattr(w, "orca", orca)
        zusatz = ["--rolle", "planer", "--rechner", "razer"]
        ruhen_fern = " --rechner razer"
    else:
        w = welt_5327
        w.create_ort = tmp_path / "anderswo" / "2700"
        zusatz = ["--rolle", "planer", "--agent", "codex", "--model", "test-modell"]
        ruhen_fern = ""
    assert ot.main(["auf", "2700", *zusatz], naht=w) == 1
    err = capsys.readouterr().err
    assert "Code-Ordner liegt am falschen Ort" in err
    auf = "python scripts/orca_ticket.py auf 2700 " + " ".join(zusatz)
    ruhen = f'python scripts/orca_ticket.py ruhen --ticket 2700 --hans-wort "<Hans\' Wort>"{ruhen_fern}'
    assert f"`{ruhen}` und dann `{auf}`" in err
    assert "Wiederholen:" not in err
    assert orca_calls(w, "agent", "launch") == []


def test_auf_falscher_ort_erreichbar_setzt_ausdrueckliche_rolle(tmp_path, monkeypatch, capsys):
    """T7-113 | ec8a0c067bba Fund 6: erreichbarer Chat verschluckt --rolle nicht."""
    w = FakeB2Auf(tmp_path, monkeypatch)
    monkeypatch.setenv("KS_TICKET_WEG", "ks-bau")
    falsch = tmp_path / "anderswo" / "2700"
    falsch.mkdir(parents=True)
    w.ziele.append((falsch, w.zweig))
    w.herkunft[falsch] = "https://github.com/Hans-Henschel/ks-bau.git"
    # FakeB2Auf nutzt das top-level Legacy-Modul; dieselbe echte Pruefung wie die Naht.
    monkeypatch.setattr(w, "auftrag_offen", lambda p, nr: w.legacy._auftrag_offen(Path(p), nr))
    w.auftrag_schreiben(falsch, w.issue, "ticket")
    vorher = (falsch / "Auftrag.md").read_text(encoding="utf-8")
    assert not w.auftrag_offen(falsch, "2700")
    w.log.clear()
    w.laufende = [{"orcaSessionId": "alt-1", "state": "working"}]
    assert ot.main(["auf", "2700", "--rolle", "planer"], naht=w) == 0
    cap = capsys.readouterr()
    assert "erreichbar" in cap.out and "nichts gestartet" in cap.out
    assert ("rolle", "2700", "planer") in w.log
    nachher = (falsch / "Auftrag.md").read_text(encoding="utf-8")
    assert "Planer:" in nachher
    unterschiede = [(a, b) for a, b in zip(vorher.splitlines(), nachher.splitlines()) if a != b]
    assert len(vorher.splitlines()) == len(nachher.splitlines())
    assert len(unterschiede) == 1
    assert unterschiede[0][0].startswith("Ticket-Sitzung:") and unterschiede[0][1].startswith("Planer:")
    assert not any(c[0] in ("auftrag", "starter", "marke", "board", "anlage") for c in w.log)
    assert orca_calls(w, "agent", "launch") == []


@pytest.mark.parametrize("auftrag", [None, "# Unvollstaendig\n"])
def test_auf_falscher_ort_erreichbar_meldet_nicht_gesetzte_rolle(tmp_path, monkeypatch, capsys, auftrag):
    """T7-115 | Audit 4ba054bae40d Fund 1: fehlender/unvollstaendiger Auftrag verschluckt --rolle nicht.

    Betroffen: sitzung_vorbereiten -> auftrag_offen/rolle_setzen, auf-Ausgabe;
    weitere Dateien: test_orca_ticket.py, Doku 11x. Weitere Abhaengigkeiten: leer.
    """
    w = FakeB2Auf(tmp_path, monkeypatch)
    monkeypatch.setenv("KS_TICKET_WEG", "ks-bau")
    falsch = tmp_path / "anderswo" / "2700"
    falsch.mkdir(parents=True)
    w.ziele.append((falsch, w.zweig))
    w.herkunft[falsch] = "https://github.com/Hans-Henschel/ks-bau.git"
    monkeypatch.setattr(w, "auftrag_offen", lambda p, nr: w.legacy._auftrag_offen(Path(p), nr))
    datei = falsch / "Auftrag.md"
    if auftrag is not None:
        datei.write_text(auftrag, encoding="utf-8")
    vorher = {p.relative_to(tmp_path): p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    w.laufende = [{"orcaSessionId": "alt-1", "state": "working"}]
    w.log.clear()
    assert ot.main(["auf", "2700", "--rolle", "planer"], naht=w) == 0
    cap = capsys.readouterr()
    assert "erreichbar" in cap.out and "nichts gestartet" in cap.out
    assert "Rolle nicht gesetzt" in cap.out + cap.err
    assert ("Auftrag.md fehlt" if auftrag is None else "Auftrag.md ist unvollständig") in cap.out + cap.err
    assert {p.relative_to(tmp_path): p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()} == vorher
    assert not any(c[0] in ("rolle", "auftrag", "starter", "marke", "board", "anlage") for c in w.log)
    assert orca_calls(w, "agent", "launch") == []


def test_auf_richtiger_ort_erreichbar_holt_papier_nach(tmp_path, monkeypatch, capsys):
    """T7-114 | ec8a0c067bba deepseek: am richtigen Ort holt `auf` bei erreichbarer Sitzung den Papier-Ordner nach."""
    w = FakeB2Auf(tmp_path, monkeypatch)
    monkeypatch.setenv("KS_TICKET_WEG", "ks-bau")
    ordner = w.basis_dir / "2700"
    ordner.mkdir(parents=True)
    w.ziele.append((ordner, w.zweig))
    w.ist_zweig = w.zweig
    w.herkunft[ordner] = "https://github.com/Hans-Henschel/ks-bau.git"
    papier = w.papier_soll("2700")
    assert not papier.exists()
    monkeypatch.setattr(ot, "_papier_gesichert_suchen", lambda *a, **k: (w.zweig, "papier-kopf"))
    # Die Papier-Werkstueck-Anlage legt denselben Ordner noch einmal an; hier ist nur die
    # Wiederaufnahme in `starten()` Gegenstand, der Ordner kommt aus dem gesicherten Zweig.
    monkeypatch.setattr(ot, "werkstueck_starten", lambda *a, **k: papier)
    w.laufende = [{"orcaSessionId": "alt-1", "state": "working"}]
    schreibungen = []
    original_git = w.git

    def git(*args, **kw):
        if args[:2] == ("worktree", "add"):
            schreibungen.append(args)
            papier.mkdir(parents=True)
            return SimpleNamespace(stdout="", returncode=0)
        if args == ("rev-parse", "HEAD") and Path(kw["cwd"]) == papier:
            return SimpleNamespace(stdout="papier-kopf", returncode=0)
        return original_git(*args, **kw)

    monkeypatch.setattr(w, "git", git)
    assert ot.main(["auf", "2700"], naht=w) == 0
    out = capsys.readouterr().out
    assert "erreichbar" in out and "nichts gestartet" in out
    assert papier.is_dir()
    assert len(schreibungen) == 1
    assert schreibungen[0][:3] == ("worktree", "add", "-b") and str(papier) in schreibungen[0]
    assert orca_calls(w, "agent", "launch") == []


def test_auf_m5_warnung_wenn_ordner_nicht_unter_basis(auf_welt, tmp_path, capsys):
    # Vorhandener Ordner auf dem alten Weg behaelt Warnung M5 und startet weiter.
    folder = tmp_path / "anderswo" / "2700"
    folder.mkdir(parents=True)
    auf_welt.ziele.append((folder, "ticket/2700-neuer-bau-test"))
    # Nur ein vollstaendiges Alt-Ticket darf trotz M5 starten; keine Erwartung abgeschwaecht.
    auf_welt.auftrag_schreiben(folder, auf_welt.issue, "ticket")
    assert not auf_welt.auftrag_offen(folder, "2700")
    assert ot.main(["auf", "2700"], naht=auf_welt) == 0
    err = capsys.readouterr().err
    assert f"WARNUNG M5: Ordner liegt nicht unter {auf_welt.basis_dir}/2700: {folder}" in err
    assert len(orca_calls(auf_welt, "agent", "launch")) == 1


def test_auf_neuer_ordner_am_falschen_ort_startet_keine_sitzung(auf_welt, tmp_path, monkeypatch, capsys):
    """T7-103: neu angelegter Ordner ausserhalb der Basis bricht laut ab und startet keine Sitzung."""
    falsch = tmp_path / "anderswo" / "2700"
    soll = auf_welt.basis_dir / "2700"
    auf_welt.create_ort = falsch
    assert ot.main(["auf", "2700"], naht=auf_welt) == 1
    err = capsys.readouterr().err
    assert orca_calls(auf_welt, "agent", "launch") == []
    assert f"WARNUNG M5: Ordner liegt nicht unter {auf_welt.basis_dir}/2700: {falsch}" in err
    assert str(falsch) in err and str(soll) in err
    assert "Sitzung nicht gestartet" in err
    assert "bleibt stehen" in err and "nichts gelöscht" in err
    # Audit -1/-4/-9: vollstaendiger, parsergueltiger Ausweg statt wirkungsloser Wiederholung.
    _ort_ausweg_pruefen(err, "2700", monkeypatch)
    assert "weiter mit" not in err
    assert falsch.is_dir()
    # Mit --titel nennt der Abbruch weiterhin das angelegte Ticket, empfiehlt aber nicht den Wiederholbefehl.
    w_titel = FakeAuf(tmp_path / "titel", monkeypatch)
    falsch_titel = tmp_path / "anderswo" / "2701"
    w_titel.create_ort = falsch_titel
    assert ot.main(["auf", "--titel", "Falscher Ort", "--eigenstaendig"], naht=w_titel) == 1
    err_titel = capsys.readouterr().err
    assert "Ticket #2701 angelegt, Ordner angelegt;" in err_titel
    assert "weiter mit" not in err_titel
    assert "ruhen --ticket 2701" in err_titel
    _ort_ausweg_pruefen(err_titel, "2701", monkeypatch)
    assert orca_calls(w_titel, "agent", "launch") == []
    assert falsch_titel.is_dir()


def test_auf_ks_bau_vorhandener_ordner_am_falschen_ort_startet_keine_sitzung(tmp_path, monkeypatch, capsys):
    """T7-104: zweiter Aufruf mit vorhandenem falsch gelegenem ks-bau-Ordner bricht ebenfalls ab."""
    w = FakeB2Auf(tmp_path, monkeypatch)
    monkeypatch.setenv("KS_TICKET_WEG", "ks-bau")
    falsch = tmp_path / "anderswo" / "2700"
    soll = w.basis_dir / "2700"
    w.create_ort = falsch
    assert ot.main(["auf", "2700"], naht=w) == 1
    err1 = capsys.readouterr().err
    assert str(falsch) in err1 and str(soll) in err1 and "Sitzung nicht gestartet" in err1
    _ort_ausweg_pruefen(err1, "2700", monkeypatch)
    assert "weiter mit" not in err1
    assert orca_calls(w, "agent", "launch") == []
    assert falsch.is_dir()
    # Wiederholung mit demselben nun vorhandenen ks-bau-Ordner: kein Umgehen durch zweiten Aufruf.
    assert ot.main(["auf", "2700"], naht=w) == 1
    err2 = capsys.readouterr().err
    assert f"WARNUNG M5: Ordner liegt nicht unter {w.basis_dir}/2700: {falsch}" in err2
    assert str(falsch) in err2 and str(soll) in err2 and "Sitzung nicht gestartet" in err2
    _ort_ausweg_pruefen(err2, "2700", monkeypatch)
    assert "weiter mit" not in err2
    assert len(orca_calls(w, "worktree", "create")) == 1
    assert orca_calls(w, "agent", "launch") == []
    assert falsch.is_dir()


def test_auf_fern_ohne_start_meldet_ordner_und_bricht_am_falschen_ort_ab(welt_5327, tmp_path, monkeypatch, capsys):
    """T7-105: --ohne-start gibt KS_AUF_ORDNER und WARNUNG M5 vor dem Abbruch aus; Koordinator startet nicht."""
    w = welt_5327
    falsch = tmp_path / "anderswo" / "2700"
    soll = w.basis_dir / "2700"
    w.create_ort = falsch
    original_git = w.git

    def git(*args, **kw):
        if args == ("rev-parse", "--show-toplevel"):
            return SimpleNamespace(stdout=str(w.caller))
        return original_git(*args, **kw)

    monkeypatch.setattr(w, "git", git)
    assert ot.main(["auf", "2700", "--starter", "orca_session_id:mini-fern", "--ohne-start"], naht=w) == 1
    cap = capsys.readouterr()
    marker = [z for z in cap.out.splitlines() if z.startswith("KS_AUF_ORDNER ")]
    assert len(marker) == 1 and json.loads(marker[0][len("KS_AUF_ORDNER "):]) == {"angelegt": True}
    assert "Ticket-Ordner:" not in cap.out
    assert f"WARNUNG M5: Ordner liegt nicht unter {w.basis_dir}/2700: {falsch}" in cap.err
    assert str(falsch) in cap.err and str(soll) in cap.err and "Sitzung nicht gestartet" in cap.err
    _ort_ausweg_pruefen(cap.err, "2700", monkeypatch)
    assert "weiter mit" not in cap.err
    assert orca_calls(w, "agent", "launch") == []
    assert falsch.is_dir()
    # Koordinator (--rechner) empfaengt die Ausgabe des Fern-Laufs, reicht WARNUNG M5 durch und startet nichts.
    w.ziele.clear()
    fern_tail = cap.out.splitlines() + cap.err.splitlines() + ["KS_AUF_ENDE 1"]
    original_orca = w.orca

    def orca_fern(*args, **kw):
        if args[:2] == ("terminal", "read"):
            w.log.append(("orca", *args))
            return {"terminal": {"tail": fern_tail, "nextCursor": 1, "status": "exited"}}
        return original_orca(*args, **kw)

    monkeypatch.setattr(w, "orca", orca_fern)
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=w) == 1
    koord_err = capsys.readouterr().err
    assert f"WARNUNG M5: Ordner liegt nicht unter {w.basis_dir}/2700: {falsch}" in koord_err
    assert 'KS_AUF_ORDNER {"angelegt": true}' in koord_err
    assert "Sitzung nicht gestartet" in koord_err
    _ort_ausweg_pruefen(koord_err, "2700", monkeypatch, rechner="razer")
    assert "weiter mit" not in koord_err
    assert "Ersatz:" not in koord_err
    assert orca_calls(w, "agent", "launch") == []


def test_auf_falscher_ort_erreichbare_sitzung_gilt_als_erreichbar(tmp_path, monkeypatch, capsys):
    """Fund 13: laeuft im falsch gelegenen Ordner schon eine Sitzung, meldet `auf` sie als
    erreichbar (auch KS_AUF_ERREICHBAR im Fern-Lauf) und startet nichts; kein M5-Abbruch."""
    w = FakeB2Auf(tmp_path, monkeypatch)
    monkeypatch.setenv("KS_TICKET_WEG", "ks-bau")
    falsch = tmp_path / "anderswo" / "2700"
    w.create_ort = falsch
    assert ot.main(["auf", "2700"], naht=w) == 1
    capsys.readouterr()
    # Dieselbe Sitzung laeuft seit vorher im falsch gelegenen Ordner.
    w.laufende = [{"orcaSessionId": "alt-1", "state": "working"}]
    assert ot.main(["auf", "2700"], naht=w) == 0
    cap = capsys.readouterr()
    assert "alt-1" in cap.out and "erreichbar" in cap.out and "nichts gestartet" in cap.out
    assert "Code-Ordner liegt am falschen Ort" not in cap.err
    assert f"WARNUNG M5: Ordner liegt nicht unter {w.basis_dir}/2700: {falsch}" in cap.err
    assert len(orca_calls(w, "worktree", "create")) == 1
    assert orca_calls(w, "agent", "launch") == []
    # Fern-Weg: der Worker meldet die laufende Sitzung als KS_AUF_ERREICHBAR statt abzubrechen.
    w2 = FakeB2Auf(tmp_path / "fern", monkeypatch)
    monkeypatch.setenv("KS_TICKET_WEG", "ks-bau")
    falsch2 = tmp_path / "anderswo" / "2701"
    w2.create_ort = falsch2
    w2.issue = dict(w2.issue, number="2701", title="Falscher Ort")
    w2.laufende = [{"orcaSessionId": "fern-alt-1", "state": "working"}]
    original_git = w2.git

    def git(*args, **kw):
        if args == ("rev-parse", "--show-toplevel"):
            return SimpleNamespace(stdout=str(w2.caller))
        return original_git(*args, **kw)

    monkeypatch.setattr(w2, "git", git)
    assert ot.main(["auf", "2701", "--starter", "orca_session_id:mini-fern", "--ohne-start"], naht=w2) == 1
    cap2 = capsys.readouterr()
    marker = [z for z in cap2.out.splitlines() if z.startswith("KS_AUF_ERREICHBAR ")]
    assert len(marker) == 1 and json.loads(marker[0][len("KS_AUF_ERREICHBAR "):])["ordner"] == str(falsch2)
    assert "Code-Ordner liegt am falschen Ort" not in cap2.err
    assert "KS_AUF_ORT_FALSCH" not in cap2.out
    assert orca_calls(w2, "agent", "launch") == []


def test_auf_falscher_ort_nennt_gesammelte_start_warnungen(tmp_path, monkeypatch, capsys):
    """Fund 11: der M5-Abbruch nennt alle bis dahin gesammelten start_warnungen im Format
    `WARNUNG: ...` des vorhandenen Fehlerwegs (hier eine liegengebliebene Orca-Sperre)."""
    w = FakeB2Auf(tmp_path, monkeypatch)
    monkeypatch.setenv("KS_TICKET_WEG", "ks-bau")
    falsch = tmp_path / "anderswo" / "2700"
    w.create_ort = falsch
    assert ot.main(["auf", "2700"], naht=w) == 1
    capsys.readouterr()
    w.kind_sperre = "initializing"
    assert ot.main(["auf", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Code-Ordner liegt am falschen Ort" in err and "Sitzung nicht gestartet" in err
    assert "\nWARNUNG: liegengebliebene Orca-Sperre: initializing; Index vorhanden, Start laeuft weiter" in err
    assert orca_calls(w, "agent", "launch") == []
    assert falsch.is_dir()


def test_fern_auf_falscher_ort_nennt_ist_soll_und_ausweg_statt_fern_ersatz(
        welt_5327, monkeypatch, capsys):
    """Fund 12: meldet der Ziel-Lauf `KS_AUF_ORT_FALSCH` mit Ist und Soll, haengt der Koordinator
    nicht `fern_ersatz` an, sondern nennt Ist, Soll und den Ausweg; ein Ziel ohne Kennzeile
    (alter Klon) verhaelt sich wie heute."""
    w = welt_5327
    voll = ["WARNUNG M5: Ordner liegt nicht unter X:/worktrees/2700: X:/anderswo/2700",
            'KS_AUF_ORDNER {"angelegt": true}',
            "KS_AUF_ORT_FALSCH " + json.dumps({"ist": "X:/anderswo/2700", "soll": "X:/worktrees/2700"}),
            "Ticket #2700: Code-Ordner liegt am falschen Ort (X:/anderswo/2700, erwartet X:/worktrees/2700); "
            "Sitzung nicht gestartet; Ordner bleibt stehen, nichts gelöscht.",
            "KS_AUF_ENDE 1"]
    original_orca = w.orca

    def lies(tail):
        def orca_fern(*args, **kw):
            if args[:2] == ("terminal", "read"):
                w.log.append(("orca", *args))
                return {"terminal": {"tail": list(tail), "nextCursor": 1, "status": "exited"}}
            return original_orca(*args, **kw)
        return orca_fern

    monkeypatch.setattr(w, "orca", lies(voll))
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Ist X:/anderswo/2700" in err and "Soll X:/worktrees/2700" in err
    _ort_ausweg_pruefen(err, "2700", monkeypatch, rechner="razer")
    assert "Ersatz:" not in err and "orca agent launch" not in err
    assert orca_calls(w, "agent", "launch") == []
    # Ziel ohne die Kennzeile (alter Klon): der Ersatz-Handstart wird weiter genannt wie heute.
    alt = [z for z in voll if not z.startswith("KS_AUF_ORT_FALSCH ")]
    monkeypatch.setattr(w, "orca", lies(alt))
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=w) == 1
    err_alt = capsys.readouterr().err
    assert "Ersatz:" in err_alt and "orca agent launch" in err_alt


def test_auf_titel_legt_ticket_an_und_rolle_mini(auf_welt, capsys):
    assert ot.main(["auf", "--titel", "Anderer Bau", "--ziel", "Z", "--dringlichkeit", "d2",
                    "--rolle", "planer", "--eigenstaendig"], naht=auf_welt) == 0
    # Vor dem Ticket nur die Lese-Aufrufe der Eltern-Bestimmung (E7.11a).
    assert next(c for c in auf_welt.log if c[0] != "orca") == ("ticket", None, "Anderer Bau", "Z", "d2")
    text = (auf_welt.basis_dir / "2701" / "Auftrag.md").read_text(encoding="utf-8")
    assert "Planer: Du führst dieses Ticket als Delegator" in text
    assert "ks-steuer.md" in orca_calls(auf_welt, "agent", "launch")[0][-1]
    assert "#2701:" in capsys.readouterr().out


def test_auf_titel_repo_fehler_nennt_angelegtes_ticket(auf_welt, capsys):
    """Einwand 4: nach Schritt (1) ist das neue Ticket da - die Meldung nennt es und den Weg weiter."""
    w = auf_welt
    w.repo_fehler = True
    assert ot.main(["auf", "--titel", "Anderer Bau", "--eigenstaendig"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Ticket #2701 angelegt, Ordner nicht; weiter mit `python scripts/orca_ticket.py auf 2701`" in err
    assert not (w.basis_dir / "2701").exists()


def test_auf_ohne_orca_eintrag_mit_titel_nennt_angelegtes_ticket(auf_welt, capsys):
    """Einwand 4 (auch am Orca-Eintrag-Mangel): die Meldung sagt nicht 'nichts angelegt'."""
    w = auf_welt
    folder = w.basis_dir / "2701"
    folder.mkdir(parents=True)
    w.ziele.append((folder, "ticket/2701-anderer-bau"))
    w.orca_liste_leer = True
    assert ot.main(["auf", "--titel", "Anderer Bau", "--eigenstaendig"], naht=w) == 1
    err = capsys.readouterr().err
    assert "steht ohne Orca-Eintrag" in err
    assert "Ticket #2701 angelegt" in err
    assert "weiter mit `python scripts/orca_ticket.py auf 2701`" in err


def test_auf_titel_create_fehler_nennt_angelegtes_ticket(auf_welt, capsys):
    """Einwand 2: `orca worktree create` liegt ausserhalb des try/hinweis-Pfads - bei `--titel` ist
    das Ticket schon angelegt; der Fehler nennt es und den Weg weiter, statt nur `orca: ...`."""
    w = auf_welt
    w.create_fehler = True
    assert ot.main(["auf", "--titel", "Anderer Bau", "--eigenstaendig"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Orca kaputt" in err
    assert "Ticket #2701 angelegt, Ordner unklar (Orca-Fehler) — prüfen" in err
    assert "weiter mit `python scripts/orca_ticket.py auf 2701`" in err
    assert not any(c[0] in ("auftrag", "marke", "board") for c in w.log)


def test_auf_create_fehler_ohne_titel_ohne_ticket_hinweis(auf_welt, capsys):
    """Einwand 2, Gegenprobe: ohne `--titel` gibt es kein neues Ticket - die Meldung behauptet keins."""
    w = auf_welt
    w.create_fehler = True
    assert ot.main(["auf", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Orca kaputt" in err and "angelegt" not in err


def test_auf_unvollstaendige_orca_liste_mit_zwischenstand(auf_welt, capsys):
    """Einwand 4: die Loesch-Meldung der gekuerzten Liste passt nicht in den Start; der Start nennt
    seinen Zwischenstand und den Wiederholweg."""
    w = auf_welt
    folder = w.basis_dir / "2700"
    folder.mkdir(parents=True)
    w.ziele.append((folder, "ticket/2700-neuer-bau-test"))
    w.orca_liste_gekuerzt = True
    assert ot.main(["auf", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Orca-Liste unvollständig; Ordner stand schon — prüfen" in err
    assert "`python scripts/orca_ticket.py auf 2700` wiederholen" in err
    assert "Loeschung" not in err
    assert orca_calls(w, "agent", "launch") == []


def test_auf_unvollstaendige_orca_liste_nach_anlage_mit_zwischenstand(auf_welt, capsys):
    """Einwand 4 am Anlage-Pfad: `create` meldet keinen Pfad, die Liste danach ist gekuerzt - der
    Start sagt 'Ordner angelegt' statt einer Loesch-Meldung; bei `--titel` nennt er das angelegte
    Ticket."""
    w = auf_welt
    echt = w.orca

    def orca(*args):
        if args[:2] == ("worktree", "create"):
            w.log.append(("orca", *args))
            w.orca_liste_gekuerzt = True
            return {"worktree": {}}          # angelegt, Pfad nicht lesbar
        return echt(*args)

    w.orca = orca
    assert ot.main(["auf", "--titel", "Anderer Bau", "--eigenstaendig"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Orca-Liste unvollständig; Ticket #2701 angelegt, Ordner angelegt — prüfen" in err
    assert "Loeschung" not in err
    assert orca_calls(w, "agent", "launch") == []


@pytest.mark.parametrize("argv", [["auf"], ["auf", "2700", "--titel", "T"], ["auf", "2700", "--ziel", "Z"],
                                  ["auf", "abc"]])
def test_auf_argumentfehler_ohne_wirkung(auf_welt, argv):
    with pytest.raises(SystemExit) as exc:
        ot.main(argv, naht=auf_welt)
    assert exc.value.code == 2 and auf_welt.log == []


@pytest.fixture(params=[
    ({"hostScope": {"omittedHostIds": []}}, "truncated"),
    *[({"truncated": wert, "hostScope": {"omittedHostIds": []}}, "truncated")
      for wert in (None, 0, 1, "", "false", [], {}, True)],
    ({"truncated": False}, "hostScope"),
    *[({"truncated": False, "hostScope": wert}, "hostScope")
      for wert in (None, False, "", [])],
    ({"truncated": False, "hostScope": {}}, "hostScope.omittedHostIds"),
    *[({"truncated": False, "hostScope": {"omittedHostIds": wert}}, "hostScope.omittedHostIds")
      for wert in (None, False, 0, "", {}, ["anderer-host"])],
])
def unvollstaendige_sitzungsmetadaten(request):
    """Bewusste Schema-Abweichungen: fehlende/falsch typisierte Felder oder echte Luecke.

    Positivform laut Router-Lesemessung 2026-11-27: truncated=false und
    hostScope.omittedHostIds=[]; fehlende Metadaten beweisen keine Vollstaendigkeit.
    """
    return request.param


def test_auf_unvollstaendige_sitzungsmetadaten_vor_jeder_wirkung(
        auf_welt, monkeypatch, capsys, unvollstaendige_sitzungsmetadaten):
    metadaten, ursache = unvollstaendige_sitzungsmetadaten
    w = auf_welt
    echt = w.orca

    def orca(*args):
        daten = echt(*args)
        if args == ("agent", "list"):
            return {"agents": daten["agents"], **metadaten}
        return daten

    monkeypatch.setattr(w, "orca", orca)
    assert ot.main(["auf", "--titel", "Kein Start ohne vollstaendige Liste", "--eigenstaendig"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Orca-Sitzungsliste unvollstaendig" in err and ursache in err
    assert "Eltern-Worktree nicht bestimmbar, nichts geaendert" in err
    # E7.12-0: die Werkzeug-Pruefung ist der erste Orca-Aufruf, danach die Eltern-Lesung.
    erwartet = [("orca", "agent", "installed"), ("orca", "agent", "list")]
    if isinstance(metadaten.get("hostScope"), dict) and metadaten["hostScope"].get("omittedHostIds"):
        erwartet.append(("orca", "worktree", "list"))
    assert w.log == erwartet
    # V7 (U6 F3): `starten` prueft bei Weg `alt` vor jeder Wirkung die Skript-Herkunft (`_skript_weg`); sonst keine Aufrufe.
    assert w.effects == [] and w.calls == [("git", "remote", "get-url", "origin")]
    assert not (w.basis_dir / "2701").exists()


def test_naht_sitzungen_im_verwirft_unvollstaendige_metadaten(
        monkeypatch, unvollstaendige_sitzungsmetadaten):
    metadaten, ursache = unvollstaendige_sitzungsmetadaten
    n = ot.Naht()
    monkeypatch.setattr(n, "orca", lambda *a: {"agents": [], **metadaten})
    with pytest.raises(ot.Abbruch) as exc:
        n.sitzungen_im(Path("test-ordner"))
    assert "Orca-Sitzungsliste unvollstaendig" in str(exc.value)
    assert ursache in str(exc.value)
    assert "kein Launch auf ungepruefter Grundlage" in str(exc.value)


def test_naht_sitzungen_im_vollstaendige_leere_liste(monkeypatch):
    n = ot.Naht()
    monkeypatch.setattr(n, "orca", lambda *a: {
        "agents": [], "truncated": False, "hostScope": {"omittedHostIds": []}})
    assert n.sitzungen_im(Path("test-ordner")) == []


def test_naht_sitzungen_im_ruft_orca_agent_list_mit_path_selektor(monkeypatch):
    """Einwand 2, echte Naht: der Pruef-Befehl ist lesend (`agent list --worktree path:`); Feldnamen
    live geprueft 2026-11-24."""
    n = ot.Naht()
    aufrufe = []

    def orca(*args):
        aufrufe.append(args)
        if args[:2] == ("agent", "list"):
            return {"agents": [{"orcaSessionId": "s-1", "state": "working"}],
                    "truncated": False, "hostScope": {"omittedHostIds": []}}
        raise AssertionError(args)

    monkeypatch.setattr(n, "orca", orca)
    ordner = Path("X:/irgendein/ordner")
    assert n.sitzungen_im(ordner) == [{"orcaSessionId": "s-1", "state": "working"}]
    assert aufrufe == [("agent", "list", "--worktree", "path:" + str(ordner))]
    monkeypatch.setattr(n, "orca", lambda *a: {"agents": [], "truncated": True,
                                               "hostScope": {"omittedHostIds": ["x"]}})
    with pytest.raises(ot.Abbruch, match="unvollstaendig"):
        n.sitzungen_im(ordner)
    monkeypatch.setattr(n, "orca", lambda *a: {"kein agents": 1})
    with pytest.raises(ot.Abbruch, match="ohne agents-Liste"):
        n.sitzungen_im(ordner)
    for kaputt in ({}, "", None, {"a": 1}):
        monkeypatch.setattr(n, "orca", lambda *a, k=kaputt: {"agents": k})
        with pytest.raises(ot.Abbruch, match="Sitzungszustand nicht lesbar"):
            n.sitzungen_im(ordner)


def test_auf_wiederholungsbefehl_traegt_rolle_mit(auf_welt, capsys):
    """Runde 4: der ausgegebene Wiederholungsbefehl behaelt `--rolle`, sonst greift `ticket`."""
    w = auf_welt
    w.repo_fehler = True
    assert ot.main(["auf", "--titel", "Anderer Bau", "--rolle", "planer", "--eigenstaendig"], naht=w) == 1
    assert "auf 2701 --rolle planer`" in capsys.readouterr().err


# --- E7.12-0: Werkzeugwahl im Start-Befehl (`--agent`) -----------------------------------------------------------

M25_IDS = ["claude", "codex", "opencode", "pi", "antigravity", "kimi", "hermes", "copilot"]


def test_e7120_standardwerkzeug_claude_bleibt_chat(auf_welt, capsys):
    """Beispiel 27: ohne `--agent` startet wie bisher `claude` als Chat; die Ausgabe nennt Werkzeug
    und Oberflaeche."""
    w = auf_welt
    assert ot.main(["auf", "2700"], naht=w) == 0
    launch = orca_calls(w, "agent", "launch")[0]
    assert launch[launch.index("--agent") + 1] == "claude"
    assert launch[launch.index("--surface") + 1] == "chat"
    out = capsys.readouterr().out
    assert "Werkzeug claude · Oberfläche chat" in out


@pytest.mark.parametrize("kind", ["terminal", "chat"])
def test_e7120_anderes_werkzeug_ohne_surface_und_oberflaeche_gemeldet(auf_welt, capsys, kind):
    """Beispiel 27: `--agent codex` startet in Codex ohne erzwungene Oberflaeche - Orca entscheidet
    nach der Einstellung und meldet `outcome.kind` samt Grund (M25)."""
    w = auf_welt
    w.launch_outcome = kind
    w.launch_receipt = "user setting"
    assert ot.main(["auf", "2700", "--agent", "codex"], naht=w) == 0
    launch = orca_calls(w, "agent", "launch")[0]
    assert launch[launch.index("--agent") + 1] == "codex"
    assert "--surface" not in launch
    assert f"Werkzeug codex · Oberfläche {kind} (user setting)" in capsys.readouterr().out


def test_e7120_fehlende_oberflaeche_wird_nicht_geraten(auf_welt, capsys):
    """Fehlt `outcome.kind`, steht ausdruecklich "Oberfläche nicht gemeldet" - keine geratene
    Oberflaeche."""
    w = auf_welt
    w.launch_ohne_outcome = True
    assert ot.main(["auf", "2700", "--agent", "codex"], naht=w) == 0
    out = capsys.readouterr().out
    assert "Werkzeug codex · Oberfläche nicht gemeldet" in out
    assert "Oberfläche terminal" not in out and "Oberfläche chat" not in out


@pytest.mark.parametrize("antwort", [
    {},                                                  # agents fehlt
    {"agents": "claude"},                                # agents ist keine Liste
    {"agents": ["claude"]},                              # Eintrag ist kein Objekt
    {"agents": [{"id": "claude"}, {"name": "ohne id"}]},  # Eintrag ohne id
    {"agents": [{"id": ""}]},                            # leere id
    ["claude"],                                          # Antwort ist keine Liste von Eintraegen
])
def test_e7120_kaputte_installed_antwort_bricht_vor_jeder_aenderung_ab(auf_welt, capsys, antwort):
    """Schema-Fehler der `installed`-Antwort ist Abbruch, kein Ratens und kein Rueckfall auf
    `claude`; vor jeder Aenderung."""
    w = auf_welt
    w.installed_antwort = antwort
    assert ot.main(["auf", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "installierte Werkzeuge nicht lesbar, nichts geaendert" in err
    assert w.log == [("orca", "agent", "installed")]
    assert w.effects == [] and not w.basis_dir.exists()


def test_e7120_unbekanntes_werkzeug_bricht_mit_installierten_ab(auf_welt, capsys):
    """Beispiel 27: ein nicht installierter Wert bricht vor jeder Aenderung mit der Liste ab - kein
    Ticket, kein create, kein Auftrag, keine Marke, kein Launch."""
    w = auf_welt
    assert ot.main(["auf", "2700", "--agent", "gibtsnicht"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Werkzeug 'gibtsnicht' ist in Orca nicht installiert" in err
    for i in M25_IDS:
        assert i in err
    assert w.log == [("orca", "agent", "installed")]
    assert not [c for c in w.log if c[0] in ("ticket", "auftrag", "starter", "marke", "board")]
    assert orca_calls(w, "worktree", "create") == [] and orca_calls(w, "agent", "launch") == []
    assert w.effects == [] and not w.basis_dir.exists()


def test_e7120_wiederholungsbefehl_traegt_das_werkzeug(auf_welt, capsys):
    """Der Weg weiter nennt das gewaehlte Werkzeug, sonst startete die Wiederholung in `claude`."""
    w = auf_welt
    w.marke_fehler = True
    assert ot.main(["auf", "2700", "--agent", "codex"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Wiederholen: python scripts/orca_ticket.py auf 2700 --agent codex" in err
    assert orca_calls(w, "agent", "launch") == []


# --- #2982: festes Modell im Start-Befehl (`--model`) -------------------------------------------------------------

KARTE_ROUTING = [("opencode", "openai/gpt-6.1-terra"), ("opencode", "opencode-go/deepseek-v4.1-flash"),
                 ("pi", "openai/gpt-6-luna")]


@pytest.fixture
def karte(monkeypatch):
    """Attrappe an der Karten-Grenze, damit die Faelle nicht an der gepflegten Referenz haengen."""
    import modellkarte
    monkeypatch.setattr(modellkarte, "routing_freigegebene", lambda: list(KARTE_ROUTING))


def ohne_kontogrund(text):
    """4e: genau die neue Diagnose pruefen; alle alten Warnungs-Pruefungen bleiben."""
    import modellkarte
    grund = modellkarte.wahl_grund("hauptsitzung", "claude", "Vorgabe", "Vorgabe", None,
                                  freigabe="Vorgabe des Kontos", platz=1, gesamt=1,
                                  ausgeschlossen=())
    assert text.splitlines().count(grund) == 1
    return text.replace(grund + "\n", "", 1)


def nichts_geaendert(w):
    assert w.log == [("orca", "agent", "installed")]
    assert w.effects == [] and not w.basis_dir.exists()


def test_2982_vorgabe_steht_in_der_echten_modellkarte():
    """Die Vorgabe-Konstante ist in der echten Karte freigegeben - sonst braeche jeder OpenCode-Start ab."""
    import modellkarte
    assert ("opencode", ot.OPENCODE_VORGABE_MODELL) in modellkarte.routing_freigegebene()


@pytest.fixture
def opencode_gate_in_fake_worktree(auf_welt, monkeypatch):
    """The fake clone must include the gate now checked before direct launch.

    This is installation setup, not a bypass of the real canary.
    """
    from oc_v2_live_hilfen import clean_gate_copy
    original = auf_welt.orca

    def clone_with_gate(*args, **kwargs):
        answer = original(*args, **kwargs)
        if args[:2] == ("worktree", "create"):
            clean_gate_copy(Path(answer["worktree"]["path"]))
        return answer

    monkeypatch.setattr(auf_welt, "orca", clone_with_gate)


def test_2982_opencode_ohne_model_startet_mit_vorgabe(auf_welt, capsys, karte, opencode_gate_in_fake_worktree):
    w = auf_welt
    assert ot.main(["auf", "2700", "--agent", "opencode"], naht=w) == 0
    launch = orca_calls(w, "agent", "launch")[0]
    assert launch[launch.index("--model") + 1] == "openai/gpt-6.1-terra"
    assert "--surface" not in launch
    assert "Werkzeug opencode · Modell openai/gpt-6.1-terra · Oberfläche" in capsys.readouterr().out


@pytest.mark.parametrize("werkzeug,eingabe,modell", [
    ("opencode", "opencode-go/deepseek-v4.1-flash", "opencode-go/deepseek-v4.1-flash"),
    ("claude", "haiku", "claude-haiku-5-5"),
])
def test_2982_freigegebenes_model_wird_durchgereicht(
        auf_welt, capsys, karte, opencode_gate_in_fake_worktree, monkeypatch,
        werkzeug, eingabe, modell):
    w = auf_welt
    if werkzeug == "claude":
        # Karte ist die Systemgrenze; die echte Alias-Aufloesung bleibt aktiv.
        import modellkarte
        monkeypatch.setattr(modellkarte, "routing_freigegebene",
                            lambda: [*KARTE_ROUTING, ("claude", modell)])
    assert ot.main(["auf", "2700", "--agent", werkzeug, "--model", eingabe], naht=w) == 0
    launch = orca_calls(w, "agent", "launch")[0]
    assert launch.count("--model") == 1 and launch[launch.index("--model") + 1] == modell
    assert f"Modell {modell}" in capsys.readouterr().out


@pytest.mark.parametrize("modell", ["opencode/big-pickle", "openai/gpt-6-luna", ""])
def test_2982_nicht_freigegebenes_model_bricht_vor_jeder_aenderung_ab(auf_welt, capsys, karte, modell):
    """Auch ein nur fuer ein anderes Werkzeug freigegebener oder leerer Wert wird abgelehnt."""
    w = auf_welt
    assert ot.main(["auf", "2700", "--agent", "opencode", "--model", modell], naht=w) == 1
    err = capsys.readouterr().err
    assert f"Modell {modell!r} ist fuer das Werkzeug 'opencode' nicht freigegeben" in err
    assert "freigegeben: openai/gpt-6.1-terra, opencode-go/deepseek-v4.1-flash; nichts geaendert" in err
    nichts_geaendert(w)


def test_2982_entzogene_vorgabe_bricht_ab_statt_auszuweichen(auf_welt, capsys, monkeypatch):
    import modellkarte
    monkeypatch.setattr(modellkarte, "routing_freigegebene",
                        lambda: [("opencode", "opencode-go/deepseek-v4.1-flash")])
    w = auf_welt
    assert ot.main(["auf", "2700", "--agent", "opencode"], naht=w) == 1
    assert "'openai/gpt-6.1-terra' ist fuer das Werkzeug 'opencode' nicht freigegeben" in capsys.readouterr().err
    nichts_geaendert(w)


@pytest.mark.parametrize("werkzeug", ["claude", "codex"])
def test_2982_model_ohne_karten_freigabe_des_werkzeugs_bricht_ab(auf_welt, capsys, karte, werkzeug):
    """Die Karten-Attrappe fuehrt fuer diese Werkzeuge nichts: kein stilles Ignorieren."""
    w = auf_welt
    argv = ["auf", "2700", "--agent", werkzeug, "--model", "openai/gpt-6.1-terra"]
    assert ot.main(argv, naht=w) == 1
    err = capsys.readouterr().err
    assert "kein Modell mit Freigabe `routing`; nichts geaendert" in err and repr(werkzeug) in err
    nichts_geaendert(w)


@pytest.mark.parametrize("werkzeug", ["claude", "codex"])
def test_2982_andere_werkzeuge_ohne_model_unveraendert_und_ohne_karte(auf_welt, capsys, monkeypatch, werkzeug):
    """Ohne `--model` geht kein `--model` an Orca, und die Karte wird nicht gelesen."""
    import modellkarte
    monkeypatch.setattr(modellkarte, "routing_freigegebene",
                        lambda: pytest.fail("Karte darf nicht gelesen werden"))
    w = auf_welt
    assert ot.main(["auf", "2700", "--agent", werkzeug], naht=w) == 0
    launch = orca_calls(w, "agent", "launch")[0]
    flags = [a for a in launch[:-1] if a.startswith("--")]
    erwartet = ["--agent"] + (["--surface"] if werkzeug == "claude" else []) + ["--worktree", "--prompt"]
    assert flags == erwartet
    capture = capsys.readouterr()
    assert "Vorgabe des Kontos" in capture.err and "Wahl hauptsitzung:" in capture.err


@pytest.mark.parametrize("fehler", ["drift", "datei"])
def test_2982_karten_lesefehler_bricht_laut_ab(auf_welt, capsys, monkeypatch, fehler):
    import modellkarte
    exc = modellkarte.ModellkarteError("Drift") if fehler == "drift" else FileNotFoundError("Karte weg")

    def kaputt():
        raise exc

    monkeypatch.setattr(modellkarte, "routing_freigegebene", kaputt)
    w = auf_welt
    assert ot.main(["auf", "2700", "--agent", "opencode"], naht=w) == 1
    err = capsys.readouterr().err
    assert f"Modellkarte nicht lesbar ({exc})" in err and "nicht freigegeben" not in err
    nichts_geaendert(w)


@pytest.mark.parametrize("modell", [None, "opencode-go/deepseek-v4.1-flash"])
def test_2982_wiederholungsbefehl_traegt_model_nur_wenn_gesetzt(auf_welt, capsys, karte, modell):
    w = auf_welt
    w.marke_fehler = True
    argv = ["auf", "2700", "--agent", "opencode"] + (["--model", modell] if modell else [])
    assert ot.main(argv, naht=w) == 1
    zusatz = f" --model {modell}" if modell else ""
    zeilen = capsys.readouterr().err.rstrip().splitlines()
    assert zeilen[-1].endswith(f"Wiederholen: python scripts/orca_ticket.py auf 2700 --agent opencode{zusatz}")


def test_naht_sitzung_offen_liest_places(monkeypatch):
    """Einwand 1, echte Naht: der Chat-Zustand kommt aus `orca agent show ... --json` (`places`);
    ein fehlendes Feld ist ein Schema-Fehler, kein stilles "geschlossen"."""
    n = ot.Naht()
    aufrufe = []

    def orca(*args):
        aufrufe.append(args)
        assert args[:2] == ("agent", "show")
        return {"places": [{"orcaSessionId": "s-1"}]} if args[2].endswith("s-1") else {"places": []}

    monkeypatch.setattr(n, "orca", orca)
    assert n.sitzung_offen("s-1") is True
    assert n.sitzung_offen("s-2") is False
    assert aufrufe == [("agent", "show", "orca_session_id:s-1"), ("agent", "show", "orca_session_id:s-2")]
    monkeypatch.setattr(n, "orca", lambda *a: {"kein places": 1})
    with pytest.raises(ot.Abbruch, match="Sitzungszustand nicht lesbar"):
        n.sitzung_offen("s-1")


@pytest.mark.parametrize("antwort", [{"places": None}, {"places": {}}, {"places": "offen"},
                                     {"places": 0}, {}, None, []])
def test_naht_sitzung_offen_nur_echte_liste_zaehlt(monkeypatch, antwort):
    """Einwand 3 (Runde 3): `null`, fehlend oder ein anderer Typ ist kein "geschlossen" (`[]`),
    sondern ein unlesbarer Zustand - Abbruch vor dem Launch statt doppeltem Start."""
    n = ot.Naht()
    monkeypatch.setattr(n, "orca", lambda *a: antwort)
    with pytest.raises(ot.Abbruch, match="Sitzungszustand nicht lesbar"):
        n.sitzung_offen("s-1")


def test_naht_sitzungen_teilen_echter_ablauf(monkeypatch):
    """Einwand 1, echter Ablauf: laufende Zustaende gelten ohne `agent show` als erreichbar, `done`
    fragt den Chat-Zustand, eine fehlende Id wird nicht geprueft (nicht pruefbar -> erreichbar)."""
    n = ot.Naht()
    gelistet = [{"orcaSessionId": "a", "state": "working"},
                {"orcaSessionId": "b", "state": "done"},
                {"orcaSessionId": "c", "state": "done"},
                {"state": "done"}]
    monkeypatch.setattr(n, "sitzungen_im", lambda ordner: list(gelistet))
    gefragt = []

    def offen(sid):
        gefragt.append(sid)
        return sid == "b"

    monkeypatch.setattr(n, "sitzung_offen", offen)
    erreichbar, beendet = ot.sitzungen_teilen(n, Path("X:/irgendein/ordner"))
    assert [a.get("orcaSessionId") for a in erreichbar] == ["a", "b", None]
    assert [a.get("orcaSessionId") for a in beendet] == ["c"]
    assert gefragt == ["b", "c"]
    monkeypatch.setattr(n, "sitzungen_im", lambda ordner: [{"orcaSessionId": "x", "state": "fertig"}])
    with pytest.raises(ot.Abbruch, match="unbekannter Zustand"):
        ot.sitzungen_teilen(n, Path("X:/irgendein/ordner"))


def test_naht_auftrag_schreiben_echte_legacy_form(tmp_path, monkeypatch):
    """Einwand 7: die echte Naht-Huelle `Naht.auftrag_schreiben` schreibt die Legacy-Auftragsdatei
    (Rolle, erster Schritt, info/exclude-Eintrag) und fasst keinen Vertrauens-Haken an."""
    n = ot.Naht()
    monkeypatch.setattr(n.legacy, "_issue_projekt", lambda issue: None)  # keine gh-Marke-Lesung
    exclude = tmp_path / "info" / "exclude"
    monkeypatch.setattr(n.legacy, "git",
                        lambda *a, **k: SimpleNamespace(stdout=str(exclude)))  # git-path nur gestoert
    ordner = tmp_path / "ordner"
    ordner.mkdir()
    issue = {"number": 2700, "title": "Legacy Form", "url": "https://x/y/2700", "body": "Zieltext"}
    n.auftrag_schreiben(ordner, issue, "planer")
    text = (ordner / "Auftrag.md").read_text(encoding="utf-8")
    assert text.startswith("# Auftrag zu Ticket #2700: Legacy Form")
    assert "## Rolle\nPlaner: Du führst dieses Ticket als Delegator" in text
    assert "## Erster Schritt" in text
    assert "/Auftrag.md" in exclude.read_text(encoding="utf-8")


@pytest.mark.parametrize("titel,mit_anlass", [("X PLAN: Y", True), ("Legacy Form", False)])
def test_w6_naht_auftrag_schreiben_plan_titel_traegt_anlass(tmp_path, monkeypatch, titel, mit_anlass):
    # Bestand: test_naht_auftrag_schreiben_echte_legacy_form prueft nur Rolle/Exclude,
    # nicht den fehlenden Anlass am echten Normalweg fuer PLAN-Titel (W6 E1b).
    n = ot.Naht()
    monkeypatch.setattr(n.legacy, "_issue_projekt", lambda issue: None)
    exclude = tmp_path / "info" / "exclude"
    monkeypatch.setattr(n.legacy, "git", lambda *a, **k: SimpleNamespace(stdout=str(exclude)))
    ordner = tmp_path / "ordner"
    ordner.mkdir()
    issue = {"number": 2700, "title": titel, "url": "https://x/y/2700", "body": "Zieltext"}
    n.auftrag_schreiben(ordner, issue, "planer")
    text = (ordner / "Auftrag.md").read_text(encoding="utf-8")
    abschnitt = text.split("\n## Prüf-Stufe\n", 1)[1].split("\n## ", 1)[0]
    if mit_anlass:
        assert abschnitt.count("--anlass initiative --dateien-aus Auftrag.md") == 1
    else:
        assert not re.search(r"--anlass (ziel-karte|initiative|neue-faehigkeit|reparatur) --dateien-aus",
                             abschnitt)
    assert "## Rolle\nPlaner:" in text
    assert "/Auftrag.md" in exclude.read_text(encoding="utf-8")


def test_naht_repo_id_ueber_git_common_dir(monkeypatch, tmp_path):
    """Befund Chef #867: Orca meldet das Repo am Anmelde-Ordner (Chef-Worktree 867), nicht am
    Hauptordner - die Zuordnung laeuft über das gemeinsame Git-Verzeichnis (git-common-dir),
    nicht über den Pfad."""
    haupt = tmp_path / "haupt"
    haupt.mkdir()
    chef = tmp_path / "chef-867"
    chef.mkdir()
    gemeinsam = str(haupt / ".git")
    n = ot.Naht()
    monkeypatch.setattr(n.legacy.wurzeln, "DEFAULT_MAIN_ROOT", str(haupt))
    monkeypatch.setattr(n, "orca", lambda *a: {"repos": [
        {"id": "r-1", "path": str(chef), "kind": "git"},
        {"id": "r-2", "path": str(tmp_path / "fehlt"), "kind": "git"}]})
    aufrufe = []

    def git(*args, cwd=None, erlaubt=(0,)):
        aufrufe.append((args, str(cwd)))
        verz = gemeinsam if str(cwd) in (str(haupt), str(chef)) else "C:/irgendwo/.git"
        return SimpleNamespace(stdout=verz, returncode=0)

    monkeypatch.setattr(n, "git", git)
    assert n.repo_id() == "r-1"
    assert aufrufe[0][0] == ("rev-parse", "--path-format=absolute", "--git-common-dir")
    assert [a[1] for a in aufrufe] == [str(haupt), str(chef)]  # fehlender Pfad: kein git-Aufruf


def test_naht_repo_id_zwei_repos_mit_gleichem_common_dir_bricht_ab(monkeypatch, tmp_path):
    haupt = tmp_path / "haupt"
    haupt.mkdir()
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    n = ot.Naht()
    monkeypatch.setattr(n.legacy.wurzeln, "DEFAULT_MAIN_ROOT", str(haupt))
    monkeypatch.setattr(n, "orca", lambda *aufruf: {"repos": [
        {"id": "r-1", "path": str(a), "kind": "git"},
        {"id": "r-2", "path": str(b), "kind": "git"}]})
    monkeypatch.setattr(n, "git", lambda *args, cwd=None, erlaubt=(0,):
                        SimpleNamespace(stdout=str(haupt / ".git"), returncode=0))
    with pytest.raises(ot.Abbruch) as exc:
        n.repo_id()
    text = str(exc.value)
    assert "2 Treffer" in text and "r-1" in text and "r-2" in text
    assert str(a) in text and str(b) in text


def test_naht_repo_id_fehlender_pfad_uebersprungen_und_genannt(monkeypatch, tmp_path):
    """Repo mit nicht vorhandener Pfadangabe: kein git-Aufruf, kein stiller Rückfall - der
    Abbruch nennt Id und Pfad mit dem Grund."""
    haupt = tmp_path / "haupt"
    haupt.mkdir()
    n = ot.Naht()
    monkeypatch.setattr(n.legacy.wurzeln, "DEFAULT_MAIN_ROOT", str(haupt))
    monkeypatch.setattr(n, "orca", lambda *a: {"repos": [
        {"id": "r-9", "path": str(tmp_path / "weggeraeumt"), "kind": "git"}]})
    git_orte = []

    def git(*args, cwd=None, erlaubt=(0,)):
        git_orte.append(str(cwd))
        return SimpleNamespace(stdout=str(haupt / ".git"), returncode=0)

    monkeypatch.setattr(n, "git", git)
    with pytest.raises(ot.Abbruch) as exc:
        n.repo_id()
    text = str(exc.value)
    assert "0 Treffer" in text and "r-9" in text and "nicht feststellbar" in text
    assert git_orte == [str(haupt)]


def test_naht_repo_id_nur_git_repos_zaehlen(monkeypatch, tmp_path):
    """Ein Repo ohne kind:git ist kein Kandidat; die Fehlermeldung nennt es mit Grund."""
    haupt = tmp_path / "haupt"
    haupt.mkdir()
    n = ot.Naht()
    monkeypatch.setattr(n.legacy.wurzeln, "DEFAULT_MAIN_ROOT", str(haupt))
    monkeypatch.setattr(n, "orca", lambda *a: {"repos": [
        {"id": "r-x", "path": str(haupt), "kind": "anderes"}]})
    monkeypatch.setattr(n, "git", lambda *args, cwd=None, erlaubt=(0,):
                        SimpleNamespace(stdout=str(haupt / ".git"), returncode=0))
    with pytest.raises(ot.Abbruch) as exc:
        n.repo_id()
    text = str(exc.value)
    assert "0 Treffer" in text and "r-x" in text and "nicht betrachtet" in text


# --- E7.11a: Eltern-Zuordnung beim Start ------------------------------------------------------------------------

def test_auf_eltern_aus_sitzung_nicht_aus_cwd(auf_welt):
    """Der Selektor folgt der Sitzung: liegt ihr Worktree anderswo als das Arbeitsverzeichnis, zaehlt
    ihr Worktree; zwei Orte mit derselben worktreeId bleiben eindeutig."""
    w = auf_welt
    wt = "repo-uuid::X:/ganz/anderer/mini"
    w.starter_agenten = [{"orcaSessionId": "sess-mini-1", "worktreeId": wt}] * 2
    w.starter_eintraege = [{"id": wt, "path": "X:/ganz/anderer/mini", "branch": "refs/heads/ticket/872-mini"}]
    assert ot.main(["auf", "2700"], naht=w) == 0
    create = orca_calls(w, "worktree", "create")[0]
    assert create[create.index("--parent-worktree") + 1] == "id:" + wt
    assert "--no-parent" not in create


def test_auf_titel_uebergibt_eltern_und_bestimmt_sie_vor_dem_ticket(auf_welt):
    w = auf_welt
    assert ot.main(["auf", "--titel", "Anderer Bau", "--eigenstaendig"], naht=w) == 0
    create = orca_calls(w, "worktree", "create")[0]
    assert create[create.index("--parent-worktree") + 1] == "id:" + w.starter_wt
    assert w.log.index(("orca", "agent", "list")) < next(i for i, c in enumerate(w.log) if c[0] == "ticket")


@pytest.mark.parametrize("feld,wert,ursache", [
    ("starter_agenten", [], "fuehrt die startende Sitzung sess-mini-1 nicht"),
    ("starter_agenten", [{"orcaSessionId": "sess-mini-1"}], "ohne gueltige worktreeId"),
    ("starter_agenten", [{"orcaSessionId": "sess-mini-1", "worktreeId": None}], "ohne gueltige worktreeId"),
    ("starter_agenten", [{"orcaSessionId": "sess-mini-1", "worktreeId": "r::a"},
                         {"orcaSessionId": "sess-mini-1", "worktreeId": "r::b"}], "steht in mehreren Worktrees"),
    ("agenten_gekuerzt", True, "Orca-Sitzungsliste unvollstaendig"),
    ("starter_eintraege", [], "0-mal in `orca worktree list`"),
    ("starter_eintraege", "doppelt", "2-mal in `orca worktree list`"),
    ("orca_liste_gekuerzt", True, "Orca-Worktree-Liste unvollstaendig"),
])
@pytest.mark.parametrize("argv", [["auf", "2700"], ["auf", "--titel", "Anderer Bau", "--eigenstaendig"]])
def test_auf_eltern_nicht_eindeutig_bricht_vor_jeder_aenderung_ab(auf_welt, capsys, feld, wert, ursache, argv):
    w = auf_welt
    setattr(w, feld, w.starter_eintraege * 2 if wert == "doppelt" else wert)
    assert ot.main(argv, naht=w) == 1
    err = capsys.readouterr().err
    assert ursache in err and "Eltern-Worktree nicht bestimmbar, nichts geaendert" in err
    # Nur Lese-Aufrufe (`agent installed`, `agent list`); bei `--titel` entsteht nicht einmal das Ticket.
    assert all(c[1:] == ("agent", "installed") or c[2] == "list" for c in w.log if c[0] == "orca")
    erwartet = [] if "--titel" in argv else [("ticket", "2700", None, None, None)]
    assert [c for c in w.log if c[0] != "orca"] == erwartet
    assert w.effects == [] and not w.basis_dir.exists()


def test_auf_bestandsordner_bricht_ohne_eltern_selektor_nicht_ab(auf_welt, capsys):
    """Ohne Neuanlage gibt es kein `create`; der Selektor wird nur lesend fuer `Starter-Ticket:`
    bestimmt (E7.11k) und sein Fehlen ist eine WARNUNG, kein Abbruch."""
    w = auf_welt
    assert ot.main(["auf", "2700"], naht=w) == 0
    w.log.clear()
    w.starter_agenten = []
    w.laufende = [{"orcaSessionId": "kind-1", "state": "working"}]
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert len(orca_calls(w, "agent", "list")) == 1 and orca_calls(w, "worktree", "create") == []
    warnung = capsys.readouterr().out.splitlines()[-1].split("WARNUNG: ", 1)[1]
    assert "Starter-Nummer nicht bestimmbar" in warnung and "nichts geaendert" not in warnung


def test_alle_pruefen_meldet_fortschritt_je_ordner_ohne_fetch(welt, capsys):
    welt.ziele.append((welt.caller.parent / "detached", "fremder-zweig"))
    assert ot.main(["ende", "--alle-pruefen"], naht=welt) == 0
    err = capsys.readouterr().err
    assert "[1/2] pruefe" in err and "[2/2] pruefe" in err and " s)" in err
    assert not any(c[0:2] == ("git", "fetch") for c in welt.calls)


def test_alle_pruefen_nummeriert_nur_gepruefte_und_eigener_ordner_mit_urteil(welt, capsys):
    """Einwand 5: der Hauptordner zaehlt nicht mit; der eigene Ordner bekommt Fortschrittszeile
    und Urteil wie jeder andere."""
    welt.ziele = [(welt.caller, "ticket/2222-eigener"), (welt.target, welt.zweig),
                  (welt.caller.parent / "mainordner", "main"),
                  (welt.caller.parent / "detached", "fremder-zweig")]
    assert ot.main(["ende", "--alle-pruefen"], naht=welt) == 0
    err = capsys.readouterr().err
    zeilen = err.splitlines()
    assert f"[1/3] pruefe {welt.caller} ..." in zeilen[0]
    assert "    eigener Ordner, bleibt stehen (" in zeilen[1] and zeilen[1].endswith(" s)")
    assert f"[2/3] pruefe {welt.target} ..." in zeilen[2]
    assert "[4/" not in err  # der Hauptordner (`main`) ist uebersprungen und unnummeriert
    assert not any(c[0:2] == ("git", "fetch") for c in welt.calls)


def test_alle_pruefen_wirkend_meldet_fortschritt(welt, capsys):
    """Einwand 5: auch der wirkende Sammel-Lauf bekommt dieselben Lebenszeichen."""
    welt.state = "CLOSED"
    assert ot.main(["ende", "--alle-pruefen", "--sammel-wort", "Liste freigegeben",
                    "--tickets", "2118"], naht=welt) == 0
    err = capsys.readouterr().err
    assert "[1/1] pruefe" in err and "    raeumbar (" in err and err.rstrip().endswith("s)")
    assert not welt.target.exists()  # der Lauf war wirkend, nicht nur lesend


# --- E7.11e: `lage` - Orca-Zustand je offenem Ticket, ausschliesslich ersetzte Naht ------------------------------

class FakeLage:
    """Fake-Naht fuer `lage`: nur die Orca-/gh-Grenze ersetzt; `sitzungen_im`/`sitzung_offen` sind die
    echten `Naht`-Methoden (so laeuft `agenten_aus` mit ihrer strengen Vollstaendigkeits-Pruefung mit)."""

    def __init__(self):
        self.worktrees = []
        self.truncated = False
        self.agenten = {}
        self.shows = {}
        self.tickets = []
        self.aufrufe = []
        self.worktree_fehler = None
        self.gh_fehler = None
        self.ausgelassen = []          # omittedHostIds der lokalen Liste
        self.selektoren = []           # omittedHostSelectors der lokalen Liste
        self.fremd = {}                # Selektor-Name -> Antwort-Felder von `worktree list --environment`
        self.fremd_fehler = None

    def werkstuecke(self, nr):
        return []

    def orca(self, *args):
        self.aufrufe.append(("orca", *args))
        if self.worktree_fehler is not None and args[:2] == ("worktree", "list"):
            raise ot.OrcaAusfall(self.worktree_fehler)
        if args[:3] == ("worktree", "list", "--environment"):
            if self.fremd_fehler is not None:
                raise ot.OrcaAusfall(self.fremd_fehler)
            antwort = {"worktrees": [], "truncated": False, "hostScope": {"omittedHostIds": []}}
            antwort.update(self.fremd[args[3]])
            return antwort
        if args[:2] == ("worktree", "list"):
            scope = {"omittedHostIds": list(self.ausgelassen)}
            if self.selektoren:
                scope["omittedHostSelectors"] = list(self.selektoren)
            return {"worktrees": list(self.worktrees), "truncated": self.truncated,
                    "hostScope": scope}
        if args[:2] == ("agent", "list"):
            umgebung = ("--environment", args[3]) if args[2] == "--environment" else ()
            pfad = args[2 + len(umgebung) + 1][len("path:"):]
            return {"agents": list(self.agenten.get(pfad, [])), "truncated": False,
                    "hostScope": {"omittedHostIds": []}}
        if args[:2] == ("agent", "show"):
            sid = args[-1][len("orca_session_id:"):]
            return self.shows[sid]
        raise AssertionError(args)

    def gh(self, *args):
        if args[:2] == ("repo", "view"):                      # #6506: Namensabfrage vor der PR-Suche
            return json.dumps({"nameWithOwner": args[2] if args[2] != "--json" else "Hans-Henschel/kalter-stern"})
        self.aufrufe.append(("gh", *args))
        if self.gh_fehler is not None:
            raise ot.Abbruch(self.gh_fehler)
        assert args[:3] == ("issue", "list", "--state")
        return json.dumps(self.tickets)


@pytest.fixture
def lage_welt(monkeypatch):
    w = FakeLage()
    # echte Sitzungs-/Chat-Logik der Naht (agenten_aus, chat_offen) auf dem Fake
    monkeypatch.setattr(FakeLage, "sitzungen_im", ot.Naht.sitzungen_im, raising=False)
    monkeypatch.setattr(FakeLage, "sitzung_offen", ot.Naht.sitzung_offen, raising=False)
    return w


def ordner_mit(w, nr, agents, *, zweig=None):
    pfad = f"X:/worktrees/{nr}"
    w.worktrees.append({"id": "r::" + pfad, "path": pfad,
                        "branch": "refs/heads/" + (zweig or f"ticket/{nr}-kurz")})
    w.agenten[pfad] = agents
    return pfad


def test_lage_arbeitet_fertig_geschlossen_in_einer_ausgabe(lage_welt, capsys):
    """Beispiel 23: zwei offene Tickets - eines arbeitet, eines hat einen geschlossenen Chat; je
    Ticket eine Zeile mit Nummer, Zustand und Marke."""
    w = lage_welt
    p1 = ordner_mit(w, 2700, [{"orcaSessionId": "s1", "state": "working",
                               "updatedAt": 2, "lastAssistantMessage": "ZWISCHENSTAND: baue"}])
    ordner_mit(w, 2701, [{"orcaSessionId": "s2", "state": "done", "updatedAt": 3,
                          "lastAssistantMessage": None}])
    w.shows = {"s2": {"places": []}}
    w.tickets = [{"number": 2700, "labels": [{"name": "laeuft"}]},
                 {"number": 2701, "labels": [{"name": "laeuft"}]}]
    assert ot.main(["lage"], naht=w) == 0
    zeilen = capsys.readouterr().out.splitlines()
    assert zeilen == ["#2700 · arbeitet · ZWISCHENSTAND", "#2701 · geschlossen · -"]
    # je Ordner der path:-Selektor; kein Schreibaufruf
    assert ("orca", "agent", "list", "--worktree", "path:" + p1) in w.aufrufe
    # nur lesende Orca-Aufrufe (`worktree list`, `agent list`, `agent show`)
    lesend = {("worktree", "list"), ("agent", "list"), ("agent", "show")}
    assert all(a[1:3] in lesend for a in w.aufrufe if a[0] == "orca")


def test_lage_fertig_ist_done_mit_offenem_chat(lage_welt, capsys):
    w = lage_welt
    ordner_mit(w, 2702, [{"orcaSessionId": "s3", "state": "done", "updatedAt": 1,
                          "lastAssistantMessage": "FERTIG: gelandet"}])
    w.shows = {"s3": {"places": [{"orcaSessionId": "s3"}]}}
    w.tickets = [{"number": 2702, "labels": []}]
    assert ot.main(["lage"], naht=w) == 0
    assert capsys.readouterr().out.strip() == "#2702 · fertig · FERTIG · Marke laeuft fehlt"


def test_lage_marke_kommt_von_der_juengsten_meldung(lage_welt, capsys):
    """F9: `lastAssistantMessage` der juengsten Sitzung (updatedAt) traegt die Marke; Markdown-Zeichen
    davor sind erlaubt (`ruhe.marke_von`), die Marke steht aber nur am Anfang."""
    w = lage_welt
    ordner_mit(w, 2703, [
        {"orcaSessionId": "alt", "state": "done", "updatedAt": 10,
         "lastAssistantMessage": "ZWISCHENSTAND: alt"},
        {"orcaSessionId": "neu", "state": "done", "updatedAt": 20,
         "lastAssistantMessage": "**BLOCKER:** Zugang fehlt"},
    ])
    w.shows = {"alt": {"places": [{"orcaSessionId": "alt"}]},
               "neu": {"places": [{"orcaSessionId": "neu"}]}}
    w.tickets = [{"number": 2703, "labels": [{"name": "laeuft"}]}]
    assert ot.main(["lage"], naht=w) == 0
    assert capsys.readouterr().out.strip() == "#2703 · fertig · BLOCKER"


def test_lage_marke_aus_juengster_meldung_ueber_alle_zustaende(lage_welt, capsys):
    """Einwand 1 (Audit 5b9f6030a67d): der Zustand folgt weiter dem Rang, die Marke kommt aber vom
    Anfang der letzten Meldung ueber ALLE Sitzungen des Ordners - hier von der juengeren fertigen
    (`done`, Chat zu) Sitzung; der alte Weg haette die Marke nur unter dem ranghoechsten Zustand
    gesucht und "ZWISCHENSTAND" der aelteren arbeitenden Sitzung gezeigt."""
    w = lage_welt
    ordner_mit(w, 2712, [
        {"orcaSessionId": "alt", "state": "working", "updatedAt": 10,
         "lastAssistantMessage": "ZWISCHENSTAND: baue"},
        {"orcaSessionId": "neu", "state": "done", "updatedAt": 20,
         "lastAssistantMessage": "FERTIG: gelandet"},
    ])
    w.shows = {"neu": {"places": []}}
    w.tickets = [{"number": 2712, "labels": [{"name": "laeuft"}]}]
    assert ot.main(["lage"], naht=w) == 0
    assert capsys.readouterr().out.strip() == "#2712 · arbeitet · FERTIG"


def test_lage_unbekannt_ohne_listeneintrag_ist_nicht_geschlossen(lage_welt, capsys):
    """M22: ein fehlender Listeneintrag heisst "unbekannt (keine Sitzung gelistet)", nie
    "geschlossen"; ebenso fehlende Sitzungs-Id und unbekannter Zustand - je Ticket, kein Abbruch."""
    w = lage_welt
    ordner_mit(w, 2704, [])                                     # keine Sitzung gelistet
    ordner_mit(w, 2705, [{"state": "done"}])                     # Id fehlt
    ordner_mit(w, 2706, [{"orcaSessionId": "y", "state": "fertig"}])  # Zustand unbekannt
    w.tickets = [{"number": n, "labels": []} for n in (2704, 2705, 2706)]
    assert ot.main(["lage"], naht=w) == 0
    zeilen = capsys.readouterr().out.splitlines()
    assert zeilen == [
        "#2704 · unbekannt (keine Sitzung gelistet) · - · Marke laeuft fehlt",
        ("#2705 · unbekannt (Sitzung ohne Id: Sitzungs-Id fehlt, Chat-Zustand nicht pruefbar) · - "
         "· Marke laeuft fehlt"),
        "#2706 · unbekannt (Sitzung y: unbekannter Zustand 'fertig') · - · Marke laeuft fehlt",
    ]


def test_lage_ticket_ohne_ordner_und_marke_ohne_ordner(lage_welt, capsys):
    """Kein Ticket-Ordner in Orca heisst "unbekannt (kein Ticket-Ordner in Orca)"; die Marke `laeuft`
    ohne Ordner wird ausdruecklich genannt (kein stilles Weglassen)."""
    w = lage_welt
    w.tickets = [{"number": 2707, "labels": [{"name": "laeuft"}]},
                 {"number": 2708, "labels": []}]
    assert ot.main(["lage"], naht=w) == 0
    assert capsys.readouterr().out.splitlines() == [
        "#2707 · unbekannt (kein Ticket-Ordner in Orca) · - · Marke laeuft ohne Ticket-Ordner",
        "#2708 · unbekannt (kein Ticket-Ordner in Orca) · -",
    ]


def _razer_welt(w):
    """Lokal #2700 (arbeitet); Zweitrechner `razer` ist ausgelassen und fuehrt #2701."""
    ordner_mit(w, 2700, [{"orcaSessionId": "s1", "state": "working", "updatedAt": 2,
                          "lastAssistantMessage": "ZWISCHENSTAND: baue"}])
    w.ausgelassen = ["runtime:8b1cf16a"]
    w.selektoren = [{"hostId": "runtime:8b1cf16a", "selector": "--environment razer"}]
    fremd = {"id": "r::C:/razer/2701", "path": "C:/razer/2701", "branch": "refs/heads/ticket/2701-kurz"}
    w.agenten["C:/razer/2701"] = [{"orcaSessionId": "s2", "state": "working", "updatedAt": 3,
                                   "lastAssistantMessage": "FERTIG: ok"}]
    w.fremd = {"razer": {"worktrees": [fremd]}}
    w.tickets = [{"number": 2700, "labels": [{"name": "laeuft"}]},
                 {"number": 2701, "labels": [{"name": "laeuft"}]}]


def _t5325_zwei_rechner(w):
    _razer_welt(w)
    w.ausgelassen.insert(0, "mini-id")
    w.selektoren.insert(0, {"hostId": "mini-id", "selector": "--environment hans-mini"})
    klon = {"id": "klon", "hostId": "local", "path": "C:/ks/Bau_System", "branch": "main"}
    w.fremd["hans-mini"] = {"worktrees": [dict(klon)]}
    w.fremd["razer"]["worktrees"].append(dict(klon))


def test_t5325_lage_gleicher_klon_pfad_auf_zwei_rechnern(lage_welt, capsys):
    """Faengt Gesamt-Abbruch durch identische Hauptklone, nicht nur Nachladen wie #3347."""
    w = lage_welt
    _t5325_zwei_rechner(w)
    assert ot.main(["lage"], naht=w) == 0
    assert capsys.readouterr().out.splitlines() == [
        "#2700 · arbeitet · ZWISCHENSTAND", "#2701 · arbeitet · FERTIG"]


def test_t5325_lage_gleicher_ticket_pfad_fragt_richtigen_rechner(lage_welt, capsys, monkeypatch):
    """Faengt falsche Herkunft bei Pfad-Kollision; prueft auch echte Mehrdeutigkeit."""
    w = lage_welt
    _t5325_zwei_rechner(w)
    fremd = w.fremd["razer"]["worktrees"][0]
    w.fremd["hans-mini"]["worktrees"] = [dict(fremd, branch="main")]
    # Kein lokaler Snapshot fuer fremde Eintraege; lokal #2700 hat keinen Snapshot.
    snapshots = []
    monkeypatch.setattr(ot, "selbst_snapshot", lambda p: snapshots.append(p))
    assert ot.main(["lage"], naht=w) == 0
    assert "#2701 · arbeitet · FERTIG" in capsys.readouterr().out
    listen = [a for a in w.aufrufe if a[:3] == ("orca", "agent", "list")]
    assert ("orca", "agent", "list", "--environment", "razer", "--worktree",
            "path:" + fremd["path"]) in listen
    assert not any("hans-mini" in a for a in listen)
    assert len(snapshots) == 1
    w.fremd["hans-mini"]["worktrees"][0]["branch"] = fremd["branch"]
    assert ot.main(["lage"], naht=w) == 0
    assert "#2701 · unbekannt (2 Ticket-Ordner in Orca, nicht eindeutig)" in capsys.readouterr().out


@pytest.mark.parametrize("reihenfolge", [(0, 1), (1, 0), (0, 1, 2), (2, 1, 0)])
def test_5994_lage_zweiter_arbeitsbereich_laeuft_durch(lage_welt, capsys, reihenfolge):
    """Mehrere Arbeitsbereiche eines Hauptordners lassen alle Ticket-Zeilen stehen."""
    w = lage_welt
    _razer_welt(w)
    umgebung = next(iter(w.fremd))
    basis = {"repoId": "beispiel-repo", "path": "C:/beispiel/projekt", "branch": None}
    arbeitsbereiche = [dict(basis), dict(basis, id="beispiel::workspace:eins"),
                      dict(basis, id="beispiel::workspace:zwei")]
    erwartet = [arbeitsbereiche[i] for i in reihenfolge]
    w.fremd[umgebung]["worktrees"].extend(erwartet)
    assert ot.main(["lage"], naht=w) == 0
    assert capsys.readouterr().out.splitlines() == [
        "#2700 · arbeitet · ZWISCHENSTAND", "#2701 · arbeitet · FERTIG"]
    eintraege, herkunft, luecken = ot.lage_eintraege(w, "unvollstaendig")
    assert not luecken
    assert len(eintraege) == 2 + len(erwartet)
    for original, erhalten in zip(erwartet, eintraege[-len(erwartet):]):
        assert erhalten is original
        assert herkunft.selektor(erhalten) == ("--environment", umgebung)


def test_5994_ordnerlos_zweiter_arbeitsbereich_sperrt_nicht(lage_welt):
    """Ein Hauptordner-Doppel darf die ordnerlose Vollsicht nicht sperren."""
    w = lage_welt
    _razer_welt(w)
    umgebung = next(iter(w.fremd))
    basis = {"repoId": "beispiel-repo", "path": "C:/beispiel/projekt", "branch": ""}
    w.fremd[umgebung]["worktrees"].extend([
        dict(basis, id="beispiel"), dict(basis, id="beispiel::workspace:eins")])
    assert ot.ordnerlos_pruefen(w, "9999", "ruhen") is None
    assert ("orca", "worktree", "list", "--environment", umgebung) in w.aufrufe
    with pytest.raises(ot.Abbruch, match=f"Ordner liegt am Rechner {umgebung}"):
        ot.ordnerlos_pruefen(w, "2701", "ruhen")


@pytest.mark.parametrize("variante", ["andere_repoId", "zwei_ohne_kennung", "ohne_repoId",
                                    "ticket_zweig", "ziffern_ordner", "drittes_doppel",
                                    "repoId_kein_text", "repoId_leer", "ticket_zweig_kurz",
                                    "id_kein_text", "branch_kein_text", "ziffern_ordner_punkt"])
def test_5994_lage_echtes_doppel_bricht_ab(lage_welt, capsys, variante):
    """Die Arbeitsbereich-Ausnahme laesst weder echte Doppel noch Ticket-Doppel durch."""
    w = lage_welt
    _razer_welt(w)
    umgebung = next(iter(w.fremd))
    basis = {"repoId": "beispiel-repo", "path": "C:/beispiel/projekt", "branch": ""}
    eintraege = [dict(basis, id="beispiel"), dict(basis, id="beispiel::workspace:eins")]
    if variante == "andere_repoId":
        eintraege[1]["repoId"] = "anderes-beispiel-repo"
    elif variante == "id_kein_text":
        eintraege[0]["id"] = 123
    elif variante == "branch_kein_text":
        eintraege[0]["branch"] = 123
    elif variante == "zwei_ohne_kennung":
        eintraege[1].pop("id")
    elif variante == "ohne_repoId":
        eintraege[1].pop("repoId")
    elif variante in ("ticket_zweig", "ticket_zweig_kurz"):
        eintraege[1]["branch"] = ("refs/heads/" if variante == "ticket_zweig" else "") + "ticket/5994-kurz"
    elif variante in ("ziffern_ordner", "ziffern_ordner_punkt"):
        for e in eintraege:
            e["path"] = "C:/beispiel/5994/." if variante == "ziffern_ordner_punkt" else "C:/beispiel/5994"
    elif variante == "drittes_doppel":
        eintraege.append(dict(basis, id="zweiter-ohne-kennung"))
    elif variante == "repoId_kein_text":
        for e in eintraege:
            e["repoId"] = 123
    elif variante == "repoId_leer":
        for e in eintraege:
            e["repoId"] = ""
    w.fremd[umgebung]["worktrees"].extend(eintraege)
    assert ot.main(["lage"], naht=w) == 1
    ausgabe = capsys.readouterr()
    assert not ausgabe.out
    assert (f"Pfad {eintraege[-1]['path']} steht doppelt in der Liste von Host "
            f"{w.ausgelassen[0]}; Zuordnung nicht eindeutig") in ausgabe.err


def test_t5325_lage_doppelter_pfad_in_einer_liste_bricht_ab(lage_welt, capsys):
    """Absicherung: eine einzelne Fremd-Liste bleibt bei Pfad-Doppelung unlesbar."""
    w = lage_welt
    _razer_welt(w)
    w.fremd["razer"]["worktrees"] *= 2
    assert ot.main(["lage"], naht=w) == 1
    fehler = capsys.readouterr().err
    assert "Host runtime:8b1cf16a" in fehler
    assert "steht doppelt in der Liste von Host" in fehler
    assert "C:/razer/2701" in fehler
    assert "mehreren Hosts" not in fehler


@pytest.mark.parametrize("variante", ["local", "ohne_hostIds", "ohne_local", "truncated",
                                    "hostIds_keine_liste", "ohne_omittedHostIds",
                                    "ohne_agents", "ohne_truncated", "ohne_hostScope"])
def test_t5325_lage_fremder_zustand_trotz_spiegel_hosts(lage_welt, capsys, monkeypatch, variante):
    """Echter lage-Weg: Spiegel-Hosts duerfen den Zustand nur bei belegter Selbstsicht verdecken."""
    w = lage_welt
    _t5325_zwei_rechner(w)
    original = w.orca

    def orca(*args):
        daten = original(*args)
        if args[:4] == ("agent", "list", "--environment", "razer"):
            scope = {"omittedHostIds": ["mini-id", "pc-id"], "hostIds": ["local"]}
            daten["hostScope"] = scope
            if variante == "ohne_hostIds":
                del scope["hostIds"]
            elif variante == "ohne_local":
                scope["hostIds"] = ["mini-id"]
            elif variante == "truncated":
                daten["truncated"] = True
            elif variante == "hostIds_keine_liste":
                scope["hostIds"] = "local"
            elif variante == "ohne_omittedHostIds":
                del scope["omittedHostIds"]
            elif variante.startswith("ohne_"):
                del daten[variante[len("ohne_"):]]
        return daten

    monkeypatch.setattr(w, "orca", orca)
    # Schritt 2: Fremde Schemafehler muessen unabhaengig von ihrer Textlaenge Exit 3 liefern.
    assert ot.main(["lage"], naht=w) == (0 if variante == "local" else ot.EXIT_LAGE_UNVOLLSTAENDIG)
    aus = capsys.readouterr()
    assert ("WARNUNG" in aus.err) == (variante != "local")
    zeilen = [z for z in aus.out.splitlines() if not z.startswith("UNVOLLSTAENDIG")]
    assert zeilen[0] == "#2700 · arbeitet · ZWISCHENSTAND"
    if variante == "local":
        assert zeilen[1] == "#2701 · arbeitet · FERTIG"
    else:
        assert zeilen[1].startswith("#2701 · unbekannt (Sitzungsliste unlesbar:")
    assert ("orca", "agent", "list", "--environment", "razer", "--worktree",
            "path:C:/razer/2701") in w.aufrufe


def test_t5325_lokale_sitzungsliste_mit_ausgelassenen_hosts_bleibt_streng(lage_welt, monkeypatch):
    """Ohne Selektor ersetzt hostIds=['local'] keinen lokalen Ordner-Beleg."""
    w = lage_welt
    original = w.orca

    def orca(*args):
        daten = original(*args)
        if args[:2] == ("agent", "list"):
            daten["hostScope"] = {"omittedHostIds": ["mini-id"], "hostIds": ["local"]}
        return daten

    monkeypatch.setattr(w, "orca", orca)
    with pytest.raises(ot.Abbruch, match=r"hostScope.omittedHostIds ist nicht leer"):
        w.sitzungen_im("C:/razer/2701")
    assert ("orca", "worktree", "list") in w.aufrufe


def test_t5325_fund1_fremd_liste_mit_weiteren_hosts_bricht_ab(lage_welt, capsys):
    """Fehler: eine Nachlade-Liste vermischt Rechner statt nur den gefragten zu fuehren."""
    w = lage_welt
    _razer_welt(w)
    w.fremd["razer"]["hostScope"] = {
        "omittedHostIds": [], "hostIds": ["local", "mini-id"]}
    assert ot.main(["lage"], naht=w) == 1
    aus = capsys.readouterr()
    assert aus.out == ""
    assert "Host runtime:8b1cf16a" in aus.err and "hostScope.hostIds" in aus.err


def test_t5325_fund1_gleicher_selektor_zweimal_bricht_ab(lage_welt, capsys):
    """Fehler: zwei ausgelassene Host-Ids laden denselben Rechner doppelt."""
    w = lage_welt
    _t5325_zwei_rechner(w)
    w.selektoren[0]["selector"] = "--environment razer"
    assert ot.main(["lage"], naht=w) == 1
    aus = capsys.readouterr()
    assert aus.out == ""
    assert all(text in aus.err for text in ("mini-id", "runtime:8b1cf16a", "razer"))


@pytest.mark.parametrize("ausgelassen", [[], ["pc-id"]])
def test_t5325_fund2_sitzungsliste_mit_weiteren_hosts_ist_unlesbar(
        lage_welt, capsys, monkeypatch, ausgelassen):
    """Fehler: Mehrrechner-Sitzungsliste wird mit und ohne Spiegel-Hosts akzeptiert."""
    w = lage_welt
    _razer_welt(w)
    original = w.orca

    def orca(*args):
        daten = original(*args)
        if args[:4] == ("agent", "list", "--environment", "razer"):
            daten["hostScope"] = {"omittedHostIds": ausgelassen,
                                  "hostIds": ["local", "mini-id"]}
        return daten

    monkeypatch.setattr(w, "orca", orca)
    # Schritt 2: Auch kurze Schemafehler sind unvollstaendig, nicht mehr Exit 0.
    assert ot.main(["lage"], naht=w) == ot.EXIT_LAGE_UNVOLLSTAENDIG
    aus = capsys.readouterr()
    zeilen = [z for z in aus.out.splitlines() if not z.startswith("UNVOLLSTAENDIG")]
    assert zeilen[0] == "#2700 · arbeitet · ZWISCHENSTAND"
    assert zeilen[1].startswith("#2701 · unbekannt (Sitzungsliste unlesbar:")
    assert "hostScope.hostIds" in zeilen[1]
    assert "WARNUNG" in aus.err and "hostScope.hostIds" in aus.err


@pytest.mark.parametrize("abfrage", ["list", "show"])
def test_t5325_fund3_ausfall_einer_fremd_abfrage_trifft_nur_dieses_ticket(
        lage_welt, capsys, monkeypatch, abfrage):
    """Fehler: fremder agent-list/show-Ausfall verwirft auch die lokale Lage."""
    w = lage_welt
    _razer_welt(w)
    w.agenten["C:/razer/2701"][0]["state"] = "done"
    original = w.orca

    def orca(*args):
        if args[:4] == ("agent", abfrage, "--environment", "razer"):
            raise ot.OrcaAusfall("remote_session_unavailable")
        return original(*args)

    monkeypatch.setattr(w, "orca", orca)
    assert ot.main(["lage"], naht=w) == ot.EXIT_LAGE_UNVOLLSTAENDIG
    aus = capsys.readouterr()
    zeilen = aus.out.splitlines()
    assert zeilen[0].startswith("UNVOLLSTAENDIG")
    assert zeilen[-1].startswith("UNVOLLSTAENDIG")
    assert zeilen[1] == "#2700 · arbeitet · ZWISCHENSTAND"
    assert zeilen[2].startswith("#2701 · unbekannt (")
    assert "razer" in zeilen[2] and "remote_session_unavailable" in zeilen[2]
    assert len(zeilen) == 4
    assert all(text in aus.err for text in
               ("WARNUNG", "razer", "2701", "remote_session_unavailable"))
    # Derselbe Fehler lokal bleibt hart; keine teilweise Lage ausgeben.
    def lokal_ausfall(*args):
        if args[:2] == ("agent", abfrage) and "--environment" not in args:
            raise ot.OrcaAusfall("local_session_unavailable")
        return original(*args)

    w.agenten["X:/worktrees/2700"][0]["state"] = "done"
    monkeypatch.setattr(w, "orca", lokal_ausfall)
    assert ot.main(["lage"], naht=w) == 1
    lokal = capsys.readouterr()
    assert lokal.out == ""
    assert "Orca nicht erreichbar: local_session_unavailable" in lokal.err


def test_t5325_herkunft_unbekannter_eintrag_ist_laut(lage_welt):
    """Fehler: eine nicht registrierte Kopie gilt still als lokal (auch ohne Fremdhosts)."""
    w = lage_welt
    ordner_mit(w, 2700, [])
    for fern in (False, True):
        if fern:
            _razer_welt(w)
        eintraege, herkunft, _ = ot.lage_eintraege(w, "unvollstaendig")
        with pytest.raises(ot.Abbruch, match="Herkunft"):
            ot._ticket_eintraege([dict(eintraege[0])], w.werkstuecke, herkunft)
        assert herkunft.selektor(eintraege[0]) == ()
        assert not isinstance(herkunft, dict) and not hasattr(herkunft, "get")
        # Die oeffentliche Auswahl ohne Herkunft behaelt ihren bisherigen Vertrag.
        assert "2700" in ot.ticket_ordner([dict(eintraege[0])], w.werkstuecke)


def test_t5325_ordnerlos_fremder_ordner_sperrt_trotz_hostid_local(lage_welt):
    """Fehler: Pfad-Lookup findet keine Herkunft und vertraut fremdem hostId=local."""
    w = lage_welt
    _razer_welt(w)
    w.fremd["razer"]["worktrees"][0]["hostId"] = "local"
    with pytest.raises(ot.Abbruch, match="Ordner liegt am Rechner razer"):
        ot.ordnerlos_pruefen(w, "2701", "ende")


def test_t5325_ordnerlos_gleicher_klon_pfad_auf_zwei_rechnern(lage_welt):
    """Absicherung: gleiche Hauptklon-Pfade sind kein Hindernis fuer die Vollsicht."""
    w = lage_welt
    _t5325_zwei_rechner(w)
    ot.ordnerlos_pruefen(w, "9999", "ruhen")
    assert ("orca", "worktree", "list", "--environment", "hans-mini") in w.aufrufe
    assert ("orca", "worktree", "list", "--environment", "razer") in w.aufrufe


@pytest.mark.parametrize("fehlerklasse", [ot.OrcaAusfall, ot.Abbruch])
def test_t5325_lage_mehrzeiliger_fremd_fehler_bleibt_eine_zeile(
        lage_welt, capsys, monkeypatch, fehlerklasse):
    """Fehler: JSON/Schema-Fehler zerreisst stdout; voller Grund gehoert nur nach stderr."""
    w = lage_welt
    _razer_welt(w)
    grund = 'orca agent list: Exit 1:\n' + json.dumps({
        "error": {"code": "remote_runtime_unavailable", "message": "lang " * 80}}, indent=2)
    original = w.orca

    def orca(*args):
        if args[:4] == ("agent", "list", "--environment", "razer"):
            raise fehlerklasse(grund)
        return original(*args)

    monkeypatch.setattr(w, "orca", orca)
    ot.main(["lage"], naht=w)
    aus = capsys.readouterr()
    ticketzeilen = [z for z in aus.out.splitlines() if not z.startswith("UNVOLLSTAENDIG")]
    assert len(ticketzeilen) == 2
    assert ticketzeilen[0] == "#2700 · arbeitet · ZWISCHENSTAND"
    assert ticketzeilen[1].startswith("#2701 · unbekannt (")
    assert "…" in ticketzeilen[1] and ticketzeilen[1].endswith(" · -")
    assert len(ticketzeilen[1]) <= 260  # 200 Zeichen Grund plus Ticket-/Host-/Spaltenrahmen.
    assert grund in aus.err and grund not in aus.out


@pytest.mark.parametrize("abfrage", ["list", "show"])
@pytest.mark.parametrize("grund", ["kaputt", "lang " * 80, "erste Zeile\nzweite Zeile"])
def test_t5325_lage_fremd_unlesbar_ist_immer_unvollstaendig(
        lage_welt, capsys, monkeypatch, abfrage, grund):
    """Fehlerart statt Textlaenge entscheidet ueber den unvollstaendigen Fremdzustand."""
    w = lage_welt
    _razer_welt(w)
    w.agenten["C:/razer/2701"][0]["state"] = "done"
    original = w.orca

    def orca(*args):
        if args[:4] == ("agent", abfrage, "--environment", "razer"):
            raise ot.Abbruch(grund)
        return original(*args)

    monkeypatch.setattr(w, "orca", orca)
    assert ot.main(["lage"], naht=w) == ot.EXIT_LAGE_UNVOLLSTAENDIG
    aus = capsys.readouterr()
    assert "WARNUNG" in aus.err and grund in aus.err
    assert "#2700 · arbeitet · ZWISCHENSTAND" in aus.out
    assert len([z for z in aus.out.splitlines() if z.startswith("#2701 · unbekannt (")]) == 1
    # Keine Sitzung, kein Ordner und mehrere Ordner sind keine Lesefehler.
    monkeypatch.setattr(w, "orca", original)
    w.agenten["C:/razer/2701"] = []
    assert ot.main(["lage"], naht=w) == 0
    assert "WARNUNG" not in capsys.readouterr().err
    w.fremd["razer"]["worktrees"] = []
    assert ot.main(["lage"], naht=w) == 0
    assert "WARNUNG" not in capsys.readouterr().err
    w.fremd["razer"]["worktrees"] = [
        {"id": p, "path": p, "branch": "ticket/2701-kurz"}
        for p in ("C:/razer/a", "C:/razer/b")]
    assert ot.main(["lage"], naht=w) == 0
    assert "WARNUNG" not in capsys.readouterr().err


def test_t5325_doppelter_selektor_ausgeschalteter_rechner_bricht_nicht_ab(lage_welt):
    """Ein doppelter Selektor ohne zweite geladene Liste ist keine Mehrdeutigkeit."""
    w = lage_welt
    _t5325_zwei_rechner(w)
    w.selektoren[0]["selector"] = "--environment razer"
    w.fremd_fehler = "remote_runtime_unavailable"
    _, _, nicht_eingesehen = ot.lage_eintraege(w, "unvollstaendig")
    assert {h for h, _, _, _ in nicht_eingesehen} == {"mini-id", "runtime:8b1cf16a"}
    assert len(nicht_eingesehen) == 2
    assert all(art == "unerreichbar" and "remote_runtime_unavailable" in grund
               for _, _, grund, art in nicht_eingesehen)


def test_t5325_lage_ausgefallener_rechner_wird_nur_einmal_gefragt(
        lage_welt, monkeypatch):
    """Fehler: jedes weitere Ticket fragt den nach worktree list ausgefallenen Rechner erneut."""
    w = lage_welt
    _razer_welt(w)
    w.fremd["razer"]["worktrees"].append({
        "id": "r::C:/razer/2702", "path": "C:/razer/2702", "branch": "ticket/2702-kurz"})
    w.tickets.append({"number": 2702, "labels": [{"name": "laeuft"}]})
    original = w.orca
    abfragen = []
    # Die Naht setzt hier keine Zeitgrenze: nur echte Orca-Fehlercodes pruefen.
    ausfall = "remote_runtime_unavailable"

    def orca(*args):
        if args[:4] == ("agent", "list", "--environment", "razer"):
            abfragen.append(args)
            raise ot.OrcaAusfall(json.dumps({"error": {"code": ausfall}}))
        return original(*args)

    monkeypatch.setattr(w, "orca", orca)
    for lauf in (1, 2):
        zeilen, warnungen = ot.lage(w)
        assert len(abfragen) == lauf  # Nur im Lauf merken, kein dauerhaftes Sperren.
        assert zeilen[0] == "#2700 · arbeitet · ZWISCHENSTAND"
        assert all("unbekannt" in z for z in zeilen[1:])
        assert len(warnungen) == 1
        assert all(t in warnungen[0] for t in ("razer", "2701", "2702"))
    # Ein anderer Fehler gilt weiter nur fuer sein Ticket, nicht fuer den Rechner.
    ausfall = "remote_session_unavailable"
    abfragen.clear()
    _, warnungen = ot.lage(w)
    assert len(abfragen) == 2 and len(warnungen) == 2


def test_lage_laedt_ausgelassenen_fremd_host_ueber_selektor_nach(lage_welt, capsys):
    """#3347: omittedHostIds mit Selektor bricht `lage` nicht ab; lokale und Razer-Tickets erscheinen,
    der Razer-Ordner wird ueber `--environment razer` abgefragt."""
    w = lage_welt
    _razer_welt(w)
    assert ot.main(["lage"], naht=w) == 0
    assert capsys.readouterr().out.splitlines() == ["#2700 · arbeitet · ZWISCHENSTAND",
                                                    "#2701 · arbeitet · FERTIG"]
    assert ("orca", "worktree", "list", "--environment", "razer") in w.aufrufe
    assert ("orca", "agent", "list", "--environment", "razer", "--worktree",
            "path:C:/razer/2701") in w.aufrufe
    assert all(a[1] in ("worktree", "agent") and a[2] in ("list", "show") for a in w.aufrufe
               if a[0] == "orca")


def test_gl36_lage_nachlade_liste_mit_eigenen_ausgelassenen_hosts_laeuft(lage_welt, capsys):
    """Chef #867 (Ticket-Kommentar 7660887935): am Haupt-PC fuehrt die Nachlade-Liste von
    `--environment hans-mini` selbst ausgelassene Hosts (der PC und razer, je Perspektive andere
    Ids). Frueher brach `lage` deshalb ab ("Nachlade-Liste ... gekuerzt oder unvollstaendig"); die
    ausgelassenen Hosts einer Nachlade-Liste sind die Spiegel-Sicht dieses Rechners und werden
    hingenommen - mit Hinweis-Zeile, ohne Exit-Wechsel.
    Faengt nicht: das echte Orca-Schema an PC und mini (das ist der Abnahme-Lauf) und die
    Herzschlag-Zustellung."""
    w = lage_welt
    _razer_welt(w)
    w.fremd["razer"]["hostScope"] = {"omittedHostIds": ["runtime:406b6674", "runtime:11112222"]}
    assert ot.main(["lage"], naht=w) == 0
    aus = capsys.readouterr()
    assert aus.out.splitlines() == ["#2700 · arbeitet · ZWISCHENSTAND",
                                    "#2701 · arbeitet · FERTIG"]
    assert "Hinweis: Host runtime:8b1cf16a (--environment razer)" in aus.err
    assert "Spiegel-Sicht hingenommen" in aus.err
    assert all(h in aus.err for h in ("runtime:406b6674", "runtime:11112222"))
    assert "UNVOLLSTAENDIG" not in aus.out
    assert ("orca", "worktree", "list", "--environment", "razer") in w.aufrufe


# Ersetzt test_lage_ausgelassener_host_ohne_selektor_bricht_laut_ab (#867, Kommentar 7660887935): ohne Selektor ist der Host nicht eingesehen statt Abbruch.
def test_gl36_lage_host_ohne_selektor_ist_laut_unvollstaendig(lage_welt, capsys):
    """Chef #867 (Ticket-Kommentar 7660887935): am mini nennt Orca die beiden anderen Rechner ohne
    Selektor (`omittedHostSelectors` fehlt/None). Das ist kein Abbruch mehr: von hier sind die Hosts
    wirklich nicht einsehbar, ihre Tickets stehen wie bei einem unerreichbaren Host als `unbekannt`,
    die WARNUNG nennt Host und Grund, Exit 3 (nie 0 - sonst liest jemand die Liste als vollstaendig).
    Faengt nicht: das echte Orca-Schema am mini (Abnahme-Lauf) und die Herzschlag-Zustellung."""
    w = lage_welt
    _razer_welt(w)
    w.ausgelassen = ["runtime:hans-mini-pc", "runtime:hans-mini-razer"]
    w.selektoren = []
    assert ot.main(["lage"], naht=w) == 3
    aus = capsys.readouterr()
    zeilen = aus.out.splitlines()
    assert zeilen[0].startswith("UNVOLLSTAENDIG") and zeilen[-1].startswith("UNVOLLSTAENDIG")
    assert zeilen[1:-1] == [
        "#2700 · arbeitet · ZWISCHENSTAND",
        ("#2701 · unbekannt (Host runtime:hans-mini-pc nicht eingesehen (kein nutzbarer Selektor); "
         "Host runtime:hans-mini-razer nicht eingesehen (kein nutzbarer Selektor); "
         "Ordner kann dort liegen) · -"),
    ]
    assert "WARNUNG" in aus.err and "runtime:hans-mini-pc" in aus.err
    assert "kein nutzbarer Selektor" in aus.err and "ABBRUCH" not in aus.err


def test_gl36_lage_unlesbarer_selektor_bricht_laut_ab(lage_welt, capsys):
    """Audit d614afe8b1dc (Klasse Rand): der Docstring von `lage_eintraege` verspricht bei
    unlesbarem Selektor lauten Abbruch mit Host-Id; der Code nahm jeden Fall
    `selektor_umgebung(text) is None` als "kein-selektor" (Exit 3, still). Ein vorhandener,
    aber unparsebarer Selektor (hier `--environment=razer`, ein Token statt zwei) ist jetzt
    ein Abbruch; ein fehlender Selektor (None/kein Eintrag) bleibt "kein-selektor".
    Faengt nicht: das echte Orca-Schema an PC und mini (Abnahme-Lauf)."""
    w = lage_welt
    _razer_welt(w)
    w.selektoren = [{"hostId": "runtime:8b1cf16a", "selector": "--environment=razer"}]
    assert ot.main(["lage"], naht=w) == 1
    aus = capsys.readouterr()
    assert aus.out == ""
    assert "runtime:8b1cf16a" in aus.err
    assert "Unlesbarer Selektor" in aus.err
    assert "--environment=razer" in aus.err


@pytest.mark.parametrize("fremd", [
    {"truncated": True},
    {"hostScope": {}},          # omittedHostIds der Nachlade-Liste fehlt (Schema, #867)
])
def test_lage_gekuerzte_nachlade_liste_bricht_laut_ab(lage_welt, capsys, fremd):
    # #867: nur truncated/Schema der Nachlade-Liste brechen ab; die eigenen ausgelassenen Hosts der
    # Nachlade-Liste (Spiegel-Sicht) traegt test_gl36_lage_nachlade_liste_mit_eigenen_ausgelassenen_hosts_laeuft.
    w = lage_welt
    _razer_welt(w)
    w.fremd["razer"].update(fremd)
    assert ot.main(["lage"], naht=w) == 1
    aus = capsys.readouterr()
    assert aus.out == "" and "runtime:8b1cf16a" in aus.err and "Nachlade-Liste" in aus.err


def test_lage_fremd_host_nicht_erreichbar_ist_laut_unvollstaendig(lage_welt, capsys):
    """#3347 Runde 2: razer offline -> lokale Tickets normal, Ticket ohne Ordner `unbekannt (Host ...
    nicht erreichbar ...)`, Kopf/Fuss auf stdout, WARNUNG mit Host und Grund auf stderr, Exit 3."""
    w = lage_welt
    _razer_welt(w)
    w.fremd_fehler = "remote_runtime_unavailable"
    assert ot.main(["lage"], naht=w) == 3
    aus = capsys.readouterr()
    zeilen = aus.out.splitlines()
    assert zeilen[0].startswith("UNVOLLSTAENDIG") and zeilen[-1].startswith("UNVOLLSTAENDIG")
    assert zeilen[1:-1] == [
        "#2700 · arbeitet · ZWISCHENSTAND",
        ("#2701 · unbekannt (Host runtime:8b1cf16a (--environment razer) nicht erreichbar; "
         "Ordner kann dort liegen) · -"),
    ]
    assert "WARNUNG" in aus.err and "runtime:8b1cf16a" in aus.err and "remote_runtime_unavailable" in aus.err


def test_lage_orca_ausfall_nennt_grund_statt_leerer_liste(lage_welt, capsys):
    """Antwortet Orca nicht, steht ausdruecklich "Orca nicht erreichbar: <Grund>", Exit != 0, und es
    wird keine (leere) Liste ausgegeben."""
    w = lage_welt
    w.worktree_fehler = "orca: Exit 1: Verbindung abgelehnt"
    w.tickets = [{"number": 2700, "labels": []}]
    assert ot.main(["lage"], naht=w) == 1
    aus = capsys.readouterr()
    assert aus.out == ""
    assert aus.err.strip().startswith("Orca nicht erreichbar: orca: Exit 1: Verbindung abgelehnt")


def test_lage_naht_uebersetzt_orca_ausfall(monkeypatch, capsys):
    """Echte Naht: ein gescheiterter `orca`-Aufruf (Exit/kein JSON) erreicht `lage` als OrcaAusfall -
    kein Abbruch ueber eine halbe Lage."""
    n = ot.Naht()
    monkeypatch.setattr(n, "prozess", lambda *a, **k: (_ for _ in ()).throw(ot.Abbruch("Exit 127: orca fehlt")))
    assert ot.main(["lage"], naht=n) == 1
    err = capsys.readouterr().err
    assert "Orca nicht erreichbar: Exit 127: orca fehlt" in err


def _grenz_naht(monkeypatch, huelle):
    """Echte Naht mit gespielter Orca-Huelle: `huelle` liefert den rohen JSON-Text der
    vollstaendigen Umschlag-Antwort ({id, ok, result}; Beleg e7_10_f9_pull_probe.json)."""
    n = ot.Naht()
    monkeypatch.setattr(n, "werkstuecke", lambda nr: [])     # Platten-Suche: keine echte Ablage lesen
    monkeypatch.setattr(n, "prozess", lambda argv, cwd, erlaubt=(0,): SimpleNamespace(
        returncode=0, stdout=huelle(argv[1:]), stderr=""))
    return n


def _umschlag(inhalt):
    return json.dumps({"id": "e0", "ok": True, "result": inhalt})


def test_lage_ok_ohne_result_trifft_nur_dieses_ticket(monkeypatch, capsys):
    """Einwand 2 (Audit 5b9f6030a67d): `orca agent list` antwortet ok:true ohne `result` - an der
    echten Huelle ein benannter Abbruch (kein KeyError); `lage` zeigt nur dieses Ticket als
    "unbekannt (<Ursache>)", die Zeile des anderen Tickets steht."""
    def huelle(args):
        if args[:2] == ["worktree", "list"]:
            return _umschlag({"worktrees": [
                {"id": "r::X:/wt/2712", "path": "X:/wt/2712", "branch": "refs/heads/ticket/2712-kurz"},
                {"id": "r::X:/wt/2713", "path": "X:/wt/2713", "branch": "refs/heads/ticket/2713-kurz"}],
                "truncated": False, "hostScope": {"omittedHostIds": []}})
        assert args[:2] == ["agent", "list"]
        pfad = args[3][len("path:"):]
        if pfad.endswith("2712"):                      # ok:true ohne result
            return '{"id": "e1", "ok": true}'
        return _umschlag({"agents": [{"orcaSessionId": "w", "state": "working", "updatedAt": 1,
                                      "lastAssistantMessage": "ZWISCHENSTAND: laeuft"}],
                          "truncated": False, "hostScope": {"omittedHostIds": []}})
    n = _grenz_naht(monkeypatch, huelle)
    monkeypatch.setattr(n, "gh", lambda *a: json.dumps(
        [{"number": 2712, "labels": []}, {"number": 2713, "labels": []}]))
    assert ot.main(["lage"], naht=n) == 0
    zeilen = capsys.readouterr().out.splitlines()
    assert zeilen[0] == ("#2712 · unbekannt (Sitzungsliste unlesbar: orca agent list --worktree "
                         "path:X:/wt/2712: ok:true, aber result fehlt; Orca-Antwort-Schema pruefen)"
                         " · - · Marke laeuft fehlt")
    assert zeilen[1] == "#2713 · arbeitet · ZWISCHENSTAND · Marke laeuft fehlt"


def test_lage_ok_ohne_result_beim_chat_zustand_trifft_nur_dieses_ticket(monkeypatch, capsys):
    """Einwand 2, zweite Ticket-Naht: `orca agent show` antwortet ok:true ohne `result` - auch das
    bleibt je Ticket "unbekannt (<Ursache>)", die Nachbar-Zeile steht."""
    def huelle(args):
        if args[:2] == ["worktree", "list"]:
            return _umschlag({"worktrees": [
                {"id": "r::X:/wt/2714", "path": "X:/wt/2714", "branch": "refs/heads/ticket/2714-kurz"},
                {"id": "r::X:/wt/2715", "path": "X:/wt/2715", "branch": "refs/heads/ticket/2715-kurz"}],
                "truncated": False, "hostScope": {"omittedHostIds": []}})
        if args[:2] == ["agent", "list"]:
            pfad = args[3][len("path:"):]
            if pfad.endswith("2715"):                  # Nachbar: arbeitet, braucht kein agent show
                return _umschlag({"agents": [{"orcaSessionId": "w", "state": "working", "updatedAt": 1,
                                              "lastAssistantMessage": "ZWISCHENSTAND: laeuft"}],
                                  "truncated": False, "hostScope": {"omittedHostIds": []}})
            return _umschlag({"agents": [{"orcaSessionId": "d", "state": "done", "updatedAt": 1,
                                          "lastAssistantMessage": None}],
                              "truncated": False, "hostScope": {"omittedHostIds": []}})
        assert args[:2] == ["agent", "show"]
        sid = args[2][len("orca_session_id:"):]
        return '{"id": "e1", "ok": true}' if sid == "d" else _umschlag({"places": []})
    n = _grenz_naht(monkeypatch, huelle)
    monkeypatch.setattr(n, "gh", lambda *a: json.dumps(
        [{"number": 2714, "labels": []}, {"number": 2715, "labels": []}]))
    assert ot.main(["lage"], naht=n) == 0
    zeilen = capsys.readouterr().out.splitlines()
    assert zeilen[0] == ("#2714 · unbekannt (Sitzung d: Chat-Zustand nicht lesbar "
                         "(orca agent show orca_session_id:d: ok:true, aber result fehlt; "
                         "Orca-Antwort-Schema pruefen)) · - · Marke laeuft fehlt")
    assert zeilen[1] == "#2715 · arbeitet · ZWISCHENSTAND · Marke laeuft fehlt"


def test_orca_grenze_result_unbrauchbar_ist_benannt(monkeypatch):
    """Echte Huelle: `ok:true` mit unbrauchbarem `result` ist ein benannter `Abbruch`, `ok` fehlt
    oder ist nicht true (auch bei nicht-Objekt-Antwort) ist `OrcaAusfall` - nie ein stilles KeyError."""
    for roh, art, stueck in (
        ('{"id": "e1", "ok": true}', ot.Abbruch, "result fehlt"),
        ('{"id": "e1", "ok": true, "result": "kaputt"}', ot.Abbruch, "result ist str, weder Objekt noch Liste"),
        ('{"id": "e1", "ok": true, "result": null}', ot.Abbruch, "result ist NoneType, weder Objekt noch Liste"),
        ('{"id": "e1"}', ot.OrcaAusfall, "orca:"),
        ('[]', ot.OrcaAusfall, "orca: []"),
    ):
        n = _grenz_naht(monkeypatch, lambda args, roh=roh: roh)
        with pytest.raises(art, match=re.escape(stueck)):
            n.orca("agent", "list")


def test_lage_nicht_startbares_orca_ist_nicht_erreichbar(monkeypatch, capsys):
    """Fehlt das Programm (OSError aus `subprocess.run`), antwortet Orca ebenfalls nicht."""
    n = ot.Naht()

    def fehlt(*a, **k):
        raise FileNotFoundError("orca nicht gefunden")

    monkeypatch.setattr(n, "prozess", fehlt)
    assert ot.main(["lage"], naht=n) == 1
    aus = capsys.readouterr()
    assert aus.out == "" and "Orca nicht erreichbar: orca nicht gefunden" in aus.err


@pytest.mark.parametrize(("agents", "zeile"), [
    (["kaputt"], "#2710 · unbekannt (Sitzungseintrag unlesbar: kein Objekt) · -"),
    ([{"orcaSessionId": "a", "state": "working", "updatedAt": 1},
      {"orcaSessionId": "b", "state": "working"}],
     "#2710 · arbeitet · mehrdeutig (juengste Meldung nicht bestimmbar: updatedAt unlesbar)"),
])
def test_lage_unlesbares_feld_trifft_nur_dieses_ticket(lage_welt, capsys, agents, zeile):
    """Ein unlesbares Feld bleibt je Ticket: Einwand 1 (Audit 5b9f6030a67d) zeigt den Zustand
    weiter und weist nur die Marke als "mehrdeutig" aus, wenn bei mehreren Sitzungen das
    Zeitfeld `updatedAt` unlesbar ist; eine einzelne Sitzung braucht kein Zeitfeld."""
    w = lage_welt
    ordner_mit(w, 2710, agents)
    ordner_mit(w, 2711, [{"orcaSessionId": "c", "state": "working"}])
    w.tickets = [{"number": n, "labels": [{"name": "laeuft"}]} for n in (2710, 2711)]
    assert ot.main(["lage"], naht=w) == 0
    assert capsys.readouterr().out.splitlines() == [zeile, "#2711 · arbeitet · -"]


def test_lage_unlesbare_ticketliste_bricht_laut_ab(lage_welt, capsys):
    """Der gh-Weg ist ebenfalls lesend und laut: keine Liste ist nie eine leere Lage."""
    w = lage_welt
    w.gh_fehler = "gh kaputt"
    assert ot.main(["lage"], naht=w) == 1
    aus = capsys.readouterr()
    assert aus.out == "" and "ABBRUCH: gh kaputt" in aus.err


def test_lage_mehrere_ordner_je_ticket_ist_unbekannt(lage_welt, capsys):
    w = lage_welt
    ordner_mit(w, 2709, [{"orcaSessionId": "a", "state": "working"}], zweig="ticket/2709-a")
    ordner_mit(w, 2709, [{"orcaSessionId": "b", "state": "working"}], zweig="ticket/2709-b")
    w.tickets = [{"number": 2709, "labels": [{"name": "laeuft"}]}]
    assert ot.main(["lage"], naht=w) == 0
    assert capsys.readouterr().out.strip() == \
        "#2709 · unbekannt (2 Ticket-Ordner in Orca, nicht eindeutig) · -"


def test_lage_fuehrt_nur_ticket_zweige(lage_welt):
    """Der Hauptordner (`main`) und fremde Zweige erzeugen keinen Ticket-Eintrag."""
    w = lage_welt
    w.worktrees = [{"id": "r::main", "path": "X:/haupt", "branch": "refs/heads/main"},
                   {"id": "r::fremd", "path": "X:/fremd", "branch": "fremd-zweig"}]
    assert ot.ticket_ordner(w.worktrees, w.werkstuecke) == {}


# E7.11b: Ausgang B (M21b) - Legacy legt das Werkstueck an, Orca bekommt es nachtraeglich.
# Nur Prozess-/Legacy-Effekte ersetzt (V4); Ordnername `<nr>` ist Teil der Zusage.
class FakeFremdAuf(FakeAuf):
    def __init__(self, tmp_path, monkeypatch):
        super().__init__(tmp_path, monkeypatch)
        self.projekt_name = "spiel"
        self.issue["labels"] = [{"name": "projekt:spiel"}]
        self.ablage = tmp_path / "fremd"
        self.haupt = self.ablage / "spiel" / "_haupt"
        self.haupt.mkdir(parents=True)
        self.zweig = "ticket/2700-neuer-bau-test"
        self.fremd_repo = True               # Orca kennt die Grundkopie schon
        self.repo_sicht = "show"             # `repo add` meldet neu mit `hide` (M21)
        self.werkstueck_dir = None
        self.werkstueck_eintrag = None
        self.werkstueck_sichtbar = True      # False: Orca fuehrt den Ordner nicht
        self.werkstueck_fehler = False
        monkeypatch.setattr(self.legacy, "_ablage", lambda: self.ablage)
        monkeypatch.setattr(self.legacy, "_projekt_repo", lambda p: "owner/" + p)

    def grundkopie_pfad(self, projekt):
        if projekt == "ks-bau":      # V7 (#5280): `worktrees()` fragt immer auch den ks-bau-Klon; hier gibt es keinen
            return self.ablage / "ks-bau-nicht-vorhanden"
        if projekt == "kalter-stern":   # V7 (#5280, cr-4): die Weg-Erkennung fragt auch das Papier-Repo ueber die Naht
            return self.ablage / "kalter-stern-nicht-vorhanden"
        assert projekt == "spiel"
        return self.haupt

    def werkstueck_pfad(self, projekt, nr):    # V7 (#5280, cr-4): Papier-Ordner ueber die Naht
        return self.ablage / (projekt + "-werkstuecke-nicht-vorhanden") / str(nr)

    def werkstueck_anlegen(self, nr, projekt, zweig):
        self.log.append(("werkstueck", nr, projekt, zweig))
        if self.werkstueck_fehler:
            raise ot.Abbruch("Legacy-Anlage kaputt")
        pfad = self.ablage / projekt / nr
        pfad.mkdir(parents=True, exist_ok=True)
        self.werkstueck_dir = pfad
        if self.werkstueck_sichtbar:
            self.werkstueck_eintrag = {"id": "fremd-id::" + str(pfad), "path": str(pfad),
                                       "repoId": "fremd-id", "branch": "refs/heads/" + zweig,
                                       "parentWorktreeId": None, "childWorktreeIds": []}
        return pfad

    def repo_id(self, pfad=None, *, anlegen=False):
        if pfad is None:
            return super().repo_id()
        # Echte gemeinsame Git-Verzeichnis-Zuordnung samt `repo add`-Reihenfolge.
        return ot.Naht.repo_id(self, pfad, anlegen=anlegen)

    def repo_sichtbar(self, repo_id):
        return ot.Naht.repo_sichtbar(self, repo_id)

    def werkstueck_eintragen(self, *args):
        ot.Naht.werkstueck_eintragen(self, *args)

    def gebunden(self):
        from contextlib import nullcontext
        return nullcontext()

    def git(self, *args, cwd=ot.ROOT, erlaubt=(0,)):
        cwd = Path(cwd)
        papier_baum = self.ablage / "kalter-stern"       # B'1.2: Papier-Ordner mit eigener Grundkopie
        if papier_baum in (cwd, *cwd.parents):
            if args[0] == "symbolic-ref":
                return SimpleNamespace(stdout=self.zweig, returncode=0)
            if args == ("rev-parse", "--path-format=absolute", "--git-common-dir"):
                return SimpleNamespace(stdout=str(papier_baum / "_haupt" / ".git"), returncode=0)
            if args[:3] == ("worktree", "list", "--porcelain"):
                return SimpleNamespace(
                    stdout=f"worktree {papier_baum / '2700'}\0HEAD abc\0branch refs/heads/{self.zweig}\0\0",
                    returncode=0)
        if args == ("rev-parse", "--path-format=absolute", "--git-common-dir"):
            # Nur common-dir; die Index-Abfrage geht an die gemeinsame FakeAuf-Naht.
            # Gemeinsames Git-Verzeichnis: das Werkstueck gehoert zur Grundkopie (echte Lage).
            grund = self.haupt if str(cwd).startswith(str(self.ablage)) else self.caller
            return SimpleNamespace(stdout=str(grund / ".git"), returncode=0)
        if args[0] == "symbolic-ref":
            return SimpleNamespace(stdout=self.zweig, returncode=0)
        if args[:3] == ("worktree", "list", "--porcelain") and cwd == self.haupt:
            # Die Grundkopie fuehrt den Werkstueck-Ordner als registrierten Worktree.
            out = (f"worktree {self.werkstueck_dir}\0HEAD abc\0branch refs/heads/{self.zweig}\0\0"
                   if self.werkstueck_dir else "")
            return SimpleNamespace(stdout=out, returncode=0)
        return super().git(*args, cwd=cwd, erlaubt=erlaubt)

    def orca(self, *args):
        if args == ("repo", "list"):
            repos = [{"id": "repo-1", "path": str(self.caller), "kind": "git",
                      "externalWorktreeVisibility": "show"}]
            if self.fremd_repo:
                repos.append({"id": "fremd-id", "path": str(self.haupt), "kind": "git",
                              "externalWorktreeVisibility": self.repo_sicht})
            return {"repos": repos}
        if args[:2] == ("repo", "add"):
            self.log.append(("orca", *args))
            assert args == ("repo", "add", "--path", str(self.haupt))
            self.fremd_repo, self.repo_sicht = True, "hide"
            return {"repo": {"id": "fremd-id"}}
        if args[:2] == ("repo", "set"):
            self.log.append(("orca", *args))
            assert args == ("repo", "set", "--repo", "id:fremd-id",
                            "--external-worktree-visibility", "show")
            self.repo_sicht = "show"
            return {"repo": {"id": "fremd-id"}}
        if args[:2] == ("worktree", "set"):
            self.log.append(("orca", *args))
            assert self.werkstueck_eintrag is not None
            assert args == ("worktree", "set", "--worktree", "id:" + self.werkstueck_eintrag["id"],
                            "--parent-worktree", "id:r::" + str(self.basis_dir / "2700"))
            self.werkstueck_eintrag["parentWorktreeId"] = args[5][3:]
            return {"worktree": self.werkstueck_eintrag}
        daten = super().orca(*args)
        if args == ("worktree", "list"):
            steuer_id = None
            for e in daten["worktrees"]:
                e.update(repoId="repo-1", childWorktreeIds=[], parentWorktreeId=None)
                if e["path"] == str(self.basis_dir / "2700"):
                    steuer_id = e["id"]
            if self.werkstueck_eintrag:
                self.werkstueck_eintrag["repoId"] = "fremd-id"
                daten["worktrees"].append(dict(self.werkstueck_eintrag))
                for e in daten["worktrees"]:
                    if e["id"] == steuer_id and self.werkstueck_eintrag["parentWorktreeId"] == steuer_id:
                        e["childWorktreeIds"] = [self.werkstueck_eintrag["id"]]
        return daten


def test_auf_neues_projekt_ticket_marke_und_werkstueck(tmp_path, monkeypatch, capsys):
    """Echter Parser, Ticket-Anlage und Marken-Lesung; nur gh/Orca/Git-Effekte sind Fake."""
    w = FakeFremdAuf(tmp_path, monkeypatch)
    # Keine vorgegebene Projekt-Marke: nur die echte Anlage darf sie erzeugen.
    w.issue["labels"] = []
    w.projekt_name = None
    monkeypatch.setattr(w, "ticket_holen", ot.Naht.ticket_holen.__get__(w))
    monkeypatch.setattr(w, "projekt", ot.Naht.projekt.__get__(w))
    gh_calls = []

    def gh(*args):
        gh_calls.append(args)
        assert args[:2] == ("issue", "create")
        return "https://github.com/o/r/issues/2700\n"

    monkeypatch.setattr(w.legacy, "_gh", gh)
    assert ot.main(["auf", "--titel", "Neuer Bau Test", "--ziel", "Spielziel",
                    "--dringlichkeit", "d2", "--projekt", "spiel", "--eigenstaendig"], naht=w) == 0
    assert gh_calls == [("issue", "create", "--title", "Neuer Bau Test", "--body", "Spielziel",
                         "--label", "dringlichkeit:d2", "--label", "projekt:spiel")]
    assert ("werkstueck", "2700", "spiel", "ticket/2700-neuer-bau-test") in w.log
    assert w.werkstueck_dir == w.ablage / "spiel" / "2700"
    assert w.werkstueck_dir.is_dir()
    assert w.werkstueck_eintrag["parentWorktreeId"] == "r::" + str(w.basis_dir / "2700")
    text = (w.basis_dir / "2700" / "Auftrag.md").read_text(encoding="utf-8")
    assert text.count("## Werkstück") == 1 and str(w.werkstueck_dir) in text
    assert "Starter: orca_session_id:sess-mini-1" in text
    assert len(orca_calls(w, "worktree", "create")) == 1
    assert len(orca_calls(w, "agent", "launch")) == 1
    assert "Sitzung gestartet" in capsys.readouterr().out


@pytest.mark.parametrize("repo_vorhanden", [True, False])
@pytest.mark.parametrize("sicht", ["show", "hide"])
def test_e711b_auf_ausgang_b_legacy_anlage_eltern_und_auftrag(tmp_path, monkeypatch, repo_vorhanden,
                                                               sicht, capsys):
    w = FakeFremdAuf(tmp_path, monkeypatch)
    w.fremd_repo = repo_vorhanden
    w.repo_sicht = sicht
    assert ot.main(["auf", "2700"], naht=w) == 0
    # Genau EIN `worktree create`: der Steuer-Ordner. Kein zweiter Anlageweg fuer Werkstuecke.
    creates = orca_calls(w, "worktree", "create")
    assert len(creates) == 1
    assert creates[0][creates[0].index("--parent-worktree") + 1] == "id:" + w.starter_wt
    assert creates[0][creates[0].index("--name") + 1] == "2700"
    # Legacy-Anlage mit dem Zweig des Steuer-Ordners und Ordnernamen `<nr>`.
    assert ("werkstueck", "2700", "spiel", "ticket/2700-neuer-bau-test") in w.log
    assert w.werkstueck_dir == w.ablage / "spiel" / "2700"
    assert len(orca_calls(w, "repo", "add")) == int(not repo_vorhanden)
    # `repo set show` nur, wenn die Sicht nicht schon `show` ist; frisch angemeldet ist sie `hide`.
    assert len(orca_calls(w, "repo", "set")) == int(not repo_vorhanden or sicht != "show")
    setze = orca_calls(w, "worktree", "set")
    assert len(setze) == 1
    assert setze[0][:5] == ("worktree", "set", "--worktree", "id:" + w.werkstueck_eintrag["id"],
                             "--parent-worktree")
    # Eltern-Kette Mini -> Steuer -> Werkstueck, Kind ist der Fremd-Ordner.
    assert w.werkstueck_eintrag["parentWorktreeId"] == "r::" + str(w.basis_dir / "2700")
    assert w.werkstueck_eintrag["repoId"] == "fremd-id"
    text = (w.basis_dir / "2700" / "Auftrag.md").read_text(encoding="utf-8")
    assert text.count("## Werkstück") == 1
    assert str(w.ablage / "spiel" / "2700") in text
    assert 'Repo `owner/spiel`' in text and "Starter: orca_session_id:sess-mini-1" in text
    assert "--workspace-root" in text and "--build-out-dir" in text
    out = capsys.readouterr()
    assert len(out.out.splitlines()) == 1 and str(w.werkstueck_dir) in out.out
    # Wiederholung: nichts doppelt angelegt, derselbe Ordner als Kind bestaetigt.
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert len(orca_calls(w, "worktree", "create")) == 1
    assert [e for e in w.log if e[0] == "werkstueck"] == [
        ("werkstueck", "2700", "spiel", "ticket/2700-neuer-bau-test")]


def test_e711b_werkstueck_ohne_orca_eintrag_bricht_laut_ab(tmp_path, monkeypatch, capsys):
    w = FakeFremdAuf(tmp_path, monkeypatch)
    w.werkstueck_sichtbar = False
    assert ot.main(["auf", "2700"], naht=w) == 1
    assert (w.basis_dir / "2700").is_dir()
    assert orca_calls(w, "agent", "launch") == []
    assert "Orca fuehrt es aber nicht" in capsys.readouterr().err


def test_e711b_legacy_anlage_fehler_laesst_steuer_stehen_ohne_launch(tmp_path, monkeypatch, capsys):
    w = FakeFremdAuf(tmp_path, monkeypatch)
    w.werkstueck_fehler = True
    assert ot.main(["auf", "2700"], naht=w) == 1
    assert (w.basis_dir / "2700").is_dir()
    assert orca_calls(w, "agent", "launch") == []
    err = capsys.readouterr().err
    assert "Legacy-Anlage kaputt" in err and "nichts wird geloescht" in err


def test_e711b_werkstueck_anlegen_legt_ueber_legacy_bibliothek(tmp_path, monkeypatch):
    """Der einzige Anlageweg ist Legacy-`_werkstueck_anlegen`; waehrend des Aufrufs ist die
    Prozess-Naht als Legacy-`git` gebunden, und ein Legacy-`sys.exit` wird zum Abbruch."""
    n = ot.Naht()
    werk = tmp_path / "fremd" / "spiel" / "2700"
    git_calls = []
    monkeypatch.setattr(n, "git", lambda *a, **k: git_calls.append(a) or
                        SimpleNamespace(stdout=str(tmp_path / "exclude"), returncode=0))

    def anlegen(nr, projekt, zweig):
        n.legacy.git("rev-parse", "--git-common-dir", cwd=str(werk))
        werk.mkdir(parents=True)
        return werk

    monkeypatch.setattr(n.legacy, "_werkstueck_anlegen", anlegen)
    assert n.werkstueck_anlegen("2700", "spiel", "ticket/2700-x") == werk
    assert git_calls[0][:2] == ("rev-parse", "--git-common-dir")

    def kaputt(*a):
        raise SystemExit("Legacy kaputt")

    monkeypatch.setattr(n.legacy, "_werkstueck_anlegen", kaputt)
    with pytest.raises(ot.Abbruch, match="Legacy kaputt"):
        n.werkstueck_anlegen("2700", "spiel", "ticket/2700-x")


def test_e711b_werkstueck_eltern_ist_die_eine_erkennung():
    """`lage` und `ende` filtern mit derselben Funktion; ein Ordner mit Eltern-Eintrag im
    GLEICHEN Repo ist kein Werkstueck, ein einseitiger Verweis auch nicht."""
    steuer = {"id": "a::steuer", "path": "X:/steuer", "repoId": "a",
              "branch": "refs/heads/ticket/2700-x", "parentWorktreeId": None,
              "childWorktreeIds": ["b::kind"]}
    kind = {"id": "b::kind", "path": "X:/ablage/2700", "repoId": "b",
            "branch": "refs/heads/ticket/2700-x", "parentWorktreeId": "a::steuer",
            "childWorktreeIds": []}
    nach_id = {e["id"]: e for e in (steuer, kind)}
    assert ot.werkstueck_eltern(nach_id, kind) is steuer
    assert ot.werkstueck_eltern(nach_id, steuer) is None
    # Verweis nur einseitig: kein geratener Treffer.
    ohne = dict(kind, id="b::ohne", path="X:/ablage/ohne")
    assert ot.werkstueck_eltern({e["id"]: e for e in (steuer, ohne)}, ohne) is None
    # gleiches Repo: Sitzungs-/Geschwister-Ordner, kein Werkstueck.
    gleich = dict(kind, repoId="a")
    assert ot.werkstueck_eltern({"a::steuer": steuer, "b::kind": gleich}, gleich) is None
    # anderer Ticket-Zweig: fremdes Kind, kein Werkstueck dieses Tickets.
    fremd = dict(kind, branch="refs/heads/ticket/9999-y")
    assert ot.werkstueck_eltern({"a::steuer": steuer, "b::kind": fremd}, fremd) is None


class FakeFremdEnde(Fake):
    def __init__(self, tmp_path, monkeypatch):
        super().__init__(tmp_path, monkeypatch)
        self.ablage = tmp_path / "fremd"
        self.haupt = self.ablage / "spiel" / "_haupt"
        self.haupt.mkdir(parents=True)
        self.werk = self.ablage / "spiel" / "2118"
        self.werk.mkdir(parents=True)
        # B'1.2: Papier-Ordner `<Ablage>/kalter-stern/<nr>`; entsteht erst, wenn ein Test `papier_anlegen()` ruft.
        self.papier_haupt = self.ablage / "kalter-stern" / "_haupt"
        self.papier = self.ablage / "kalter-stern" / "2118"
        from scripts import ticket_sitzung
        monkeypatch.setattr(ticket_sitzung, "_ablage", lambda: self.ablage)
        self.w_entry = True
        self.w_entry_bleibt = False  # Orca fuehrt den Eintrag nach Git-Raeumung weiter
        self.w_branch = True
        self.w_ancestor = 0
        self.w_status = ""
        self.w_ignored = []
        self.extra_kinder = []
        self.extra_alt = []
        self.w_fehler = False
        # Audit Runde 5: die frischen Lesungen vor dem Orca-Austrag sehen die Registrierung
        # nur, solange der Worktree eingetragen ist (Fake-Antwort auf `worktree list`).
        self.w_registriert = True
        self.p_registriert = True

    def grundkopie_pfad(self, projekt):
        if projekt == "kalter-stern":
            return self.papier_haupt
        if projekt == "ks-bau":
            return super().grundkopie_pfad(projekt)
        raise ot.Abbruch(f"Keine Grundkopie fuer {projekt} im FakeFremdEnde")

    def papier_anlegen(self):
        self.papier_haupt.mkdir(parents=True)
        self.papier.mkdir(parents=True)

    def werkstuecke(self, nr):
        return ([self.papier] if self.papier.exists() else []) + (
            [self.werk] if self.werk.exists() else []) + self.extra_alt

    def git(self, *args, cwd=ot.ROOT, erlaubt=(0,)):
        if Path(cwd) not in (self.haupt, self.werk, self.papier_haupt, self.papier):
            return super().git(*args, cwd=cwd, erlaubt=erlaubt)
        self.calls.append(("fremd-git", str(cwd), *args))
        out, rc = "", 0
        im_papier = Path(cwd) in (self.papier_haupt, self.papier)
        werk, haupt = (self.papier, self.papier_haupt) if im_papier else (self.werk, self.haupt)
        if args[0] == "symbolic-ref":
            # `--short` liefert den Kurznamen; `-q HEAD` (Audit R3, Landungsbeleg auf den frischen
            # HEAD) liefert die volle Ref.
            out = self.zweig if "--short" in args else "refs/heads/" + self.zweig
        elif args[0] == "rev-parse":
            out = str(haupt / ".git")
        elif args[:2] == ("worktree", "list"):
            registriert = self.p_registriert if im_papier else self.w_registriert
            out = f"worktree {werk.as_posix()}\0branch refs/heads/{self.zweig}\0\0" if registriert else ""
        elif args[0] == "merge-base":
            rc = self.w_ancestor
        elif args[0] == "status":
            assert args == ("status", "--porcelain", "--untracked-files=all")
            out = self.w_status
        elif args[0] == "ls-files":
            out = "\0".join(self.w_ignored)
        elif args[:2] == ("branch", "--list"):
            out = self.zweig if self.w_branch else ""
        elif args[:2] == ("branch", "-D"):
            self.effects.append(("fremd-git", str(cwd), *args))
            self.w_branch = False
        elif args[:2] == ("worktree", "remove"):
            self.effects.append(("fremd-git", str(cwd), *args))
            if self.w_fehler:
                raise ot.Abbruch("Werkstueck belegt")
            if im_papier:
                self.papier.rmdir()
                self.p_registriert = False
            else:
                self.werk.rmdir()
                self.w_registriert = False
                self.w_entry = self.w_entry_bleibt
        elif args[:2] != ("fetch", "origin"):
            raise AssertionError(args)
        assert rc in erlaubt
        return SimpleNamespace(stdout=out, returncode=rc)

    def orca(self, *args):
        daten = super().orca(*args)
        if args == ("worktree", "list"):
            kinder = ([{"id": "fremd-id::" + str(self.werk), "repoId": "fremd-id",
                        "path": str(self.werk), "branch": "refs/heads/" + self.zweig,
                        "parentWorktreeId": "repo-id::" + str(self.target), "childWorktreeIds": []}]
                      if self.w_entry else []) + self.extra_kinder
            for e in daten["worktrees"]:
                e["childWorktreeIds"] = [k["id"] for k in kinder]
            daten["worktrees"] += kinder
        return daten


def test_e711b_ende_raeumt_werkstueck_im_eigenen_repo_vor_steuer(tmp_path, monkeypatch, capsys):
    w = FakeFremdEnde(tmp_path, monkeypatch)
    assert run(w, "--hans-wort", "schliessen samt Werkstueck") == 0
    assert not w.werk.exists() and not w.target.exists()
    assert not w.w_branch and not w.w_entry and not w.branch and not w.entry
    # Raeumweg ist Git im Fremd-Repo (kein Orca-Kommando fuer den Ordner).
    assert ("fremd-git", str(w.haupt), "worktree", "remove", str(w.werk)) in w.effects
    assert ("fremd-git", str(w.haupt), "branch", "-D", w.zweig) in w.effects
    assert ("fremd-git", str(w.haupt), "merge-base", "--is-ancestor", w.zweig, "origin/main") in w.calls
    out = capsys.readouterr().out
    assert len(out.splitlines()) == 1 and "Werkstuecke weg (Pfad, Zweig, Orca-Eintrag)" in out


@pytest.mark.parametrize("fehler", ["ungelandet", "ungesichert", "git", "orca_bleibt"])
def test_e711b_ende_schaden_laesst_das_paar_stehen(tmp_path, monkeypatch, capsys, fehler):
    w = FakeFremdEnde(tmp_path, monkeypatch)
    if fehler == "ungelandet":
        w.w_ancestor = 1
    elif fehler == "ungesichert":
        w.w_status = " M arbeit.py\n"
    elif fehler == "git":
        w.w_fehler = True
    else:
        w.w_entry_bleibt = True
    assert run(w, "--hans-wort", "schliessen") == 1
    if fehler in ("ungelandet", "ungesichert"):
        # Vor jeder Wirkung: nichts angefasst, auch das Ticket bleibt offen.
        assert w.werk.is_dir() and w.w_branch and w.branch and w.state == "OPEN"
        assert w.effects == []
    assert w.target.is_dir() and w.branch
    erwartet = {"ungelandet": "ungelandet", "ungesichert": "ungesichert",
                "git": "Raeum-Zustand unklar", "orca_bleibt": "Handgriff in Orca"}[fehler]
    aus = capsys.readouterr()
    assert erwartet in aus.out + aus.err


@pytest.mark.parametrize("quelle", ["orca", "platte", "beide"])
def test_e711b_mehrfachtreffer_ueber_beide_quellen_bricht_ab(tmp_path, monkeypatch, capsys, quelle):
    w = FakeFremdEnde(tmp_path, monkeypatch)
    if quelle in ("orca", "beide"):
        w.extra_kinder = [{"id": "fremd-id::zweites", "path": str(tmp_path / "zweites"),
                           "repoId": "fremd-id", "branch": "refs/heads/" + w.zweig,
                           "parentWorktreeId": "repo-id::" + str(w.target), "childWorktreeIds": []}]
    if quelle in ("platte", "beide"):
        w.extra_alt = [tmp_path / "zweites"]
    assert run(w, "--hans-wort", "schliessen") == 1
    assert "Mehrere Werkstuecke" in capsys.readouterr().err
    assert w.effects == [] and w.werk.is_dir() and w.target.is_dir() and w.state == "OPEN"


def test_e711b_beide_quellen_gleicher_pfad_zaehlt_einmal(tmp_path, monkeypatch):
    w = FakeFremdEnde(tmp_path, monkeypatch)
    w.extra_alt = [w.werk]          # derselbe Pfad zusaetzlich aus der Platten-Suche
    assert run(w, "--hans-wort", "schliessen") == 0
    assert not w.werk.exists() and not w.target.exists()


@pytest.mark.parametrize("wort", [False, True])
def test_e711b_sammellauf_listet_werkstuecke_raeumt_nie(tmp_path, monkeypatch, capsys, wort):
    w = FakeFremdEnde(tmp_path, monkeypatch)
    w.state = "CLOSED"
    args = ["ende", "--alle-pruefen"]
    if wort:
        args += ["--sammel-wort", "Liste freigegeben", "--tickets", "2118"]
    assert ot.main(args, naht=w) == 0
    assert w.effects == [] and w.werk.is_dir() and w.target.is_dir()
    assert "Fremd-Werkstueck" in capsys.readouterr().out


@pytest.mark.parametrize("st", ["an", "semi", "aus"])
def test_e711b_halt2_gilt_fuer_beide_ordner(tmp_path, monkeypatch, capsys, st):
    w = FakeFremdEnde(tmp_path, monkeypatch)
    w.st = st
    (w.werk / "unbekannt.bin").write_bytes(b"Arbeit")
    w.w_ignored = ["unbekannt.bin"]
    assert run(w) == (1 if st == "an" else 0)
    assert w.werk.is_dir() and w.target.is_dir()
    assert not any(e[:3] == ("orca", "worktree", "rm") for e in w.effects)
    if st == "aus":
        aus = capsys.readouterr()
        assert "unbekannt.bin (6 Bytes; unbekannt)" in aus.err
        kommentar = next(e[-1] for e in w.effects if e[:3] == ("gh", "issue", "comment"))
        assert "unbekannt.bin" in kommentar


def test_e711b_lage_nimmt_steuer_statt_werkstueck(tmp_path, monkeypatch):
    w = FakeFremdEnde(tmp_path, monkeypatch)
    eintraege = w.orca("worktree", "list")["worktrees"]
    assert ot.ticket_ordner(eintraege, w.werkstuecke) == {"2118": str(w.target)}


def test_e711b_alt_werkstueck_ohne_orca_eintrag_wird_geraeumt(tmp_path, monkeypatch, capsys):
    """Ein Alt-Werkstueck aus dem Legacy-Weg ohne Orca-Verweis kommt ueber die Platten-Suche."""
    w = FakeFremdEnde(tmp_path, monkeypatch)
    w.w_entry = False
    assert run(w, "--hans-wort", "schliessen") == 0
    assert not w.werk.exists() and not w.target.exists()
    assert ("fremd-git", str(w.haupt), "worktree", "remove", str(w.werk)) in w.effects


def test_e711b_ende_werkstueck_ausgelassener_host_lokal_geraeumt(tmp_path, monkeypatch, capsys):
    """Nachzug 2026-11-29: auch das Werkstueck raeumt bei gekoppeltem Fremdhost, wenn es
    nachweislich lokal ist (hostId: local, Ordner auf der Platte)."""
    w = FakeFremdEnde(tmp_path, monkeypatch)
    monkeypatch.setattr(w, "orca", orca_mit_fremdhost(w, "local"))
    assert run(w, "--hans-wort", "schliessen samt Werkstueck") == 0
    assert not w.werk.exists() and not w.target.exists()
    assert ("fremd-git", str(w.haupt), "worktree", "remove", str(w.werk)) in w.effects
    assert "Werkstuecke weg (Pfad, Zweig, Orca-Eintrag)" in capsys.readouterr().out


def test_e711b_ende_werkstueck_ohne_lokalen_beleg_bricht_vor_wirkung_ab(tmp_path, monkeypatch, capsys):
    """Nicht nachweislich lokales Werkstueck (hostId fremd) bei gekoppeltem Fremdhost:
    Abbruch vor jeder Wirkung - nichts geloescht, nichts geschlossen."""
    w = FakeFremdEnde(tmp_path, monkeypatch)
    orca = w.orca

    def gemischte_hosts(*args):
        daten = orca(*args)
        if args[:2] == ("worktree", "list"):
            daten["hostScope"]["omittedHostIds"] = ["fremder-host"]
            for e in daten["worktrees"]:
                e["hostId"] = "local" if e["id"].startswith("repo-id::") else "fremder-host"
        return daten

    monkeypatch.setattr(w, "orca", gemischte_hosts)
    assert run(w, "--hans-wort", "schliessen") == 1
    err = capsys.readouterr().err
    assert "Orca-Liste unvollstaendig" in err and "nicht nachweislich lokal" in err
    assert w.effects == [] and w.werk.is_dir() and w.target.is_dir() and w.state == "OPEN"


def fremd_eltern_orca(w, eltern_id):
    """Audit 16e680328530: der Orca-Eintrag des Platten-Funds haengt unter einem anderen
    Eltern-Eintrag; der Steuer-Ordner fuehrt ihn nicht als Kind (die Kinder-Pruefung oben
    in `werkstuecke_finden` deckt genau diesen Fall nicht)."""
    orca = w.orca

    def ersatz(*args):
        daten = orca(*args)
        if args == ("worktree", "list"):
            for e in daten["worktrees"]:
                if e["id"].startswith("fremd-id::"):
                    e["parentWorktreeId"] = eltern_id
                    e["childWorktreeIds"] = []
                elif e["id"] == "repo-id::" + str(w.target):
                    e["childWorktreeIds"] = []
        return daten

    return ersatz


def test_e711b_platten_fund_fremder_eltern_einzel_bricht_vor_wirkung_ab(tmp_path, monkeypatch, capsys):
    """Platten-Fund mit Orca-Eintrag unter anderem Eltern: Abbruch, nichts geloescht oder geschlossen."""
    w = FakeFremdEnde(tmp_path, monkeypatch)
    monkeypatch.setattr(w, "orca", fremd_eltern_orca(w, "r::anderer-steuer"))
    assert run(w, "--hans-wort", "schliessen") == 1
    err = capsys.readouterr().err
    assert "Eltern-Konflikt" in err and "r::anderer-steuer" in err
    assert w.effects == []
    assert w.werk.is_dir() and w.target.is_dir() and w.state == "OPEN"


@pytest.mark.parametrize("wort", [False, True])
def test_e711b_platten_fund_fremder_eltern_sammel_listet_nie_raeumt(tmp_path, monkeypatch, capsys, wort):
    """Sammel-Lauf listet den Eltern-Konflikt und raeumt nie - auch nicht mit Sammel-Wort."""
    w = FakeFremdEnde(tmp_path, monkeypatch)
    w.state = "CLOSED"
    monkeypatch.setattr(w, "orca", fremd_eltern_orca(w, "r::anderer-steuer"))
    args = ["ende", "--alle-pruefen"]
    if wort:
        args += ["--sammel-wort", "Liste freigegeben", "--tickets", "2118"]
    assert ot.main(args, naht=w) == 0
    out = capsys.readouterr().out
    assert "Fremd-Werkstueck" in out and "Eltern-Konflikt" in out and "r::anderer-steuer" in out
    assert w.effects == [] and w.werk.is_dir() and w.target.is_dir()


@pytest.mark.parametrize("eltern_id", [None, ""])
def test_e711b_platten_fund_ohne_eltern_verweis_bleibt_unveraendert(tmp_path, monkeypatch, capsys, eltern_id):
    """Platten-Fund mit Orca-Eintrag ohne Eltern-Verweis: unverändert raeumbar wie bisher."""
    w = FakeFremdEnde(tmp_path, monkeypatch)
    monkeypatch.setattr(w, "orca", fremd_eltern_orca(w, eltern_id))
    assert run(w, "--hans-wort", "schliessen") == 0
    assert not w.werk.exists() and not w.target.exists()
    assert ("fremd-git", str(w.haupt), "worktree", "remove", str(w.werk)) in w.effects


def test_e711b_widerspruechliche_elternkette_bricht_ab(tmp_path, monkeypatch, capsys):
    w = FakeFremdEnde(tmp_path, monkeypatch)
    orca = w.orca

    def falsch(*args):
        result = orca(*args)
        if args == ("worktree", "list"):
            result["worktrees"][0]["childWorktreeIds"] = []
        return result

    monkeypatch.setattr(w, "orca", falsch)
    assert run(w, "--hans-wort", "schliessen") == 1
    assert "Eltern-Kette" in capsys.readouterr().err
    assert w.effects == [] and w.werk.exists() and w.target.exists()


def test_e711b_werkstueck_mit_kindern_wird_nicht_kaskadiert(tmp_path, monkeypatch, capsys):
    w = FakeFremdEnde(tmp_path, monkeypatch)
    orca = w.orca

    def mit_kind(*args):
        result = orca(*args)
        if args == ("worktree", "list"):
            result["worktrees"][-1]["childWorktreeIds"] = ["fremd-id::enkel"]
        return result

    monkeypatch.setattr(w, "orca", mit_kind)
    assert run(w, "--hans-wort", "schliessen") == 1
    assert "kein kaskadierendes Raeumen" in capsys.readouterr().err
    assert w.effects == []


@pytest.mark.parametrize("wort", [False, True])
@pytest.mark.parametrize("rest,zeile", [("zwei", "Fremd-Werkstueck mehrdeutig: "),
                                        ("fremdzweig", "Fremd-Werkstueck unlesbar: ")])
def test_e711b_sammellauf_unklares_werkstueck_trifft_nur_sein_ticket(tmp_path, monkeypatch, capsys,
                                                                     wort, rest, zeile):
    """Wie live #2678: zwei Werkstuecke eines Tickets; die Liste geht fuer die uebrigen weiter."""
    w = FakeFremdEnde(tmp_path, monkeypatch)
    w.state = "CLOSED"
    anderes = tmp_path / "anderes"
    anderes.mkdir()
    w.ziele.append((anderes, "ticket/2119-x"))
    zweites = tmp_path / "bau" / "2118-m21"
    zweig = w.zweig if rest == "zwei" else "ticket/9999-m21"
    w.extra_kinder = [{"id": "fremd-id::m21", "path": str(zweites), "repoId": "fremd-id",
                       "branch": "refs/heads/" + zweig,
                       "parentWorktreeId": "repo-id::" + str(w.target), "childWorktreeIds": []}]
    monkeypatch.setattr(w, "werkstuecke", lambda nr: [w.werk] if nr == "2118" else [])
    gh = w.gh
    monkeypatch.setattr(w, "gh", lambda *a: json.dumps({"state": "OPEN"})
                        if a[:3] == ("issue", "view", "2119") else gh(*a))
    args = ["ende", "--alle-pruefen"]
    if wort:
        args += ["--sammel-wort", "Liste freigegeben", "--tickets", "2118,2119"]
    assert ot.main(args, naht=w) == 0
    out = capsys.readouterr().out
    assert zeile in out
    if rest == "zwei":
        assert str(zweites) in out and str(w.werk) in out
    assert ("#2119: übersprungen" if wort else f"{anderes}: raeumbar-offen") in out
    assert w.effects == [] and w.werk.is_dir() and w.target.is_dir()


def test_e711b_sammellauf_unvollstaendige_orca_liste_bricht_weiter_ganz_ab(tmp_path, monkeypatch, capsys):
    w = FakeFremdEnde(tmp_path, monkeypatch)
    orca = w.orca

    def gekuerzt(*args):
        daten = orca(*args)
        if args == ("worktree", "list"):
            daten["truncated"] = True
        return daten

    monkeypatch.setattr(w, "orca", gekuerzt)
    assert ot.main(["ende", "--alle-pruefen"], naht=w) == 1
    assert "unvollstaendig" in capsys.readouterr().err


@pytest.mark.parametrize("st,ignoriert,urteil", [
    ("an", False, "raeumbar"), ("semi", False, "raeumbar"),
    ("an", True, "raeumbar"), ("semi", True, "raeumbar"),
    ("aus", False, "raeumbar"), ("aus", True, ot.UNBEKANNT_BLEIBT),
])
def test_e711b_pruefen_urteil_wie_steuer_ordner(tmp_path, monkeypatch, capsys, st, ignoriert, urteil):
    w = FakeFremdEnde(tmp_path, monkeypatch)
    w.st = st
    if ignoriert:
        (w.werk / "unbekannt.bin").write_bytes(b"Arbeit")
        w.w_ignored = ["unbekannt.bin"]
    assert run(w, "--pruefen") == 0
    assert f"{w.target}: {urteil} · Ticket OPEN" in capsys.readouterr().out
    assert w.effects == []


def test_finden_drei_ordner_liefert_papier_dann_werkstueck(tmp_path, monkeypatch):
    """B'1.2 Test 4: Steuer-Ordner, Papier und Projekt-Werkstueck nebeneinander ergeben zwei Funde
    (Papier zuerst) und keinen Abbruch; beide Ordner sind kein Steuer-Ordner."""
    w = FakeFremdEnde(tmp_path, monkeypatch)
    w.papier_anlegen()
    eintraege = w.orca("worktree", "list")["worktrees"]
    funde = ot.werkstuecke_finden(w, ot.Ziel(w.target, w.zweig), eintraege)
    assert [f.rolle for f in funde] == ["papier", "werkstueck"]
    assert [ot.norm(f.ziel.pfad) for f in funde] == [ot.norm(w.papier), ot.norm(w.werk)]
    assert ot.ticket_ordner(eintraege, w.werkstuecke) == {"2118": str(w.target)}


def test_finden_zwei_werkstuecke_bricht_weiter_ab_mit_rolle(tmp_path, monkeypatch, capsys):
    """B'1.2 Test 5: zwei Projekt-Werkstuecke plus Papier: Abbruch, die Meldung nennt die Rolle
    und genau die zwei Projekt-Pfade, nicht den Papier-Pfad; nichts geraeumt."""
    w = FakeFremdEnde(tmp_path, monkeypatch)
    w.papier_anlegen()
    w.extra_alt = [tmp_path / "zweites"]
    eintraege = w.orca("worktree", "list")["worktrees"]
    with pytest.raises(ot.MehrereWerkstuecke) as exc:
        ot.werkstuecke_finden(w, ot.Ziel(w.target, w.zweig), eintraege)
    assert exc.value.rolle == "werkstueck"
    assert exc.value.pfade == f"{w.werk}, {tmp_path / 'zweites'}"
    assert str(w.papier) not in exc.value.pfade and "werkstueck" in str(exc.value)
    assert run(w, "--hans-wort", "schliessen") == 1
    assert "Mehrere Werkstuecke zu #2118" in capsys.readouterr().err
    assert w.effects == [] and w.werk.is_dir() and w.papier.is_dir() and w.target.is_dir()


def test_finden_ks_bau_nur_papier_liefert_ein_papier_werkstueck(tmp_path, monkeypatch):
    """B'1.2 Test 6: KS-Bau-Ticket, nur der Papier-Ordner neben dem Steuer-Ordner: ein Fund `papier`,
    der Filter `werkstueck` liefert nichts (der Papier-Ordner ist kein Fremd-Werkstueck)."""
    w = FakeFremdEnde(tmp_path, monkeypatch)
    w.werk.rmdir()
    w.w_entry = False
    w.papier_anlegen()
    ziel = ot.Ziel(w.target, w.zweig)
    eintraege = w.orca("worktree", "list")["worktrees"]
    funde = ot.werkstuecke_finden(w, ziel, eintraege)
    assert [(f.rolle, ot.norm(f.ziel.pfad)) for f in funde] == [("papier", ot.norm(w.papier))]
    assert ot.werkstuecke_finden(w, ziel, eintraege, rolle="werkstueck") == []
    assert [f.rolle for f in ot.werkstuecke_finden(w, ziel, eintraege, rolle="papier")] == ["papier"]


def test_ende_raeumt_papier_und_werkstueck_beide(tmp_path, monkeypatch):
    """B'1.2 Test 7: `ende` raeumt beide Funde, Papier zuerst (an beiden Raeum-Aufrufen)."""
    w = FakeFremdEnde(tmp_path, monkeypatch)
    w.papier_anlegen()
    aufrufe = []
    echt = ot.werkstueck_raeumen

    def spion(naht, fund, beleg):
        aufrufe.append((fund.rolle, ot.norm(fund.ziel.pfad)))
        return echt(naht, fund, beleg)

    monkeypatch.setattr(ot, "werkstueck_raeumen", spion)
    assert run(w, "--hans-wort", "schliessen samt Papier und Werkstueck") == 0
    assert aufrufe == [("papier", ot.norm(w.papier)), ("werkstueck", ot.norm(w.werk))]
    reihe = [e[-1] for e in w.effects if e[:1] == ("fremd-git",) and e[2:4] == ("worktree", "remove")]
    assert reihe == [str(w.papier), str(w.werk)]
    assert not w.papier.exists() and not w.werk.exists() and not w.target.exists()


def test_auf_vorlauf_zaehlt_je_rolle(tmp_path, monkeypatch, capsys):
    """B'1.2 Test 8: Papier plus ein Projekt-Werkstueck auf der Platte bricht den Vorlauf von `auf` nicht
    ab; zwei Projekt-Werkstuecke brechen ihn ab, nichts wird angelegt."""
    w = FakeFremdAuf(tmp_path, monkeypatch)
    papier = w.ablage / "kalter-stern" / "2700"
    assert ot.main(["auf", "2700"], naht=w) == 0
    monkeypatch.setattr(w, "werkstuecke", lambda nr: [papier, w.werkstueck_dir])
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert len(orca_calls(w, "worktree", "create")) == 1
    capsys.readouterr()
    (tmp_path / "zwei").mkdir()
    w2 = FakeFremdAuf(tmp_path / "zwei", monkeypatch)
    monkeypatch.setattr(w2, "werkstuecke", lambda nr: [
        papier, w2.ablage / "spiel" / "2700", w2.ablage / "anderes" / "2700"])
    assert ot.main(["auf", "2700"], naht=w2) == 1
    err = capsys.readouterr().err
    assert "Mehrere Werkstuecke zu #2700" in err and "nichts angelegt" in err
    assert str(papier) not in err.replace(str(w.ablage / "kalter-stern"), "")
    assert orca_calls(w2, "worktree", "create") == [] and w2.werkstueck_dir is None


def _starten_welt(tmp_path, monkeypatch):
    """Ticket 2700 nach dem ersten `auf` (Steuer-Ordner und Projekt-Werkstueck `spiel` stehen)."""
    w = FakeFremdAuf(tmp_path, monkeypatch)
    assert ot.main(["auf", "2700"], naht=w) == 0
    w.grundkopie_pfad = lambda projekt: w.ablage / projekt / "_haupt"
    return w, ot.Ziel(w.basis_dir / "2700", w.zweig)


def test_werkstueck_starten_waehlt_papier_bei_papier_projekt(tmp_path, monkeypatch):
    """B'1.3 Test 10: bei vorhandenem Papier und Projekt-Werkstueck waehlt `werkstueck_starten` nach der
    Aufgabe des Projekts, nicht den ersten Fund."""
    w, steuer = _starten_welt(tmp_path, monkeypatch)
    papier = w.ablage / "kalter-stern" / "2700"
    papier.mkdir(parents=True)
    (papier.parent / "_haupt").mkdir()
    monkeypatch.setattr(w, "werkstuecke", lambda nr: [papier, w.werkstueck_dir])
    assert ot.werkstueck_starten(w, "kalter-stern", steuer, pruefen=True) == papier
    assert ot.werkstueck_starten(w, "spiel", steuer, pruefen=True) == w.werkstueck_dir


@pytest.mark.parametrize("pruefen", [False, True])
@pytest.mark.parametrize("projekt", ["ks-bau", "KS-Bau", "ks-bau.", "KS-Bau "])
def test_werkstueck_starten_ks_bau_legt_nichts_an(tmp_path, monkeypatch, projekt, pruefen):
    """B'1.3 Test 11: bei `ks-bau` (jede Schreibweise) ist der Steuer-Ordner das Werkstueck; nichts wird
    angelegt, Orca und Anlage werden nicht einmal gefragt."""
    w = FakeFremdAuf(tmp_path, monkeypatch)
    steuer = ot.Ziel(w.basis_dir / "2700", w.zweig)
    assert ot.werkstueck_starten(w, projekt, steuer, pruefen=pruefen) == steuer.pfad
    assert w.log == [] and w.werkstueck_dir is None
    assert not (w.ablage / "ks-bau").exists() and not (w.ablage / "KS-Bau").exists()


def test_werkstueck_starten_gleiche_rolle_doppelt_bricht_ab(tmp_path, monkeypatch):
    """B'1.3 Test 12: zwei Projekt-Werkstuecke gleicher Aufgabe brechen das Starten ab (kein stilles
    `funde[0]`); nichts wird angelegt."""
    w, steuer = _starten_welt(tmp_path, monkeypatch)
    anderes = w.ablage / "anderes" / "2700"
    monkeypatch.setattr(w, "werkstuecke", lambda nr: [w.werkstueck_dir, anderes])
    vorher = [e for e in w.log if e[0] == "werkstueck"]
    with pytest.raises(ot.MehrereWerkstuecke) as exc:
        ot.werkstueck_starten(w, "spiel", steuer)
    assert str(w.werkstueck_dir) in exc.value.pfade and str(anderes) in exc.value.pfade
    assert [e for e in w.log if e[0] == "werkstueck"] == vorher      # nichts (neu) angelegt


@pytest.mark.parametrize("wort", [False, True])
def test_sammel_lauf_listet_nur_doppelte_rolle_als_mehrdeutig(tmp_path, monkeypatch, capsys, wort):
    """B'1.2 Test 9: drei Ordner richtiger Rollen ergeben im Sammel-Lauf das uebliche
    "Werkstuecke (nur Einzel-Lauf)", "mehrdeutig" bleibt der doppelt besetzten Rolle vorbehalten."""
    args = ["ende", "--alle-pruefen"]
    if wort:
        args += ["--sammel-wort", "Liste freigegeben", "--tickets", "2118"]
    (tmp_path / "drei").mkdir()
    w = FakeFremdEnde(tmp_path / "drei", monkeypatch)
    w.state = "CLOSED"
    w.papier_anlegen()
    assert ot.main(args, naht=w) == 0
    out = capsys.readouterr().out
    assert "Werkstuecke (nur Einzel-Lauf)" in out and "mehrdeutig" not in out
    assert w.effects == [] and w.werk.is_dir() and w.papier.is_dir()
    (tmp_path / "doppelt").mkdir()
    d = FakeFremdEnde(tmp_path / "doppelt", monkeypatch)
    d.state = "CLOSED"
    d.papier_anlegen()
    d.extra_alt = [tmp_path / "zweites"]
    assert ot.main(args, naht=d) == 0
    out = capsys.readouterr().out
    assert "Fremd-Werkstueck mehrdeutig: " in out and str(tmp_path / "zweites") in out
    assert str(d.papier) not in out and d.effects == []


@pytest.mark.parametrize("auf_platte", [True, False])
def test_e711b_lage_erkennt_alt_werkstueck_ueber_platten_suche(lage_welt, capsys, monkeypatch, auf_platte):
    """Alt-Werkstueck ohne Eltern-Verweis, nach `repo set show` in der Orca-Liste sichtbar."""
    ordner_mit(lage_welt, 2118, [])
    alt = dict(lage_welt.worktrees[-1])
    alt.update(id="fremd::alt", path=alt["path"] + "-alt", repoId="fremd")
    lage_welt.worktrees.append(alt)
    monkeypatch.setattr(lage_welt, "werkstuecke",
                        lambda nr: [Path(alt["path"])] if auf_platte and nr == "2118" else [])
    monkeypatch.setattr(lage_welt, "gh",
                        lambda *a, **k: json.dumps([{"number": 2118, "labels": [{"name": "laeuft"}]}]))
    assert ot.main(["lage"], naht=lage_welt) == 0
    out = capsys.readouterr().out
    assert ("2 Ticket-Ordner" in out) is not auf_platte
    assert ("keine Sitzung gelistet" in out) is auf_platte


@pytest.mark.parametrize("exit_code", [0, 3])
def test_e711b_legacy_unterlauf_erbt_bau_repo_und_zeigt_stderr(tmp_path, monkeypatch, exit_code):
    """Echtes Legacy-`_werkstueck_anlegen` bis zum Kindprozess; nur Platte/Netz/Prozess ersetzt."""
    n = ot.Naht()
    werk = tmp_path / "fremd" / "spiel" / "2700"
    # B'2.1: Grundkopie-Pfade kommen jetzt aus grundkopie_von/_ablage, nicht aus dem Werkstueck-Ersatz.
    # V7: nur die Fixture-Ortsquelle nachziehen; cwd-/argv-/stderr-Erwartungen unveraendert.
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(tmp_path / "fremd"))
    monkeypatch.setattr(n.legacy, "_werkstueck_pfad", lambda projekt, nr: werk)
    monkeypatch.setattr(n.legacy, "_ticket_ordner_zweig", lambda ordner, nr: None)
    monkeypatch.setattr(n.legacy, "_grundkopie_holen", lambda projekt, haupt: None)
    monkeypatch.setattr(n, "_gh_original", lambda *a, **k: json.dumps({"nameWithOwner": "wer/bau"}))
    monkeypatch.setenv("GH_REPO", "wer/fremd")
    laeufe = []

    def lauf(argv, **kw):
        laeufe.append((argv, kw))
        return SimpleNamespace(returncode=exit_code, stdout="Ausgabe", stderr="Marke kaputt")

    monkeypatch.setattr(ot.subprocess, "run", lauf)
    if exit_code:
        with pytest.raises(ot.Abbruch, match="Marke kaputt"):
            n.werkstueck_anlegen("2700", "spiel", "ticket/2700-x")
    else:
        assert n.werkstueck_anlegen("2700", "spiel", "ticket/2700-x") == werk
    (argv, kw), = laeufe
    assert argv[2:4] == ["start", "2700"] and kw["cwd"] == str(werk.parent / "_haupt")
    # V7: B′3 E15 ersetzt die cwd-Ableitung durch das feste Ticket-Repo, auch bei geerbtem GH_REPO.
    from welle_merge import TICKET_REPO
    assert kw["env"]["GH_REPO"] == TICKET_REPO


@pytest.mark.parametrize("eltern", ["fremd", "steuer", "leer"])
def test_e711b_vorhandenes_werkstueck_eltern_verweis(tmp_path, monkeypatch, capsys, eltern):
    w = FakeFremdAuf(tmp_path, monkeypatch)
    assert ot.main(["auf", "2700"], naht=w) == 0
    capsys.readouterr()
    steuer_id = "r::" + str(w.basis_dir / "2700")
    vorher = {"fremd": "r::anderer-ordner", "steuer": steuer_id, "leer": None}[eltern]
    w.werkstueck_eintrag["parentWorktreeId"] = vorher
    monkeypatch.setattr(w, "werkstuecke", lambda nr: [w.werkstueck_dir])
    w.log.clear()
    rc = ot.main(["auf", "2700"], naht=w)
    assert len(orca_calls(w, "worktree", "set")) == int(eltern == "leer")
    if eltern == "fremd":
        assert rc == 1 and w.werkstueck_eintrag["parentWorktreeId"] == vorher
        assert "r::anderer-ordner" in capsys.readouterr().err
        assert orca_calls(w, "agent", "launch") == []
    else:
        assert rc == 0 and w.werkstueck_eintrag["parentWorktreeId"] == steuer_id


# --- E7.11h: `neustart` ohne Beenden, nur die Orca-Systemgrenze ist ersetzt ----------------


def chat_eintrag(sid, state="done", **felder):
    # Befund #1123 (2026-11-29): `orca agent list --json` fuehrt je Chat das Feld `agent`;
    # `neustart` liest daraus das Start-Werkzeug. Attrappen-Vorgabe claude (installiert).
    return {"orcaSessionId": sid, "kind": "chat", "state": state, "hostId": "local",
            "agent": "claude", "title": "Arbeit " + sid,
            "worktreeId": "r::" + str(felder.pop("ordner", "X:/x")), **felder}


class FakeNeustart(FakeAuf):
    """Naht fuer `neustart`: der echte Auftragsinhalt und Zustand bleiben ueber Laeufe erhalten."""

    def __init__(self, tmp_path, monkeypatch):
        super().__init__(tmp_path, monkeypatch)
        self.nr = "2700"
        self.ordner = self.basis_dir / self.nr
        self.ordner.mkdir(parents=True, exist_ok=True)
        from scripts.ticket_sitzung import _rolle_block
        # #5593: Rollen-Schreiber verlangt den echten eigenen gh-Lesebefehl.
        (self.ordner / "Auftrag.md").write_text(
            "# Auftrag zu Ticket #2700: Neuer Bau Test\n\n" + _rolle_block("ticket", self.nr)
            + "## Erster Schritt\nx\n", encoding="utf-8")
        self.zweig = "ticket/2700-neuer-bau-test"
        self.ziele = [(self.ordner, self.zweig)]
        self.h7 = "aus"
        self.chat_agenten = [chat_eintrag("alt-1")]
        self.rename_fehler = False
        # Ist 2026-11-29: agent list nennt hostId auch fuer den Starter.
        self.starter_agenten[1].update(hostId="local", kind="chat")
        ausschluss = self.ordner / ".git" / "info" / "exclude"
        ausschluss.parent.mkdir(parents=True, exist_ok=True)
        ausschluss.write_text("/Auftrag.md\n", encoding="utf-8")

    def halte_stellung(self, nr, schluessel):
        self.calls.append(("halt", str(nr), schluessel))
        return self.h7, "Test-Tafel"

    def kennung(self, pid=None):
        return {"pid": 101 if pid is None else pid, "startzeit": "test-start"}

    def prozess_lebt(self, eigner):
        return eigner.get("pid") in (101, 202)

    def sitzungen_im(self, ordner):
        self.log.append(("sitzungen", str(ordner)))
        return [dict(a) for a in self.chat_agenten]

    def orca(self, *args):
        # E7.12l: das neue Chat-Rename ist vom Alt-Chat-Zustand getrennt.
        if args[:2] == ("chat", "rename") and args[3] == "neu-1" and args[5].startswith("#"):
            return super().orca(*args)
        if args[:2] == ("chat", "rename"):
            self.log.append(("orca", *args))
            if self.rename_fehler:
                raise ot.OrcaAusfall("Umbenennen kaputt")
            assert args[2] == "--session" and args[4] == "--name"
            ziel = next(a for a in self.chat_agenten if a["orcaSessionId"] == args[3])
            ziel["title"] = args[5]
            return {"ok": True}
        daten = super().orca(*args)
        if args == ("agent", "list"):
            daten["agents"].extend(dict(a) for a in self.chat_agenten)
        return daten


@pytest.fixture
def neustart_welt(tmp_path, monkeypatch):
    return FakeNeustart(tmp_path, monkeypatch)


@pytest.fixture
def fern_neustart_5329(tmp_path, monkeypatch):
    """V4: echte Fern-Python-Ausfuehrung, nur Rechner-/Prozessgrenzen ersetzt."""
    caller = FakeAuf(tmp_path / "caller", monkeypatch)
    target = FakeNeustart(tmp_path / "target", monkeypatch)
    target.starter_agenten = []  # der Starter lebt ausschliesslich am Aufrufer
    fern = Fern5329(caller, target, monkeypatch)
    transport = caller.orca
    gestartet = []

    def orca(*args, **kwargs):
        if args[:2] in (("agent", "launch"), ("chat", "rename")):
            fern.calls.append(args)
            assert "--environment" in args and args[args.index("--environment") + 1] == "Hans02"
            if args[:2] == ("agent", "launch"):
                gestartet.append(args)
                if caller.launch_fehler:
                    raise ot.Abbruch("Launch kaputt")
                return {"outcome": {"sessionId": "fern-neu", "kind": "chat"}}
            return {}
        if args[:2] == ("agent", "list") and "--worktree" in args:
            fern.calls.append(args)
            return {"agents": [chat_eintrag("fern-neu", "working")]}
        return transport(*args, **kwargs)

    monkeypatch.setattr(caller, "orca", orca)
    return caller, target, fern, gestartet


def test_5329_t12_neustart_fern(fern_neustart_5329, capsys):
    """T12 | naechster: test_neustart_normalfall_markiert_und_startet (nur lokal).
    Nur neu: Starter fehlt am Ziel, trotzdem genau ein Launch an Hans02, nie lokal.
    """
    caller, target, fern, gestartet = fern_neustart_5329
    assert ot.main(["neustart", "2700", "--rechner", "Hans02"], naht=caller) == 0
    assert len(gestartet) == 1
    assert ot.alt_chats_lesen(target.ordner) == {"alt-1"}
    assert target.chat_agenten[0]["title"].startswith("alt – nicht benutzen")
    assert caller.effects == []
    assert not [c for c in caller.calls if c[:2] == ("git", "fetch")]
    assert not orca_calls(target, "agent", "launch")
    assert "fremde-host" not in ohne_kontogrund(capsys.readouterr().err)
    # V7: zweiter Terminal-Abschnitt schliesst erst nach bestaetigtem Launch die
    # Ziel-Reservierung ab (R2 Doppelstart-Luecke), nicht etwa ein zweiter Launch.
    assert [a[:2] for a in fern.calls].count(("terminal", "create")) == 2
    daten = ot.selbst_snapshot(ot.selbst_pfad(target.ordner, "2700"))
    assert daten["zustand"] == "erledigt" and daten["neue_sitzung"] == "fern-neu"


@pytest.mark.parametrize("modus", ["pruefen", "vorbereitung-fehler", "h7"])
def test_5329_t12_schutzpfade(fern_neustart_5329, monkeypatch, capsys, modus):
    """T12-Schutz | naechster: test_neustart_alt_zeile_schreiben_scheitert_benennt_zurueck.
    Nur neu: Fern-Vorbereitung bleibt lesend bei pruefen/h7, nimmt vor Launch Markierung zurueck.
    """
    caller, target, _, gestartet = fern_neustart_5329
    vorher = (target.ordner / "Auftrag.md").read_bytes()
    if modus == "vorbereitung-fehler":
        def kaputt(*args):
            raise ot.Abbruch("Starter-Schreibung kaputt")
        monkeypatch.setattr(target, "starter_setzen", kaputt)
    if modus == "h7":
        target.h7 = "an"
    zusatz = ["--pruefen"] if modus == "pruefen" else []
    assert ot.main(["neustart", "2700", "--rechner", "Hans02", *zusatz], naht=caller) == (
        0 if modus == "pruefen" else 1)
    assert not gestartet
    assert target.chat_agenten[0]["title"] == "Arbeit alt-1"
    assert ot.alt_chats_lesen(target.ordner) == set()
    assert (target.ordner / "Auftrag.md").read_bytes() == vorher
    if modus != "vorbereitung-fehler":
        assert not orca_calls(target, "chat", "rename")
        assert not ot.selbst_pfad(target.ordner, "2700").exists()
    else:
        assert len(orca_calls(target, "chat", "rename")) == 2
        assert "Starter-Schreibung kaputt" in capsys.readouterr().err


@pytest.mark.parametrize("zusatz", [["--agent", "codex"], ["--model", "x"], ["--selbst"],
                                    ["--selbst", "--abbrechen"],
                                    ["--selbst", "--abbrechen", "--geprueft"], ["--trotzdem"]])
def test_5329_t12_argumente(fern_neustart_5329, zusatz):
    """T12-Argumente | naechster: test_neustart_prueft_startwerkzeug_wie_auf (lokal erlaubt).
    Nur neu: Fern-inkompatible Optionen sperren vor dem ersten Orca-Aufruf.
    """
    caller, target, fern, gestartet = fern_neustart_5329
    assert ot.main(["neustart", "2700", "--rechner", "Hans02", *zusatz], naht=caller) == 1
    assert not fern.calls and not gestartet and not orca_calls(target, "chat", "rename")


@pytest.mark.parametrize("rechner", ["", " ", "\t"])
def test_5329_t12_argument_rechner_leer(neustart_welt, capsys, rechner):
    """T12-Argument-leer | naechster: test_5329_t12_argumente (benannte Fern-Umgebung).
    Nur neu: leerer/blanker Rechner darf nicht in einen lokalen Neustart fallen.
    """
    w = neustart_welt
    vorher = (w.ordner / "Auftrag.md").read_bytes()
    log, calls, effects = list(w.log), list(w.calls), list(w.effects)
    with pytest.raises(SystemExit) as exc:
        ot.main(["neustart", "2700", "--rechner", rechner], naht=w)
    assert exc.value.code == 2
    assert "--rechner braucht eine nicht-leere Orca-Umgebung" in capsys.readouterr().err
    assert w.log == log and w.calls == calls and w.effects == effects
    assert (w.ordner / "Auftrag.md").read_bytes() == vorher
    assert w.chat_agenten[0]["title"] == "Arbeit alt-1"
    assert not ot.selbst_pfad(w.ordner, "2700").exists()


@pytest.mark.parametrize("rechner", ["local", "Hans02"])
def test_5329_t12b_neustart_selbst_fern_gesperrt(fern_neustart_5329, capsys, rechner):
    """T12b | naechster: test_neustart_starter_ist_nicht_das_ziel (nur lokaler Weg).
    Nur neu: local und eigener Rechner unter Alias (Starter-Id am Ziel) bleiben wirkungslos.
    """
    caller, target, fern, gestartet = fern_neustart_5329
    if rechner != "local":
        target.starter_agenten = [chat_eintrag("sess-mini-1")]
    vorher = (target.ordner / "Auftrag.md").read_bytes()
    assert ot.main(["neustart", "2700", "--rechner", rechner], naht=caller) == 1
    assert "Selbst-Neustart" in capsys.readouterr().err
    assert not gestartet and not orca_calls(target, "chat", "rename")
    assert (target.ordner / "Auftrag.md").read_bytes() == vorher
    if rechner == "local":
        assert not fern.calls


@pytest.mark.parametrize("wahl", [[], ["--agent", "claude"]])
def test_5329_t12c_alt_werkzeug_vor_umbenennen(fern_neustart_5329, capsys, wahl):
    """T12c | naechster: test_neustart_werkzeug_aus_altem_chat_codex_ohne_modell.
    Nur neu: fern darf codex nicht still durch den Claude-Launch ersetzt werden.
    """
    caller, target, _, gestartet = fern_neustart_5329
    target.chat_agenten[0]["agent"] = "codex"
    assert ot.main(["neustart", "2700", "--rechner", "Hans02", *wahl], naht=caller) == 1
    assert "Werkzeug des Alt-Chats ist codex" in capsys.readouterr().err
    assert not orca_calls(target, "chat", "rename") and not gestartet


@pytest.mark.parametrize("zustand", ["starter", "erledigt"])
def test_5329_t12d_ziel_merker(fern_neustart_5329, capsys, zustand):
    """T12d | naechster: test_selbst_erledigt_nachfolge_done_sperrt_starter_bis_trotzdem (lokal).
    Nur neu: Fern-Vorbereitung respektiert aktiven/erledigten Selbststart am Ziel.
    """
    caller, target, _, gestartet = fern_neustart_5329
    pfad = ot.selbst_pfad(target.ordner, "2700")
    anfang = "anmeldung" if zustand == "erledigt" else "starter"
    daten, _ = ot.selbst_reservieren(target, pfad, anfang)
    if zustand == "erledigt":
        ot.selbst_wechsel(pfad, daten["zeichen"], {anfang}, "erledigt", neue_sitzung="alt-1")
    assert ot.main(["neustart", "2700", "--rechner", "Hans02"], naht=caller) == 1
    assert not gestartet and not orca_calls(target, "chat", "rename")
    assert ot.selbst_snapshot(pfad)["zustand"] == zustand
    assert capsys.readouterr().err


def test_5329_t13_fremdhost_am_ziel(fern_neustart_5329, capsys):
    """T13 | naechster: test_neustart_rest_muss_done_und_lokal_sein (lokaler Starter).
    Nur neu: fremder Starter erlaubt niemals einen fremd gefuehrten Ziel-Chat.
    """
    caller, target, _, gestartet = fern_neustart_5329
    target.chat_agenten[0]["hostId"] = "dritter-rechner"
    assert ot.main(["neustart", "2700", "--rechner", "Hans02"], naht=caller) == 1
    assert "fremder oder unklarer hostId" in capsys.readouterr().err
    assert not gestartet and not orca_calls(target, "chat", "rename")


def test_5329_t14_launch_unklar_keine_ruecknahme(fern_neustart_5329, capsys):
    """T14 | naechster: test_fern_start_ohne_sitzungs_id_laut (auf, keine Alt-Markierung).
    Nur neu: misslungener Neustart-Launch behaelt die Alt-Markierung, startet nicht erneut.
    """
    caller, target, _, gestartet = fern_neustart_5329
    caller.launch_fehler = True
    assert ot.main(["neustart", "2700", "--rechner", "Hans02"], naht=caller) == 1
    assert "Start-Zustand unklar" in capsys.readouterr().err
    assert len(gestartet) == 1
    assert target.chat_agenten[0]["title"].startswith("alt – nicht benutzen")
    assert ot.alt_chats_lesen(target.ordner) == {"alt-1"}
    assert len(orca_calls(target, "chat", "rename")) == 1


@pytest.mark.parametrize("eltern", [True, False])
def test_5329_t14b_starter_nummer_fern(fern_neustart_5329, capsys, eltern):
    """T14b | naechster: test_fern_anlage_reicht_starter_ticket_durch (auf).
    Nur neu: Neustart uebertraegt #872 statt #2700, fehlende Eltern warnen ohne Abbruch.
    """
    caller, target, _, gestartet = fern_neustart_5329
    if not eltern:
        caller.starter_agenten = []
    assert ot.main(["neustart", "2700", "--rechner", "Hans02"], naht=caller) == 0
    text = (target.ordner / "Auftrag.md").read_text(encoding="utf-8")
    assert "Meldeweg: kommentar" in text
    assert "Starter-Ticket: #2700" not in text
    assert ("Starter-Ticket: #872" in text) == eltern
    assert "Alt-Chat: orca_session_id:alt-1" in text
    assert len(gestartet) == 1
    ausgabe = capsys.readouterr()
    assert ("Starter-Ticket nicht eingetragen" in ausgabe.out + ausgabe.err) == (not eltern)


@pytest.mark.parametrize("dritter", [False, True])
def test_5329_t18d_neustart_leeres_ziel(fern_neustart_5329, monkeypatch, capsys, dritter):
    """T18d-E4 | naechster: test_5329_t18d_ende_falsches_ziel (nur ende).
    Nur neu: Neustart hat keinen ordnerlosen Wiederlauf; Verweis nutzt die echte positionale Syntax.
    """
    caller, target, fern, gestartet = fern_neustart_5329
    target.ziele = []
    eintrag = {"path": "Q:/anderer-rechner/2700", "branch": "refs/heads/ticket/2700-bau", "hostId": "C"}
    # V4: Fernsicht-Lesung an ihrer Rechnergrenze; der zu pruefende E5-Router bleibt echt.
    # #5325: Herkunft je Eintrag statt je Pfad
    herkunft = ot._EintragHerkunft()
    herkunft.eintragen(eintrag, ("--environment", "C"))
    monkeypatch.setattr(ot, "lage_eintraege", lambda *a, **k: (
        ([eintrag], herkunft, []) if dritter else ([], ot._EintragHerkunft(), [])))
    assert ot.main(["neustart", "2700", "--rechner", "Hans02"], naht=caller) == 1
    err = capsys.readouterr().err
    assert ("neustart 2700 --rechner C" if dritter else "kein Ordner zu #2700") in err
    assert not gestartet and not orca_calls(target, "chat", "rename")
    assert [a[:2] for a in fern.calls].count(("terminal", "create")) == 1
    assert caller.effects == target.effects == []


def test_5329_r2_pruefen_abgeloester_merker(fern_neustart_5329, capsys):
    """R2-1 | naechster: test_5329_t12d_ziel_merker (nicht abgeloest).
    Nur neu: abgeloester Selbststart meldet beim Fern-Trockenlauf konsistent frei.
    """
    caller, target, _, gestartet = fern_neustart_5329
    pfad = ot.selbst_pfad(target.ordner, "2700")
    daten, _ = ot.selbst_reservieren(target, pfad, "anmeldung")
    ot.selbst_wechsel(pfad, daten["zeichen"], {"anmeldung"}, "erledigt", neue_sitzung="vorher")
    vorher = pfad.read_bytes()
    assert ot.main(["neustart", "2700", "--rechner", "Hans02", "--pruefen"], naht=caller) == 0
    ausgabe = capsys.readouterr()
    assert "Starter-Weg frei: ja" in ausgabe.out
    assert "Starter-Weg frei: nein" not in ausgabe.out
    assert pfad.read_bytes() == vorher
    assert not gestartet and not orca_calls(target, "chat", "rename")


@pytest.mark.parametrize("luecke", [False, True])
def test_5329_r2_neustart_ohne_lokalen_ordner(neustart_welt, monkeypatch, capsys, luecke):
    """R2-2 | naechster: test_5329_t18d_neustart_leeres_ziel (mit --rechner).
    Nur neu: auch ohne --rechner muss die vollstaendige Fernsicht gelesen werden.
    """
    w = neustart_welt
    w.ziele = []
    eintrag = {"path": "Q:/2700", "branch": "refs/heads/ticket/2700-bau", "hostId": "C"}
    # #5325: Herkunft je Eintrag statt je Pfad
    herkunft = ot._EintragHerkunft()
    herkunft.eintragen(eintrag, ("--environment", "C"))
    monkeypatch.setattr(ot, "lage_eintraege", lambda *a, **k: (
        ([], ot._EintragHerkunft(), [("C", ("--environment", "C"), "nicht einsehbar", None)]) if luecke else
        ([eintrag], herkunft, [])))
    assert ot.main(["neustart", "2700"], naht=w) == 1
    assert ("nicht belegbar" if luecke else "neustart 2700 --rechner C") in capsys.readouterr().err
    assert not orca_calls(w, "chat", "rename") and not orca_calls(w, "agent", "launch")
    assert not w.effects


def test_5329_r2_frisch_aus_transport(fern_neustart_5329, monkeypatch):
    """T24/R2-3 | naechster: test_5329_t12_neustart_fern (gleiches Zielmodul).
    V7: E7 kehrt Praemisse um: ausschliesslich Ziel-Fassungen, kein Mischstand.
    """
    import types
    caller, _, _, gestartet = fern_neustart_5329
    ziel_aufrufe = []
    globale = dict(vars(ot))
    for name in ("neustart_eintraege", "neustart_frisch", "fern_neustart_vor_ort"):
        original = getattr(ot, name)
        ziel = types.FunctionType(original.__code__, globale, name, original.__defaults__)
        ziel.__kwdefaults__ = original.__kwdefaults__
        def markiert(*a, _name=name, _ziel=ziel, **kw):
            ziel_aufrufe.append(_name)
            return _ziel(*a, **kw)
        globale[name] = markiert
        monkeypatch.setattr(sys.modules["orca_ticket"], name, markiert)
    # Auch Hilfsfunktionen muessen an die markierten Ziel-Globals binden.
    for name in ("neustart_plan", "neustart_ausfuehren"):
        original = getattr(ot, name)
        ziel = types.FunctionType(original.__code__, globale, name, original.__defaults__)
        ziel.__kwdefaults__ = original.__kwdefaults__
        globale[name] = ziel
    assert ot.main(["neustart", "2700", "--rechner", "Hans02"], naht=caller) == 0
    assert set(ziel_aufrufe) == {"fern_neustart_vor_ort", "neustart_eintraege", "neustart_frisch"}
    assert ziel_aufrufe[0] == "fern_neustart_vor_ort"
    assert len(gestartet) == 1


@pytest.mark.parametrize("launch_fehler", [False, True])
def test_5329_r2_reservierung_bis_launch(fern_neustart_5329, monkeypatch, launch_fehler):
    """R2-4 | naechster: test_5329_t12d_ziel_merker (Merker schon vor erstem Aufruf).
    Nur neu: zweiter Aufruf im Versand/Launch-Spalt bleibt ohne Wirkung, auch bei Fehlstart.
    """
    caller, target, _, gestartet = fern_neustart_5329
    caller.launch_fehler = launch_fehler
    original = caller.orca
    ueberlappungen = []
    pfad = ot.selbst_pfad(target.ordner, "2700")
    def orca(*a, **kw):
        if a[:2] == ("agent", "launch"):
            vorher = (target.ordner / "Auftrag.md").read_bytes()
            renames = len(orca_calls(target, "chat", "rename"))
            with pytest.raises(ot.Abbruch, match="kein zweiter Start|Neustart laeuft|Nachfolge"):
                ot.fern_neustart_vor_ort(target, "2700", "anderer-starter", None,
                                        None, "872", False, "Hans02")
            assert (target.ordner / "Auftrag.md").read_bytes() == vorher
            assert len(orca_calls(target, "chat", "rename")) == renames
            ueberlappungen.append(True)
        return original(*a, **kw)
    monkeypatch.setattr(caller, "orca", orca)
    assert ot.main(["neustart", "2700", "--rechner", "Hans02"], naht=caller) == int(launch_fehler)
    assert ueberlappungen == [True] and len(gestartet) == 1
    daten = ot.selbst_snapshot(pfad)
    assert daten["zustand"] == ("unklar" if launch_fehler else "erledigt")
    if launch_fehler:
        assert ot.main(["neustart", "2700", "--rechner", "Hans02"], naht=caller) == 1
        assert len(gestartet) == 1
    else:
        assert daten["neue_sitzung"] == "fern-neu"


@pytest.mark.parametrize("fehler", ["h7", "werkzeug", "arbeitet"])
def test_5329_r2_pruefen_verweigerung_ist_lesend(fern_neustart_5329, capsys, fehler):
    """R2-Hinweis | naechster: test_5329_t12_schutzpfade (h7 ohne --pruefen).
    Nur neu: lesende Verweigerung meldet keinen moeglicherweise geaenderten Teilzustand.
    """
    caller, target, fern, gestartet = fern_neustart_5329
    if fehler == "h7":
        target.h7 = "an"
    elif fehler == "werkzeug":
        target.chat_agenten[0]["agent"] = "codex"
    else:
        target.chat_agenten[0]["state"] = "working"
    vorher = (target.ordner / "Auftrag.md").read_bytes()
    assert ot.main(["neustart", "2700", "--rechner", "Hans02", "--pruefen"], naht=caller) == 1
    ausgabe = capsys.readouterr()
    assert "Trockenlauf" in ausgabe.out
    assert "teilweise geaendert" not in ausgabe.out + ausgabe.err
    assert not gestartet and not orca_calls(target, "chat", "rename")
    assert (target.ordner / "Auftrag.md").read_bytes() == vorher
    assert not ot.selbst_pfad(target.ordner, "2700").exists()
    assert not [s for s in fern.output if s.startswith("KS_ENDE_FEHLER")]


def test_5329_r2_abschlussausfall_sperrt(fern_neustart_5329, monkeypatch, capsys):
    """R2-4-Abschluss | naechster: test_5329_t14_launch_unklar_keine_ruecknahme.
    Nur neu: erfolgreicher Launch, aber Abschluss-Transport defekt, bleibt gesperrt.
    """
    caller, target, _, gestartet = fern_neustart_5329
    original = caller.orca
    anlagen = []
    def orca(*a, **kw):
        if a[:2] == ("terminal", "create"):
            anlagen.append(True)
            if len(anlagen) == 2:
                raise ot.Abbruch("Abschluss-Verbindung ausgefallen")
        return original(*a, **kw)
    monkeypatch.setattr(caller, "orca", orca)
    assert ot.main(["neustart", "2700", "--rechner", "Hans02"], naht=caller) == 1
    assert "Abschluss am Ziel nicht bestaetigt" in capsys.readouterr().err
    assert ot.selbst_snapshot(ot.selbst_pfad(target.ordner, "2700"))["zustand"] == "unklar"
    assert len(gestartet) == 1
    assert ot.main(["neustart", "2700", "--rechner", "Hans02"], naht=caller) == 1
    assert len(gestartet) == 1


def test_neustart_normalfall_markiert_und_startet(neustart_welt, capsys):
    w = neustart_welt
    assert ot.main(["neustart", "2700"], naht=w) == 0
    assert w.chat_agenten[0]["title"] == "alt – nicht benutzen · Arbeit alt-1"
    assert ot.alt_chats_lesen(w.ordner) == {"alt-1"}
    assert (w.ordner / "Auftrag.md").read_text(encoding="utf-8").count(
        "Alt-Chat: orca_session_id:alt-1\n") == 1
    # E7.12l: Alt-Chat markieren, danach neuen Chat benennen.
    assert len(orca_calls(w, "chat", "rename")) == 2
    assert orca_calls(w, "chat", "rename")[0][2:4] == ("--session", "alt-1")
    assert len(orca_calls(w, "agent", "launch")) == 1
    out = capsys.readouterr().out
    assert "alt-1" in out and "neu-1" in out and "alter Titel: 'Arbeit alt-1'" in out
    assert "alter Tab bleibt (Titel „alt – nicht benutzen“, nichts zu tun)" in out


def test_neustart_zweiter_lauf_beispiel_35(neustart_welt, capsys):
    """Beide Laeufe echt treiben: die erste Alt-Zeile entsteht nicht durch eine Test-Abkuerzung."""
    w = neustart_welt
    assert ot.main(["neustart", "2700"], naht=w) == 0
    w.chat_agenten.append(chat_eintrag("neu-1"))
    assert ot.main(["neustart", "2700"], naht=w) == 0
    assert ot.alt_chats_lesen(w.ordner) == {"alt-1", "neu-1"}
    assert len(orca_calls(w, "agent", "launch")) == 2
    renames = orca_calls(w, "chat", "rename")
    # E7.12l: jeder der beiden Launches benennt zusaetzlich den neuen Chat.
    assert [(a[3], a[5]) for a in renames] == [
        ("alt-1", "alt – nicht benutzen · Arbeit alt-1"),
        ("neu-1", "#2700 Neuer Bau Test"),
        ("neu-1", "alt – nicht benutzen · Arbeit neu-1"),
        ("neu-1", "#2700 Neuer Bau Test")]

    assert w.chat_agenten[0]["title"] == "alt – nicht benutzen · Arbeit alt-1"
    assert w.chat_agenten[1]["title"] == "alt – nicht benutzen · Arbeit neu-1"
    assert "alter Tab bleibt" in capsys.readouterr().out


def test_neustart_geschlossener_alt_tab_nicht_mehr_gelistet_sperrt_nicht(neustart_welt):
    """Hans schliesst den alten Tab und Orca listet ihn nicht mehr: die Zeile bleibt, der
    naechste Neustart laeuft."""
    w = neustart_welt
    ot.alt_chat_setzen(w.ordner, "weg")
    assert ot.main(["neustart", "2700"], naht=w) == 0
    assert ot.alt_chats_lesen(w.ordner) == {"weg", "alt-1"}
    assert len(orca_calls(w, "agent", "launch")) == 1


@pytest.mark.schwer(
    warum_nicht_leichter="Nur ein frischer Interpreter mit scripts/ als Suchpfad zeigt Wurzel-Importe einschliesslich Namensraum- und relativer Importe.",
    zustaendig="ticket-2678 / E7.11h",
)
def test_alt_chat_zeile_ohne_nebendatei_aus_frischem_prozess(tmp_path):
    """Echter Aufrufweg: nur `scripts/` im Suchpfad (wie `python scripts/orca_ticket.py`), und im
    Ticket-Ordner entsteht keine zweite Datei, die `ende` als unbekannt wertete."""
    (tmp_path / "Auftrag.md").write_text("x\n", encoding="utf-8")
    code = ("import sys; sys.path[0] = sys.argv[1]; import orca_ticket as o; "
            "o.alt_chat_setzen(sys.argv[2], 'a'); o.alt_chat_setzen(sys.argv[2], 'b'); "
            "o.alt_chat_setzen(sys.argv[2], 'a', entfernen=True)")
    p = subprocess.run([sys.executable, "-B", "-c", code, str(ot.ROOT / "scripts"), str(tmp_path)],
                       capture_output=True, text=True, check=False, stdin=subprocess.DEVNULL,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000))
    assert p.returncode == 0, p.stderr
    assert [d.name for d in tmp_path.iterdir()] == ["Auftrag.md"]
    assert (tmp_path / "Auftrag.md").read_text(encoding="utf-8") == "x\nAlt-Chat: orca_session_id:b\n"


@pytest.mark.parametrize("state", ["working", "waiting", "blocked"])
def test_neustart_eingetragener_alt_chat_arbeitet_wieder(neustart_welt, capsys, state):
    w = neustart_welt
    ot.alt_chat_setzen(w.ordner, "vorher")
    w.chat_agenten.append(chat_eintrag("vorher", state=state))
    vorher = (w.ordner / "Auftrag.md").read_bytes()
    assert ot.main(["neustart", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "alter Chat vorher arbeitet wieder" in err
    assert "fertig werden lassen oder schließen" in err
    assert (w.ordner / "Auftrag.md").read_bytes() == vorher
    assert orca_calls(w, "chat", "rename") == [] and orca_calls(w, "agent", "launch") == []
    assert ("marke", "2700") not in w.log


def test_neustart_titel_marke_allein_ist_keine_ausnahme(neustart_welt, capsys):
    w = neustart_welt
    w.chat_agenten.append(chat_eintrag("nur-titel", title="alt – nicht benutzen · Arbeit"))
    assert ot.main(["neustart", "2700"], naht=w) == 1
    assert "2 erreichbare Chat-Sitzungen" in capsys.readouterr().err
    assert orca_calls(w, "chat", "rename") == [] and orca_calls(w, "agent", "launch") == []


def test_neustart_umbenennen_scheitert_kein_start(neustart_welt, capsys):
    """Beispiel 24 "bricht ab, aendert nichts": Auftrag.md byte-gleich, keine Marke, kein gh."""
    w = neustart_welt
    w.rename_fehler = True
    vorher = (w.ordner / "Auftrag.md").read_bytes()
    gh_vorher = [c for c in w.calls if c[0] == "gh"]
    assert ot.main(["neustart", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Umbenennen nicht erfolgreich" in err and "von Hand umbenennen oder schließen" in err
    assert w.chat_agenten[0]["title"] == "Arbeit alt-1"
    assert (w.ordner / "Auftrag.md").read_bytes() == vorher
    assert [c for c in w.log if c[0] in ("auftrag", "rolle", "starter", "starter-ticket", "marke", "board")] == []
    assert [c for c in w.calls if c[0] == "gh"] == gh_vorher == []
    assert len(orca_calls(w, "chat", "rename")) == 1 and orca_calls(w, "agent", "launch") == []


def test_neustart_alt_zeile_schreiben_scheitert_benennt_zurueck(neustart_welt, monkeypatch, capsys):
    w = neustart_welt
    schreiben = ot.alt_chat_setzen

    def scheitert(ordner, sid, *, entfernen=False):
        if not entfernen:
            raise OSError("Auftrag schreibgeschuetzt")
        return schreiben(ordner, sid, entfernen=True)

    monkeypatch.setattr(ot, "alt_chat_setzen", scheitert)
    assert ot.main(["neustart", "2700"], naht=w) == 1
    assert "alter Titel wiederhergestellt" in capsys.readouterr().err
    assert w.chat_agenten[0]["title"] == "Arbeit alt-1"
    assert ot.alt_chats_lesen(w.ordner) == set()
    assert len(orca_calls(w, "chat", "rename")) == 2 and orca_calls(w, "agent", "launch") == []


@pytest.mark.parametrize("fehler", ["umbenennen", "zeile"])
def test_neustart_rueckweg_fehler_laut_ohne_wiederholung(neustart_welt, monkeypatch, capsys, fehler):
    w = neustart_welt
    original = w.orca
    schreiben = ot.alt_chat_setzen

    def rename(*args):
        if args[:2] == ("chat", "rename") and args[5] == "Arbeit alt-1" and fehler == "umbenennen":
            w.log.append(("orca", *args))
            raise ot.OrcaAusfall("Rueckname kaputt")
        return original(*args)

    def zeile(ordner, sid, *, entfernen=False):
        if entfernen and fehler == "zeile":
            raise OSError("Rueckzeile kaputt")
        return schreiben(ordner, sid, entfernen=entfernen)

    def prompt(*args):
        raise ot.Abbruch("vor Launch kaputt")

    monkeypatch.setattr(w, "orca", rename)
    monkeypatch.setattr(ot, "alt_chat_setzen", zeile)
    monkeypatch.setattr(ot, "sitzungs_prompt", prompt)
    assert ot.main(["neustart", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Handgriff" in err and "gescheitert" in err
    if fehler == "umbenennen":
        assert "orca chat rename --session alt-1 --name" in err
        assert ot.alt_chats_lesen(w.ordner) == set()
    else:
        assert "Alt-Chat: orca_session_id:alt-1 entfernen" in err
        assert w.chat_agenten[0]["title"] == "Arbeit alt-1"
    assert len(orca_calls(w, "chat", "rename")) == 2 and orca_calls(w, "agent", "launch") == []


@pytest.mark.parametrize("state", ["working", "waiting", "blocked"])
def test_neustart_alt_chat_wacht_nach_markierung_auf(neustart_welt, monkeypatch, capsys, state):
    w = neustart_welt
    schreiben = ot.alt_chat_setzen

    def aufwecken(ordner, sid, *, entfernen=False):
        schreiben(ordner, sid, entfernen=entfernen)
        if not entfernen:
            w.chat_agenten[0]["state"] = state

    monkeypatch.setattr(ot, "alt_chat_setzen", aufwecken)
    assert ot.main(["neustart", "2700"], naht=w) == 1
    assert "alter Chat alt-1 arbeitet wieder" in capsys.readouterr().err
    assert orca_calls(w, "agent", "launch") == []
    assert w.chat_agenten[0]["title"] == "Arbeit alt-1" and ot.alt_chats_lesen(w.ordner) == set()


def test_auf_ignoriert_alt_chat_zeile_nicht_und_erhaelt_auftrag(neustart_welt, capsys):
    """Echte Legacy-Auftragspruefung und Starter-Schreiber; `auf` bleibt ohne Ausnahme-Menge."""
    w = neustart_welt
    ot.alt_chat_setzen(w.ordner, "alt-1")
    assert not w.auftrag_offen(w.ordner, "2700")
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert "ist erreichbar" in capsys.readouterr().out
    assert ot.alt_chats_lesen(w.ordner) == {"alt-1"}
    assert orca_calls(w, "agent", "launch") == [] and orca_calls(w, "chat", "rename") == []
    w.offen["alt-1"] = False
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert len(orca_calls(w, "agent", "launch")) == 1
    assert ot.alt_chats_lesen(w.ordner) == {"alt-1"}
    assert "## Erster Schritt\nx" in (w.ordner / "Auftrag.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("modus", [["--pruefen"], []])
def test_neustart_prueft_startwerkzeug_wie_auf(neustart_welt, capsys, modus):
    w = neustart_welt
    w.installierte = [a for a in w.installierte if a["id"] != "claude"]
    assert ot.main(["neustart", "2700", *modus], naht=w) == 1
    ausgabe = capsys.readouterr()
    text = ausgabe.out if modus else ausgabe.err
    assert "in Orca nicht installiert" in text and "codex" in text
    assert ("orca", "agent", "installed") in w.log
    assert orca_calls(w, "chat", "rename") == [] and orca_calls(w, "agent", "launch") == []
    assert ("marke", "2700") not in w.log


# --- Befund #1123 (2026-11-29): Start-Werkzeug aus dem Feld `agent` des alten Chats ----------


@pytest.mark.parametrize("zweck_fehlt", [False, True])
def test_neustart_werkzeug_aus_altem_chat_opencode_mit_vorgabe_modell(
        neustart_welt, capsys, karte, monkeypatch, zweck_fehlt):
    """Der alte Chat lief opencode: der Neustart startet opencode mit dem Vorgabe-Modell nach
    derselben Regel wie `auf` (`modell_aufloesen`, gemeinsam genutzt, nicht kopiert)."""
    w = neustart_welt
    from oc_v2_live_hilfen import clean_gate_copy
    clean_gate_copy(w.basis_dir / "2700")  # healthy target installation, real canary
    w.chat_agenten[0]["agent"] = "opencode"
    if zweck_fehlt:
        import modellkarte
        monkeypatch.setattr(modellkarte, "einzweck_modelle", lambda: [])
        assert ot.main(["neustart", "2700"], naht=w) == 1
        assert "Tabelle C" in capsys.readouterr().err
        assert orca_calls(w, "agent", "launch") == []
        assert ot.selbst_snapshot(ot.selbst_pfad(w.ordner, "2700"))["zustand"] == "zurueckgezogen"
        return
    assert ot.main(["neustart", "2700"], naht=w) == 0
    launch = orca_calls(w, "agent", "launch")[0]
    assert launch[launch.index("--agent") + 1] == "opencode"
    assert launch[launch.index("--model") + 1] == ot.OPENCODE_VORGABE_MODELL
    assert "--surface" not in launch
    out = capsys.readouterr().out
    assert f"Werkzeug opencode · Modell {ot.OPENCODE_VORGABE_MODELL}" in out


def test_neustart_werkzeug_aus_altem_chat_codex_ohne_modell(neustart_welt, capsys):
    """`agent: codex` startet codex, ohne Modell und ohne `--surface` (wie `auf`)."""
    w = neustart_welt
    w.chat_agenten[0]["agent"] = "codex"
    assert ot.main(["neustart", "2700"], naht=w) == 0
    launch = orca_calls(w, "agent", "launch")[0]
    assert launch[launch.index("--agent") + 1] == "codex"
    assert "--model" not in launch and "--surface" not in launch


def test_neustart_ohne_agent_feld_bricht_vor_wirkung_ab(neustart_welt, capsys):
    """Fehlt das Feld `agent`, bricht der Lauf vor jeder Wirkung ab; Handgriff: `--agent` angeben."""
    w = neustart_welt
    w.chat_agenten[0].pop("agent")
    vorher = (w.ordner / "Auftrag.md").read_bytes()
    assert ot.main(["neustart", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "nennt kein Werkzeug" in err and "--agent" in err
    assert orca_calls(w, "chat", "rename") == [] and orca_calls(w, "agent", "launch") == []
    assert (w.ordner / "Auftrag.md").read_bytes() == vorher and ("marke", "2700") not in w.log


def test_neustart_werkzeug_des_alten_chats_nicht_installiert_bricht_ab(neustart_welt, capsys):
    """Ein alter Chat mit nicht installiertem Werkzeug bricht vor jeder Wirkung ab, mit der
    Liste der installierten und dem Handgriff `--agent` - kein stiller Rueckfall."""
    w = neustart_welt
    w.chat_agenten[0]["agent"] = "pi"
    w.installierte = [a for a in w.installierte if a["id"] != "pi"]
    vorher = (w.ordner / "Auftrag.md").read_bytes()
    assert ot.main(["neustart", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "in Orca nicht installiert" in err and "--agent" in err
    assert orca_calls(w, "chat", "rename") == [] and orca_calls(w, "agent", "launch") == []
    assert (w.ordner / "Auftrag.md").read_bytes() == vorher and ("marke", "2700") not in w.log


def test_neustart_agent_ueberschreibt_mit_hinweis(neustart_welt, capsys):
    """`--agent` ueberschreibt das Werkzeug des alten Chats; die Ausgabe nennt die Abweichung
    ausdruecklich (keine stille Aenderung)."""
    w = neustart_welt
    w.chat_agenten[0]["agent"] = "opencode"
    assert ot.main(["neustart", "2700", "--agent", "claude"], naht=w) == 0
    launch = orca_calls(w, "agent", "launch")[0]
    assert launch[launch.index("--agent") + 1] == "claude"
    assert "--surface" in launch and "--model" not in launch
    assert "Start-Werkzeug claude per --agent statt opencode aus dem alten Chat" \
        in capsys.readouterr().out


def test_neustart_agent_gleich_altem_werkzeug_ohne_hinweis(neustart_welt, capsys):
    """`--agent` mit dem Werkzeug des alten Chats: Start ohne Abweichungs-Hinweis."""
    w = neustart_welt
    w.chat_agenten[0]["agent"] = "codex"
    assert ot.main(["neustart", "2700", "--agent", "codex"], naht=w) == 0
    launch = orca_calls(w, "agent", "launch")[0]
    assert launch[launch.index("--agent") + 1] == "codex"
    out = capsys.readouterr().out
    assert "per --agent statt" not in out


def zwei_alt_chats(w, erster, zweiter):
    """Zwei vermerkte Alt-Chats (Fortsetzung ohne Umbenennen). `updatedAt` ist wie in Orca eine
    Ganzzahl (Millisekunden) und steht nur an einem Eintrag: es darf nicht entscheiden."""
    ot.alt_chat_setzen(w.ordner, "alt-1")
    ot.alt_chat_setzen(w.ordner, "alt-2")
    w.chat_agenten = [chat_eintrag("alt-1", agent=erster),
                      chat_eintrag("alt-2", agent=zweiter, updatedAt=1795942800000)]
    if erster is None:
        del w.chat_agenten[0]["agent"]


@pytest.mark.parametrize("erster,grund", [("codex", "verschiedene Werkzeuge"),
                                          (None, "alt-1 nennt kein Werkzeug")])
def test_neustart_fortsetzung_uneinheitliches_werkzeug_bricht_ab(neustart_welt, capsys, erster, grund):
    w = neustart_welt
    zwei_alt_chats(w, erster, "opencode")
    vorher = (w.ordner / "Auftrag.md").read_bytes()
    assert ot.main(["neustart", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert grund in err and "`--agent <Werkzeug>` angeben" in err
    assert "orca_ticket.py auf 2700 --agent <Werkzeug>`" in err
    assert orca_calls(w, "chat", "rename") == [] and orca_calls(w, "agent", "launch") == []
    assert (w.ordner / "Auftrag.md").read_bytes() == vorher and ("marke", "2700") not in w.log


@pytest.mark.parametrize("erster", ["codex", None])
def test_neustart_fortsetzung_agent_loest_uneinheitlichkeit(neustart_welt, capsys, erster):
    w = neustart_welt
    zwei_alt_chats(w, erster, "opencode")
    assert ot.main(["neustart", "2700", "--agent", "codex"], naht=w) == 0
    launch = orca_calls(w, "agent", "launch")[0]
    assert launch[launch.index("--agent") + 1] == "codex"
    assert "per --agent statt" in capsys.readouterr().out


@pytest.mark.parametrize("alt,extra,wahl", [
    ("opencode", [], f" --agent opencode --model {ot.OPENCODE_VORGABE_MODELL}"),
    ("codex", [], " --agent codex"),
    ("claude", [], " --agent claude"),
    ("claude", ["--agent", "codex"], " --agent codex"),
])
@pytest.mark.parametrize("fall", ["vor-launch", "unklar", "h7-an"])
def test_neustart_handgriff_traegt_werkzeug_und_modell(
        neustart_welt, monkeypatch, capsys, karte, fall, alt, extra, wahl):
    w = neustart_welt
    w.chat_agenten[0]["agent"] = alt

    def prompt_kaputt(*args):
        raise ot.Abbruch("vor Launch kaputt")

    if fall == "vor-launch":
        monkeypatch.setattr(ot, "sitzungs_prompt", prompt_kaputt)
    elif fall == "unklar":
        w.launch_fehler = True
    else:
        w.h7 = "an"
    assert ot.main(["neustart", "2700", *extra], naht=w) == 1
    err = capsys.readouterr().err
    befehl = "neustart" if fall == "unklar" else "auf"
    assert f"`python scripts/orca_ticket.py {befehl} 2700{wahl}`" in err
    assert "orca_ticket.py auf 2700`" not in err and "orca_ticket.py neustart 2700`" not in err


@pytest.mark.parametrize("extra,wahl", [([], " --agent <Werkzeug>"),
                                        (["--agent", "codex"], " --agent codex")])
def test_neustart_handgriff_ohne_bestimmten_chat(neustart_welt, capsys, extra, wahl):
    """Ohne alten Chat steht das ausdrueckliche `--agent` bzw. der Platzhalter im Befehl."""
    w = neustart_welt
    w.chat_agenten = []
    assert ot.main(["neustart", "2700", "--pruefen", *extra], naht=w) == 1
    assert f"`python scripts/orca_ticket.py auf 2700{wahl}`" in capsys.readouterr().out


@pytest.mark.parametrize("extra,wahl", [
    (["--agent", "gibtsnicht"], " --agent <Werkzeug>"),
    (["--agent", "opencode", "--model", "gesperrt/x"], " --agent opencode"),
])
def test_neustart_handgriff_empfiehlt_nichts_abgelehntes(neustart_welt, capsys, karte, extra, wahl):
    w = neustart_welt
    assert ot.main(["neustart", "2700", *extra], naht=w) == 1
    assert f"`python scripts/orca_ticket.py auf 2700{wahl}`" in capsys.readouterr().err
    assert orca_calls(w, "chat", "rename") == [] and orca_calls(w, "agent", "launch") == []


def test_neustart_fortsetzung_gleiches_werkzeug_gilt(neustart_welt, capsys, karte):
    w = neustart_welt
    from oc_v2_live_hilfen import clean_gate_copy
    clean_gate_copy(w.basis_dir / "2700")  # healthy target installation, real canary
    zwei_alt_chats(w, "opencode", "opencode")
    assert ot.main(["neustart", "2700"], naht=w) == 0
    launch = orca_calls(w, "agent", "launch")[0]
    assert launch[launch.index("--agent") + 1] == "opencode"
    assert launch[launch.index("--model") + 1] == ot.OPENCODE_VORGABE_MODELL
    # E7.12l: keine Alt-Markierung, nur der neue Chat-Name nach Launch.
    assert orca_calls(w, "chat", "rename") == [
        ("chat", "rename", "--session", "neu-1", "--name", "#2700 Neuer Bau Test")]
    assert "kein erneutes Umbenennen" in capsys.readouterr().out


def test_neustart_pruefen_nennt_werkzeug_modell_und_quelle(neustart_welt, capsys, karte):
    """`--pruefen` nennt das gewaehlte Werkzeug, das Modell und dessen Quelle (alter Chat)."""
    w = neustart_welt
    w.chat_agenten[0]["agent"] = "opencode"
    assert ot.main(["neustart", "2700", "--pruefen"], naht=w) == 0
    out = capsys.readouterr().out
    assert (f"Start-Werkzeug: opencode · Quelle: alter Chat alt-1 · "
            f"Modell: {ot.OPENCODE_VORGABE_MODELL}") in out
    assert orca_calls(w, "agent", "launch") == []


def test_neustart_pruefen_nennt_agent_als_quelle(neustart_welt, capsys):
    """`--pruefen --agent` nennt `--agent` als Quelle des Werkzeugs."""
    w = neustart_welt
    w.chat_agenten[0]["agent"] = "opencode"
    assert ot.main(["neustart", "2700", "--pruefen", "--agent", "claude"], naht=w) == 0
    out = capsys.readouterr().out
    assert "Start-Werkzeug: claude · Quelle: --agent" in out
    assert orca_calls(w, "agent", "launch") == []


@pytest.mark.parametrize("modus", [["--pruefen"], []])
def test_neustart_geschlossenes_terminal_wird_uebergangen(neustart_welt, capsys, modus):
    w = neustart_welt
    w.chat_agenten = [chat_eintrag("alt-1"),
                      {"orcaSessionId": "term-1", "kind": "terminal", "state": "done",
                       "hostId": "local"}]
    w.offen["term-1"] = False
    assert ot.main(["neustart", "2700", *modus], naht=w) == 0
    out = capsys.readouterr().out
    if modus:
        assert "wuerde den einen Chat umbenennen" in out
        assert orca_calls(w, "chat", "rename") == []
    else:
        assert "alter Chat umbenannt" in out
        assert len(orca_calls(w, "agent", "launch")) == 1


def test_neustart_neu_erschienenes_erreichbares_terminal_bricht_ab(
        neustart_welt, monkeypatch, capsys):
    """Gegenprobe zu Einwand 2: ein nach der Vorbereitung erreichbar auftauchendes Terminal
    steht nicht in der Ausnahme-Menge und bricht vor dem Umbenennen ab."""
    w = neustart_welt
    neustart_bereit(w, monkeypatch)
    board = w.board

    def board_fertig():
        ergebnis = board()
        w.chat_agenten.append({"orcaSessionId": "term-neu", "kind": "terminal",
                               "state": "done", "hostId": "local"})
        return ergebnis

    monkeypatch.setattr(w, "board", board_fertig)
    assert ot.main(["neustart", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Terminal-Sitzung term-neu ist erreichbar" in err
    assert_zurueckgenommen(w)


def test_neustart_zwei_erreichbare_chats_bricht_vor_aenderung_ab(neustart_welt, capsys):
    w = neustart_welt
    w.chat_agenten = [chat_eintrag("alt-1"), chat_eintrag("alt-2")]
    assert ot.main(["neustart", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "2 erreichbare Chat-Sitzungen" in err and "Handgriff" in err
    assert orca_calls(w, "chat", "rename") == [] and orca_calls(w, "agent", "launch") == []
    assert ("marke", "2700") not in w.log


def test_neustart_kein_erreichbarer_chat_nennt_handgriff(neustart_welt, capsys):
    w = neustart_welt
    w.chat_agenten = []
    assert ot.main(["neustart", "2700", "--pruefen"], naht=w) == 1
    out = capsys.readouterr().out
    assert "0 erreichbare Chat-Sitzungen" in out and "Chat der Sitzung ticket-2700" in out


def test_neustart_starter_ist_nicht_das_ziel(neustart_welt, capsys):
    w = neustart_welt
    w.chat_agenten = [chat_eintrag("sess-mini-1")]
    assert ot.main(["neustart", "2700", "--pruefen"], naht=w) == 1
    assert "Starter-Sitzung" in capsys.readouterr().out


def test_neustart_state_working_wartet_auf_das_zugende(neustart_welt, capsys):
    w = neustart_welt
    w.chat_agenten = [chat_eintrag("alt-1", state="working")]
    assert ot.main(["neustart", "2700", "--pruefen"], naht=w) == 1
    assert "laeuft noch (state: working)" in capsys.readouterr().out


def test_neustart_h7_an_verweigert_sich(neustart_welt, capsys):
    w = neustart_welt
    w.h7 = "an"
    assert ot.main(["neustart", "2700"], naht=w) == 1
    assert "Tafel h7 steht auf an" in capsys.readouterr().err
    assert orca_calls(w, "chat", "rename") == [] and orca_calls(w, "agent", "launch") == []


def test_neustart_start_unklar_startet_keinen_zweiten_chat(neustart_welt, capsys):
    w = neustart_welt
    w.launch_fehler = True
    assert ot.main(["neustart", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Start unklar" in err and "neuer Chat nicht gefunden" in err and "kein zweiter Start" in err
    assert len(orca_calls(w, "agent", "launch")) == 1


@pytest.mark.parametrize("nachpruefung", ["leer", "ausfall", "mehrere", "ohne-id"])
def test_neustart_unklar_handgriff_erst_pruefen_dann_erneut(neustart_welt, monkeypatch, capsys, nachpruefung):
    w = neustart_welt
    w.launch_fehler = nachpruefung != "ohne-id"
    lesen, orca = w.sitzungen_im, w.orca

    def sitzungen(ordner):
        eintraege = lesen(ordner)
        if orca_calls(w, "agent", "launch"):
            if nachpruefung == "ausfall":
                raise ot.OrcaAusfall("Nachpruefung ausgefallen")
            if nachpruefung == "mehrere":
                return eintraege + [chat_eintrag("neu-a"), chat_eintrag("neu-b")]
        return eintraege

    def antwort(*args):
        ergebnis = orca(*args)
        if nachpruefung == "ohne-id" and args[:2] == ("agent", "launch"):
            return {"ok": True}
        return ergebnis

    monkeypatch.setattr(w, "sitzungen_im", sitzungen)
    monkeypatch.setattr(w, "orca", antwort)
    assert ot.main(["neustart", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Start unklar" in err and "kein zweiter Start" in err
    assert "Wiederholen:" not in err
    assert "Handgriff: in Orca pruefen, ob ein neuer Chat im Ordner" in err
    assert ("erst wenn keiner laeuft, `python scripts/orca_ticket.py neustart 2700 "
            "--agent claude` erneut") in err
    assert "python scripts/orca_ticket.py auf" not in err
    assert "Wiederholung prueft selbst" not in err
    assert len(orca_calls(w, "agent", "launch")) == 1


def test_auf_start_unklar_verweist_weiter_auf_die_sitzungs_pruefung(neustart_welt, capsys):
    w = neustart_welt
    w.chat_agenten, w.launch_fehler = [], True
    assert ot.main(["auf", "2700"], naht=w) == 1
    assert "Wiederholung prueft selbst auf laufende Sitzung" in capsys.readouterr().err


@pytest.mark.parametrize("alter_tab", ["offen", "geschlossen"])
def test_neustart_zweiter_lauf_nach_unklarem_start_startet_genau_einmal(neustart_welt, capsys, alter_tab):
    """Der Handgriff traegt: erster Lauf unklar, kein neuer Chat; zweiter echter Lauf startet."""
    w = neustart_welt
    w.launch_fehler = True
    assert ot.main(["neustart", "2700"], naht=w) == 1
    assert ot.alt_chats_lesen(w.ordner) == {"alt-1"}
    capsys.readouterr()
    w.launch_fehler = False
    w.offen["alt-1"] = alter_tab == "offen"
    assert ot.main(["neustart", "2700", "--pruefen"], naht=w) == 0
    assert "ohne erneutes Umbenennen" in capsys.readouterr().out
    assert len(orca_calls(w, "agent", "launch")) == 1
    assert ot.main(["neustart", "2700"], naht=w) == 0
    out = capsys.readouterr().out
    assert "kein erneutes Umbenennen (eingetragene Alt-Chats: alt-1)" in out and "neu-1" in out
    assert len(orca_calls(w, "agent", "launch")) == 2
    # E7.12l: eine Alt-Markierung plus Name nach dem erfolgreichen zweiten Launch.
    assert len(orca_calls(w, "chat", "rename")) == 2
    assert (w.ordner / "Auftrag.md").read_text(encoding="utf-8").count("Alt-Chat: ") == 1


@pytest.mark.parametrize("neuer", [
    chat_eintrag("neu-doch-da", state="working"),
    {"orcaSessionId": "neu-term", "kind": "terminal", "state": "done", "hostId": "local"},
])
def test_neustart_zweiter_lauf_mit_neuem_chat_startet_nicht_nochmal(neustart_welt, capsys, neuer):
    w = neustart_welt
    w.launch_fehler = True
    assert ot.main(["neustart", "2700"], naht=w) == 1
    capsys.readouterr()
    w.launch_fehler = False
    w.chat_agenten.append(dict(neuer))
    vorher = (w.ordner / "Auftrag.md").read_bytes()
    assert ot.main(["neustart", "2700"], naht=w) == 1
    assert neuer["orcaSessionId"] in capsys.readouterr().err
    assert len(orca_calls(w, "agent", "launch")) == 1
    assert len(orca_calls(w, "chat", "rename")) == 1
    assert (w.ordner / "Auftrag.md").read_bytes() == vorher


@pytest.mark.parametrize("ausgang", ["vor-launch", "unklar", "aufgewacht", "neue-sitzung"])
def test_neustart_fortsetzung_fehlerfaelle_lassen_alt_chats_stehen(neustart_welt, monkeypatch, capsys, ausgang):
    w = neustart_welt
    ot.alt_chat_setzen(w.ordner, "alt-1")
    board = w.board

    def board_fertig():
        ergebnis = board()
        if ausgang == "aufgewacht":
            w.chat_agenten[0]["state"] = "working"
        elif ausgang == "neue-sitzung":
            w.chat_agenten.append(chat_eintrag("dazu"))
        return ergebnis

    def prompt_kaputt(*args):
        raise ot.Abbruch("vor Launch kaputt")

    monkeypatch.setattr(w, "board", board_fertig)
    if ausgang == "vor-launch":
        monkeypatch.setattr(ot, "sitzungs_prompt", prompt_kaputt)
    w.launch_fehler = ausgang == "unklar"
    assert ot.main(["neustart", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    if ausgang == "unklar":
        assert "eingetragene Alt-Chats bleiben markiert (Sitzungen alt-1)" in err
        assert "kein zweiter Start" in err
    else:
        assert "Start vor Launch gescheitert" in err and "nichts umbenannt" in err
    assert ot.alt_chats_lesen(w.ordner) == {"alt-1"}
    assert orca_calls(w, "chat", "rename") == []
    assert len(orca_calls(w, "agent", "launch")) == int(ausgang == "unklar")


def test_neustart_unvollstaendiger_auftrag_behaelt_alt_chat_zeilen(neustart_welt):
    """Die Nachhol-Schreibung nach dem Umbenennen verwirft keine Alt-Chat-Zeile."""
    w = neustart_welt
    ot.alt_chat_setzen(w.ordner, "frueher")
    (w.ordner / ".git" / "info" / "exclude").write_text("", encoding="utf-8")
    assert w.auftrag_offen(w.ordner, "2700")
    assert ot.main(["neustart", "2700"], naht=w) == 0
    assert ("auftrag", "ticket") in w.log
    assert ot.alt_chats_lesen(w.ordner) == {"frueher", "alt-1"}
    assert len(orca_calls(w, "agent", "launch")) == 1


def assert_zurueckgenommen(w):
    assert w.chat_agenten[0]["title"] == "Arbeit alt-1" and ot.alt_chats_lesen(w.ordner) == set()
    assert len(orca_calls(w, "chat", "rename")) == 2 and orca_calls(w, "agent", "launch") == []


def test_neustart_markenfehler_nimmt_umbenennen_zurueck(neustart_welt, capsys):
    w = neustart_welt
    w.marke_fehler = True
    assert ot.main(["neustart", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Start vor Launch gescheitert" in err and "gh kaputt" in err and "Handgriff" in err
    assert_zurueckgenommen(w)


def test_neustart_pruefen_zeigt_fund_ohne_wirkung(neustart_welt, capsys):
    w = neustart_welt
    assert ot.main(["neustart", "2700", "--pruefen"], naht=w) == 0
    out = capsys.readouterr().out
    assert "Trockenlauf neustart #2700" in out and "ruhender Chat" in out
    assert "Echter Lauf: wuerde den einen Chat umbenennen" in out
    assert orca_calls(w, "chat", "rename") == [] and orca_calls(w, "agent", "launch") == []
    assert ("marke", "2700") not in w.log


def test_neustart_pruefen_bei_h7_an_meldet_verweigerung(neustart_welt, capsys):
    w = neustart_welt
    w.h7 = "an"
    assert ot.main(["neustart", "2700", "--pruefen"], naht=w) == 1
    out = capsys.readouterr().out
    assert "verweigert sich bei Tafel h7 = an" in out and orca_calls(w, "chat", "rename") == []


def neustart_bereit(w, monkeypatch):
    w.chat_agenten = [chat_eintrag("alt-1")]


def test_neustart_launch_ohne_id_ist_unklar(neustart_welt, monkeypatch, capsys):
    w = neustart_welt
    neustart_bereit(w, monkeypatch)
    orca = w.orca

    def ohne_id(*args):
        antwort = orca(*args)
        return {"ok": True} if args[:2] == ("agent", "launch") else antwort

    monkeypatch.setattr(w, "orca", ohne_id)
    assert ot.main(["neustart", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Start unklar" in err and "kein zweiter Start" in err and "Handgriff" in err
    assert len(orca_calls(w, "agent", "launch")) == 1


def test_neustart_umbenennen_ist_erste_schreibende_wirkung(neustart_welt, monkeypatch):
    w = neustart_welt
    neustart_bereit(w, monkeypatch)
    vorher = (w.ordner / "Auftrag.md").read_bytes()
    original = w.orca
    gesehen = []

    def pruefen(*args):
        if args[:2] == ("chat", "rename"):
            gesehen.append(((w.ordner / "Auftrag.md").read_bytes(),
                            [c[0] for c in w.log if c[0] in ("auftrag", "starter", "marke", "board")]))
        return original(*args)

    monkeypatch.setattr(w, "orca", pruefen)
    assert ot.main(["neustart", "2700"], naht=w) == 0
    # E7.12l: auch der neue Name wird gesetzt, aber erst nach Vorbereitung und Launch.
    assert gesehen == [(vorher, []), ((w.ordner / "Auftrag.md").read_bytes(),
                                     ["starter", "marke", "board"])]
    assert ("marke", "2700") in w.log and len(orca_calls(w, "agent", "launch")) == 1


@pytest.mark.parametrize("fehler", ["auftrag", "werkstueck", "worktree-liste", "sitzungsliste"])
def test_neustart_vorbereitungsfehler_nie_gestartet(neustart_welt, monkeypatch, capsys, fehler):
    w = neustart_welt
    neustart_bereit(w, monkeypatch)

    def scheitert(*a, **k):
        raise ot.Abbruch("Vorbereitungsfehler " + fehler)

    if fehler == "auftrag":
        monkeypatch.setattr(w, "starter_setzen", scheitert)
    elif fehler == "werkstueck":
        w.projekt_name = "probe"
        # V4: Projektanlage ist die Fremdrepo-Grenze dieses Ablauf-Tests.
        monkeypatch.setattr(w, "grundkopie_pfad", scheitert, raising=False)
    elif fehler == "worktree-liste":
        w.orca_liste_gekuerzt = True
    else:
        monkeypatch.setattr(w, "sitzungen_im", scheitert)
    assert ot.main(["neustart", "2700"], naht=w) == 1
    assert capsys.readouterr().err
    if fehler == "auftrag":        # erst die schreibende Vorbereitung, also nach dem Umbenennen
        assert_zurueckgenommen(w)
    else:                          # lesende Pruefung vor dem Umbenennen
        assert orca_calls(w, "chat", "rename") == [] and orca_calls(w, "agent", "launch") == []


@pytest.mark.parametrize("kind,state,host", [
    ("terminal", "working", "local"), ("chat", "working", "local"),
    ("chat", "done", "fremder-host"),
])
def test_neustart_rest_muss_done_und_lokal_sein(neustart_welt, monkeypatch, capsys, kind, state, host):
    w = neustart_welt
    neustart_bereit(w, monkeypatch)
    w.chat_agenten.append(chat_eintrag("rest", state=state, hostId=host, kind=kind))
    vorher = (w.ordner / "Auftrag.md").read_bytes()
    assert ot.main(["neustart", "2700"], naht=w) == 1
    assert "Handgriff" in capsys.readouterr().err
    assert orca_calls(w, "chat", "rename") == [] and orca_calls(w, "agent", "launch") == []
    assert (w.ordner / "Auftrag.md").read_bytes() == vorher and ("marke", "2700") not in w.log


@pytest.mark.parametrize("fehlt", ["starter", "host"])
def test_neustart_starter_host_muss_belegt_sein(neustart_welt, monkeypatch, capsys, fehlt):
    w = neustart_welt
    neustart_bereit(w, monkeypatch)
    if fehlt == "starter":
        w.starter_agenten.pop()
    else:
        w.starter_agenten[1].pop("hostId")
    assert ot.main(["neustart", "2700"], naht=w) == 1
    assert "Starter-Sitzung" in capsys.readouterr().err
    assert orca_calls(w, "chat", "rename") == [] and ("marke", "2700") not in w.log


def test_neustart_nichts_gestartet_ist_abbruch(neustart_welt, monkeypatch, capsys):
    w = neustart_welt
    neustart_bereit(w, monkeypatch)
    lesen = w.sitzungen_im

    def terminal_kommt_dazu(ordner):
        eintraege = lesen(ordner)
        if any(c[0] == "starter" for c in w.log):
            eintraege.append({"orcaSessionId": "terminal", "kind": "terminal", "state": "working"})
        return eintraege

    monkeypatch.setattr(w, "sitzungen_im", terminal_kommt_dazu)
    assert ot.main(["neustart", "2700"], naht=w) == 1
    assert "nichts gestartet" in capsys.readouterr().err
    assert_zurueckgenommen(w)


def test_neustart_unklare_nachpruefung_nennt_teilwirkung(neustart_welt, monkeypatch, capsys):
    w = neustart_welt
    neustart_bereit(w, monkeypatch)
    w.launch_fehler = True

    def scheitert():
        raise ot.OrcaAusfall("Nachpruefung ausgefallen")

    lesen = w.sitzungen_im
    monkeypatch.setattr(w, "sitzungen_im", lambda o: scheitert()
                        if orca_calls(w, "agent", "launch") else lesen(o))
    assert ot.main(["neustart", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    for text in ("alter Chat bleibt markiert", "Start unklar", "kein zweiter Start", "Handgriff", "Nachpruefung ausgefallen"):
        assert text in err
    assert len(orca_calls(w, "agent", "launch")) == 1


def test_neustart_unklar_findet_neuen_chat_ohne_zweiten_launch(neustart_welt, monkeypatch, capsys):
    w = neustart_welt
    neustart_bereit(w, monkeypatch)
    orca = w.orca

    def gestartet_antwort_verloren(*a):
        if a[:2] == ("agent", "launch"):
            w.chat_agenten.append(chat_eintrag("neu-trotz-fehler"))
            w.launch_fehler = True
        return orca(*a)

    monkeypatch.setattr(w, "orca", gestartet_antwort_verloren)
    assert ot.main(["neustart", "2700"], naht=w) == 0
    out = capsys.readouterr().out
    assert "neuer Chat gefunden (neu-trotz-fehler)" in out and "kein zweiter Start" in out
    assert "alter Chat bleibt markiert" in out and len(orca_calls(w, "agent", "launch")) == 1


@pytest.mark.parametrize("befehl", ["auf", "neustart"])
@pytest.mark.parametrize("lokal", [True, False])
def test_start_ausgelassener_host_nur_mit_lokalem_ordner(neustart_welt, monkeypatch, capsys, befehl, lokal):
    w = neustart_welt
    neustart_bereit(w, monkeypatch)
    orca = w.orca

    def fremdhost(*a):
        daten = orca(*a)
        if a[:2] in (("agent", "list"), ("worktree", "list")):
            daten["hostScope"]["omittedHostIds"] = ["fremder-host"]
            if a[:2] == ("worktree", "list"):
                for eintrag in daten["worktrees"]:
                    eintrag["hostId"] = "local" if lokal else "fremder-host"
        return daten

    monkeypatch.setattr(w, "orca", fremdhost)
    # Naht.sitzungen_im echt ausfuehren: genau hier war die Vollstaendigkeits-Luecke.
    def mit_ordner(*a):
        if a[:2] == ("agent", "list") and "--worktree" in a:
            return {"agents": [], "truncated": False, "hostScope": {"omittedHostIds": ["fremder-host"]}}
        return fremdhost(*a)

    monkeypatch.setattr(w, "orca", mit_ordner)
    if befehl == "auf":
        monkeypatch.setattr(w, "sitzungen_im", lambda o: ot.Naht.sitzungen_im(w, o))
        assert ot.main(["auf", "2700"], naht=w) == (0 if lokal else 1)
        assert len(orca_calls(w, "agent", "launch")) == int(lokal)
    else:
        assert ot.main(["neustart", "2700", "--pruefen"], naht=w) == (0 if lokal else 1)
    if not lokal:
        assert "unvollst" in capsys.readouterr().err
    # E7.12l: nur ein tatsaechlicher lokaler auf-Launch benennt den neuen Chat.
    assert orca_calls(w, "chat", "rename") == ([
        ("chat", "rename", "--session", "neu-1", "--name", "#2700 Neuer Bau Test")
    ] if lokal and befehl == "auf" else [])


@pytest.mark.parametrize("zeitpunkt", ["ticket", "starter", "board"])
@pytest.mark.parametrize("zustand", ["working", "waiting", "blocked", None])
def test_neustart_frischer_zustand_verhindert_umbenennen(
        neustart_welt, monkeypatch, capsys, zeitpunkt, zustand):
    """Wechsel vor dem Umbenennen bzw. in der Vorbereitung: nur Systemgrenzen ersetzt."""
    w = neustart_welt
    neustart_bereit(w, monkeypatch)
    methode = {"ticket": "ticket_holen", "starter": "starter_setzen", "board": "board"}[zeitpunkt]
    original = getattr(w, methode)
    vorher = (w.ordner / "Auftrag.md").read_bytes()

    def aufwecken(*args):
        ergebnis = original(*args)
        w.chat_agenten[0]["state"] = zustand
        return ergebnis

    monkeypatch.setattr(w, methode, aufwecken)
    assert ot.main(["neustart", "2700"], naht=w) != 0
    assert "Handgriff" in capsys.readouterr().err
    if zeitpunkt == "ticket":
        assert orca_calls(w, "chat", "rename") == [] and orca_calls(w, "agent", "launch") == []
        assert (w.ordner / "Auftrag.md").read_bytes() == vorher
        assert ("starter",) not in w.log and ("marke", "2700") not in w.log
    else:
        assert_zurueckgenommen(w)


@pytest.mark.parametrize("fehler", ["fehlt", "doppelt", "ausfall"])
def test_neustart_zustand_vor_umbenennen_nicht_lesbar(neustart_welt, monkeypatch, capsys, fehler):
    w = neustart_welt
    neustart_bereit(w, monkeypatch)
    holen, lesen = w.ticket_holen, w.sitzungen_im
    geplant = []                       # ab hier ist die Plan-Liste gelesen

    def ticket_gelesen(*args):
        ergebnis = holen(*args)
        geplant.append(True)
        if fehler == "fehlt":
            w.chat_agenten.clear()
        elif fehler == "doppelt":
            w.chat_agenten.append(dict(w.chat_agenten[0]))
        return ergebnis

    def frisch(ordner):
        if fehler == "ausfall" and geplant:
            raise ot.OrcaAusfall("Frische Sitzungsliste nicht lesbar")
        return lesen(ordner)

    monkeypatch.setattr(w, "ticket_holen", ticket_gelesen)
    monkeypatch.setattr(w, "sitzungen_im", frisch)
    assert ot.main(["neustart", "2700"], naht=w) != 0
    assert "Handgriff" in capsys.readouterr().err
    assert orca_calls(w, "chat", "rename") == [] and orca_calls(w, "agent", "launch") == []


@pytest.mark.parametrize("zeitpunkt", ["ticket_holen", "board"])
@pytest.mark.parametrize("kind", ["chat", "terminal"])
def test_neustart_neue_sitzung_seit_dem_plan_bricht_ab(neustart_welt, monkeypatch, capsys, kind, zeitpunkt):
    w = neustart_welt
    neustart_bereit(w, monkeypatch)
    original = getattr(w, zeitpunkt)

    def dazu(*args):
        ergebnis = original(*args)
        neuer = chat_eintrag("neu-2")
        neuer["kind"] = kind
        w.chat_agenten.append(neuer)
        return ergebnis

    monkeypatch.setattr(w, zeitpunkt, dazu)
    assert ot.main(["neustart", "2700"], naht=w) != 0
    assert "Handgriff" in capsys.readouterr().err
    if zeitpunkt == "board":
        assert_zurueckgenommen(w)
    else:
        assert orca_calls(w, "chat", "rename") == [] and orca_calls(w, "agent", "launch") == []


def test_neustart_fehler_vor_launch_nimmt_markierung_zurueck(neustart_welt, monkeypatch, capsys):
    w = neustart_welt
    neustart_bereit(w, monkeypatch)

    def prompt_kaputt(*args):
        raise ot.Abbruch("Lesepflicht nicht lesbar")

    monkeypatch.setattr(ot, "sitzungs_prompt", prompt_kaputt)
    assert ot.main(["neustart", "2700"], naht=w) != 0
    err = capsys.readouterr().err
    assert "Start vor Launch gescheitert" in err and "Handgriff" in err
    assert "alter Titel wiederhergestellt" in err and "Alt-Chat-Zeile entfernt" in err
    assert w.chat_agenten[0]["title"] == "Arbeit alt-1"
    assert ot.alt_chats_lesen(w.ordner) == set()
    assert len(orca_calls(w, "chat", "rename")) == 2 and orca_calls(w, "agent", "launch") == []


class FakeFremdNeustart(FakeNeustart, FakeFremdAuf):
    """Orca-/Git-/Legacy-Naht fuer Projekt-Tickets, gleicher Start- und Neustart-Code."""


def test_projekt_zweiter_neustart_erhaelt_alt_zeilen_hinter_werkstueck(tmp_path, monkeypatch):
    """Beispiel 35 am Projekt-Ticket: der Werkstueck-Abschnitt steht am Dateiende, sein Ersetzen
    laesst die `Alt-Chat:`-Zeile dahinter stehen."""
    w = FakeFremdNeustart(tmp_path, monkeypatch)
    neustart_bereit(w, monkeypatch)
    assert ot.main(["neustart", "2700"], naht=w) == 0
    w.chat_agenten.append(chat_eintrag("neu-1"))
    assert ot.main(["neustart", "2700"], naht=w) == 0
    text = (w.ordner / "Auftrag.md").read_text(encoding="utf-8")
    assert text.index("## Werkstück") < text.index("Alt-Chat: orca_session_id:neu-1")
    w.chat_agenten.append(chat_eintrag("neu-2"))
    assert ot.main(["neustart", "2700"], naht=w) == 0
    assert ot.alt_chats_lesen(w.ordner) == {"alt-1", "neu-1", "neu-2"}
    text = (w.ordner / "Auftrag.md").read_text(encoding="utf-8")
    assert text.count("## Werkstück") == 1 and text.count("Starter: orca_session_id:") == 1
    assert len(orca_calls(w, "agent", "launch")) == 3


@pytest.mark.parametrize("modus", ["auf", "neustart", "pruefen"])
@pytest.mark.parametrize("lokal", [True, False])
def test_projekt_start_ausgelassener_host(tmp_path, monkeypatch, capsys, modus, lokal):
    w = FakeFremdNeustart(tmp_path, monkeypatch)
    neustart_bereit(w, monkeypatch)
    if modus == "auf":
        w.chat_agenten = []
    orca = w.orca

    def fremdhost(*args):
        daten = orca(*args)
        if args[:2] in (("agent", "list"), ("worktree", "list")):
            daten["hostScope"]["omittedHostIds"] = ["fremder-host"]
        if args[:2] == ("worktree", "list"):
            for eintrag in daten["worktrees"]:
                eintrag["hostId"] = "local" if lokal else "fremder-host"
        return daten

    monkeypatch.setattr(w, "orca", fremdhost)
    argv = ["neustart", "2700", "--pruefen"] if modus == "pruefen" else [modus, "2700"]
    assert ot.main(argv, naht=w) == (0 if lokal else 1)
    ausgabe = capsys.readouterr()
    if modus == "pruefen":
        assert w.werkstueck_dir is None and orca_calls(w, "chat", "rename") == []
        assert orca_calls(w, "agent", "launch") == [] and ("marke", "2700") not in w.log
        if lokal:
            assert "Werkstueck" in ausgabe.out and "nicht geprueft" in ausgabe.out
            assert "wuerde den einen Chat umbenennen" not in ausgabe.out
    elif lokal:
        assert w.werkstueck_dir.is_dir()
        assert w.werkstueck_eintrag["parentWorktreeId"] == "r::" + str(w.ordner)
        assert len(orca_calls(w, "agent", "launch")) == 1
        # E7.12l: neuer Chat-Name bei auf und neustart, Alt-Markierung nur bei neustart.
        assert len(orca_calls(w, "chat", "rename")) == 1 + int(modus == "neustart")
    else:
        assert "unvollst" in ausgabe.err
        assert w.werkstueck_dir is None and orca_calls(w, "chat", "rename") == []
        assert orca_calls(w, "agent", "launch") == []


# --- E7.12f: Kind arbeitet nach FERTIG wieder (Beispiele 43 bis 46) ------------------------------------

ARBEITET = {"orcaSessionId": "kind-1", "state": "working"}
FERTIG = {"orcaSessionId": "kind-1", "state": "done"}


def _arbeitet(w, wert, *ordner):
    for p in ordner or (w.target,):
        w.sitzungen[ot.norm(p)] = wert


def _wieder_offen(w):
    return [e for e in w.effects if e[:2] == ("gh", "issue") and e[2] == "reopen"]


def test_e712f_lesen1_arbeitet_bricht_vor_jeder_wirkung_ab(welt, capsys):
    """Beispiel 43: Kind arbeitet wieder - `ende` endet, bevor irgendetwas geschieht."""
    _arbeitet(welt, [ARBEITET])
    assert run(welt, "--hans-wort", "schliessen") == 1
    err = capsys.readouterr().err
    assert "Kind arbeitet wieder" in err and "nichts geschlossen, nichts ger" in err
    assert "erst fertig werden lassen" in err
    assert welt.effects == [] and welt.calls != []
    assert welt.target.is_dir() and welt.state == "OPEN" and welt.branch and welt.entry
    assert not any(c[:2] == ("gh", "issue", "close") for c in welt.calls)
    assert not any(c[0] == "protokoll" for c in welt.calls)


@pytest.mark.parametrize("zustand", ["working", "blocked", "waiting"])
def test_e712f_lesen1_jeder_arbeitende_zustand(welt, capsys, zustand):
    _arbeitet(welt, [dict(ARBEITET, state=zustand)])
    assert run(welt, "--hans-wort", "schliessen") == 1
    assert f"Zustand {zustand}" in capsys.readouterr().err
    assert welt.effects == []


@pytest.mark.parametrize("sitzungen", [[], [FERTIG]])
def test_e712f_lesen1_ruht_oder_fertig_laeuft_wie_bisher(welt, capsys, sitzungen):
    """Beispiel 43 Schluss: ruht das Kind oder ist sein Chat geschlossen, laeuft `ende` wie bisher."""
    _arbeitet(welt, sitzungen)
    assert run(welt, "--hans-wort", "schliessen") == 0
    assert welt.state == "CLOSED" and not welt.target.is_dir()


@pytest.mark.parametrize("wert", [[{"orcaSessionId": "k", "state": None}],
                                   [{"orcaSessionId": "k"}],
                                   [{"orcaSessionId": "k", "state": "schlafend"}]])
def test_e712f_lesen1_unlesbarer_zustand_bricht_ab(welt, capsys, wert):
    """Beispiel 45 (Lesen 1): kein Raeumen auf ungepruefter Grundlage, nichts geschlossen."""
    _arbeitet(welt, wert)
    assert run(welt, "--hans-wort", "schliessen") == 1
    assert "Orca-Zustand nicht bestimmbar" in capsys.readouterr().err
    assert welt.effects == [] and welt.state == "OPEN" and welt.target.is_dir()


def test_e712f_lesen1_orca_ausfall_bricht_ab(welt, capsys):
    _arbeitet(welt, ot.OrcaAusfall("Orca nicht erreichbar"))
    assert run(welt, "--hans-wort", "schliessen") == 1
    assert "Orca-Zustand nicht bestimmbar" in capsys.readouterr().err
    assert welt.effects == []


def test_e712f_werkstueck_arbeitet_bricht_ab(tmp_path, monkeypatch, capsys):
    """Beispiel 43: auch ein arbeitendes Kind im Werkstueck-Ordner haelt den Lauf an."""
    w = FakeFremdEnde(tmp_path, monkeypatch)
    w.sitzungen[ot.norm(w.werk)] = [ARBEITET]
    assert run(w, "--hans-wort", "schliessen") == 1
    assert "Kind arbeitet wieder" in capsys.readouterr().err
    assert w.effects == [] and w.werk.is_dir() and w.target.is_dir() and w.state == "OPEN"


def test_e712f_lesen2_arbeitet_raeumt_nicht_und_oeffnet_wieder(welt, capsys):
    """Beispiel 43, zweiter Satz: Zustandswechsel nach Lesen 1 - `ende` bricht mit ehrlichem
    Stand ab und oeffnet das in diesem Lauf geschlossene Ticket wieder."""
    welt.sitzungen_folge[ot.norm(welt.target)] = [[], [ARBEITET]]
    assert run(welt, "--hans-wort", "schliessen") == 1
    err = capsys.readouterr().err
    assert "Kind arbeitet wieder" in err and "Räumen abgebrochen" in err
    assert "in diesem Lauf geschlossen und wieder geöffnet" in err
    assert welt.target.is_dir() and welt.state == "OPEN" and welt.branch and welt.entry
    assert not any(c[:2] == ("orca", "worktree") for c in welt.effects)
    offen = _wieder_offen(welt)
    assert offen and "Kind arbeitet wieder" in offen[-1][-1] and "kind-1" in offen[-1][-1]


def test_e712f_lesen2_arbeitet_schon_zu_ohne_reopen(welt, capsys):
    """Beispiel 46: im Sammel-Lauf war das Ticket schon zu - kein `gh issue reopen`."""
    welt.state = "CLOSED"
    welt.sitzungen_folge[ot.norm(welt.target)] = [[], [ARBEITET]]
    assert ot.main(["ende", "--alle-pruefen", "--sammel-wort", "ja", "--tickets", "2118"],
                   naht=welt) == 0
    out = capsys.readouterr().out
    assert "#2118: übersprungen: Kind arbeitet wieder" in out and "war schon zu" in out
    assert welt.target.is_dir() and not _wieder_offen(welt)
    assert not any(c[:2] == ("orca", "worktree") for c in welt.effects)


def test_e712f_lesen2_unlesbar_oeffnet_wieder_mit_kommentar(welt, capsys):
    """Beispiel 45 (Lesen 2): "nicht bestimmbar" gilt wie "arbeitet" (Vorgabe (d))."""
    welt.sitzungen_folge[ot.norm(welt.target)] = [[], ot.OrcaAusfall("Zeitgrenze")]
    assert run(welt, "--hans-wort", "schliessen") == 1
    err = capsys.readouterr().err
    assert "Orca-Zustand nicht bestimmbar" in err and "Zeitgrenze" in err
    offen = _wieder_offen(welt)
    assert offen and "Orca-Zustand nicht bestimmbar" in offen[-1][-1]
    assert welt.state == "OPEN" and welt.target.is_dir()
    assert not any(c[:2] == ("orca", "worktree") for c in welt.effects)


def test_e712f_lesen3_arbeitet_nennt_schon_geraeumte_werkstuecke(tmp_path, monkeypatch, capsys):
    """Beispiel 43: Wechsel erst vor `orca worktree rm` - Meldung nennt die schon geraeumten
    Werkstuecke."""
    w = FakeFremdEnde(tmp_path, monkeypatch)
    w.sitzungen_folge[ot.norm(w.werk)] = [[], []]
    w.sitzungen_folge[ot.norm(w.target)] = [[], [], [ARBEITET]]
    assert run(w, "--hans-wort", "schliessen samt Werkstueck") == 1
    err = capsys.readouterr().err
    assert "Kind arbeitet wieder" in err and "Werkstücke schon geräumt" in err
    assert str(w.werk) in err
    assert not w.werk.exists() and w.target.is_dir() and w.state == "OPEN"
    assert not any(e[:2] == ("orca", "worktree") for e in w.effects)
    assert _wieder_offen(w)


def test_e712f_reopen_scheitert_nennt_handgriff(welt, monkeypatch, capsys):
    welt.sitzungen_folge[ot.norm(welt.target)] = [[], [ARBEITET]]
    gh = welt.gh

    def gh_kaputt(*args):
        if args[:2] == ("issue", "reopen"):
            raise ot.Abbruch("Netz weg")
        return gh(*args)

    monkeypatch.setattr(welt, "gh", gh_kaputt)
    assert run(welt, "--hans-wort", "schliessen") == 1
    err = capsys.readouterr().err
    assert "Handgriff: `gh issue reopen 2118`" in err and "Netz weg" in err


def test_e712f_sammel_lesen1_ueberspringt_und_raeumt_andere(welt, capsys):
    """Beispiel 46 (g1): Kind arbeitet bei Lesen 1 - eine Zeile, Exit 0, die anderen laufen."""
    welt.state = "CLOSED"
    zweiter = welt.caller.parent / "spaeter raeumbar"
    zweiter.mkdir()
    welt.ziele.append((zweiter, "ticket/2119-spaeter"))
    welt.weitere_zweige.add("ticket/2119-spaeter")
    orca = welt.orca

    def orca_mit_zweitem(*args):
        if args[:2] == ("worktree", "rm") and str(zweiter) in args[3]:
            welt.effects.append(("orca", *args))
            zweiter.rmdir()
            return {}
        daten = orca(*args)
        if args[:2] == ("worktree", "list") and zweiter.exists():
            daten["worktrees"].append({"id": "repo-id::" + str(zweiter), "path": str(zweiter),
                                       "branch": "refs/heads/ticket/2119-spaeter", "repoId": "repo-id",
                                       "childWorktreeIds": [], "parentWorktreeId": None})
        return daten

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(welt, "orca", orca_mit_zweitem)
    _arbeitet(welt, [ARBEITET])
    try:
        assert ot.main(["ende", "--alle-pruefen", "--sammel-wort", "ja", "--tickets", "2118,2119"],
                       naht=welt) == 0
    finally:
        monkeypatch.undo()
    out = capsys.readouterr().out
    assert "#2118: übersprungen: Kind arbeitet wieder" in out
    assert "nichts geschlossen, nichts geräumt" in out
    assert welt.target.is_dir() and not zweiter.exists()


def test_e712f_sammel_lesen2_bleibt_kindarbeitet(tmp_path, monkeypatch):
    """Beispiel 46 (g2): der Untertyp kommt aus `beenden` heraus (nicht der pauschale Abbruch)."""
    w = FakeFremdEnde(tmp_path, monkeypatch)
    w.state = "CLOSED"
    b = ot.Befund(ot.Ziel(w.target, w.zweig), "raeumbar", "CLOSED", "aus", "Test",
                  werkstuecke=[ot.Werkstueck(ot.Ziel(w.werk, w.zweig), w.haupt, None)])
    w.sitzungen_folge[ot.norm(w.werk)] = [[], [ARBEITET]]
    with pytest.raises(ot.KindArbeitet) as exc:
        ot.beenden(w, b, "ja", sammel=True)
    assert "Kind arbeitet wieder" in str(exc.value)
    assert w.werk.is_dir()  # Lesen 2 kam vor dem ersten Werkstueck-Raeumen
    assert not any(e[:2] == ("orca", "worktree") for e in w.effects)


def test_e712f_sammel_anderer_abbruch_bleibt_exit1(welt, capsys):
    """Beispiel 46 (g3): Orca-Ausfall bei Lesen 1 beendet den Lauf wie bisher (Exit 1)."""
    welt.state = "CLOSED"
    zweiter = welt.caller.parent / "spaeter raeumbar"
    zweiter.mkdir()
    welt.ziele.append((zweiter, "ticket/2119-spaeter"))
    _arbeitet(welt, ot.OrcaAusfall("Orca nicht erreichbar"))
    assert ot.main(["ende", "--alle-pruefen", "--sammel-wort", "ja", "--tickets", "2118,2119"],
                   naht=welt) == 1
    assert "ABBRUCH" in capsys.readouterr().err


def test_e712f_einzel_lesen2_bleibt_abbruch_exit1(welt, capsys):
    """Beispiel 43/46 (g4): Einzel-Lauf bleibt ein Abbruch mit Exit 1."""
    welt.sitzungen_folge[ot.norm(welt.target)] = [[], [ARBEITET]]
    assert run(welt, "--hans-wort", "schliessen") == 1
    assert "Kind arbeitet wieder" in capsys.readouterr().err


def test_e712f_zwei_lesungen_ohne_werkstueck(welt):
    """2 Abfragen je Ordner ohne Werkstueck (Lesen 2 faellt mit Lesen 3 zusammen)."""
    assert run(welt, "--hans-wort", "schliessen") == 0
    assert len([c for c in welt.calls if c[0] == "sitzungen"]) == 2


def test_e712f_lesen1_vor_close_und_lesen3_vor_rm(welt):
    """Test (4): Lesen 1 vor `gh issue close`, die letzte Lesung vor `worktree rm`."""
    ereignisse = []
    orca, gh = welt.orca, welt.gh

    def orca_spur(*args):
        if args[:2] == ("worktree", "rm"):
            ereignisse.append("rm")
        return orca(*args)

    def gh_spur(*args):
        if args[:2] == ("issue", "close"):
            ereignisse.append("close")
        return gh(*args)

    welt.sitzungen[ot.norm(welt.target)] = []
    sitz = welt.sitzungen_im

    def sitzungen_spur(*args, **kwargs):
        ereignisse.append("lesen")
        return sitz(*args, **kwargs)

    welt.orca, welt.gh, welt.sitzungen_im = orca_spur, gh_spur, sitzungen_spur
    assert run(welt, "--hans-wort", "schliessen") == 0
    assert ereignisse[0] == "lesen" and "close" in ereignisse
    assert ereignisse.index("close") > 0 and ereignisse[-2:] == ["lesen", "rm"]


def test_e712f_orca_abfrage_bekommt_zeitgrenze_vom_aufrufer():
    """Der Hook-Aufruf reicht die Zeitgrenze an die Orca-Abfrage (Attrappe zaehlt mit)."""
    gesehen = []

    class N:
        def sitzungen_im(self, ordner, selektor=(), zeit=None):
            gesehen.append(zeit)
            return []

    ot.arbeitende_sitzungen(N(), "X:/x", zeit=2.5)
    assert gesehen == [2.5]


# E7.12i: neue Ablauftests ersetzen nur Prozesse/CLI/Uhr durch die Naht.
# Keine Schlafzeit, keine echte Orca-Sitzung, alle Merker unter tmp_path (H1–H7).
class FakeSelbst(FakeNeustart):
    def __init__(self, tmp_path, monkeypatch):
        super().__init__(tmp_path, monkeypatch)
        monkeypatch.chdir(self.ordner)
        monkeypatch.setenv(ot.SESSION_VAR, "alt-1")
        self.role = "ticket"
        self.pid = 101
        self.tote = set()
        self.nt = True
        self.folge = []
        self.pausen = 0
        self.start_argv = []
        self.beim_pause = None
        self.start_fehler = None
        self.gh_fehler = False
        self.send_fehler = False
        self.chat_agenten[0].update(state="working", updatedAt="stand-1")
        ot.starter_setzen(self.ordner / "Auftrag.md", "ursprung")
        ot.starter_ticket_setzen(self.ordner / "Auftrag.md", "872")

    @property
    def merker(self):
        return ot.selbst_pfad(self.ordner, self.nr)

    def windows(self):
        return self.nt

    def rolle(self, cwd):
        return self.role

    def prozess_beenden(self, eigner):
        assert ot.selbst_lesen(self.merker)["zustand"] == "zurueckgezogen"
        self.tote.add(eigner["pid"])

    def kennung(self, pid=None):
        return {"pid": self.pid if pid is None else pid, "startzeit": "test-start"}

    def prozess_lebt(self, eigner):
        return eigner.get("pid") in (101, 202) and eigner["pid"] not in self.tote

    def orca_pfad(self):
        return "C:/Test Orca/orca.exe"

    def claude_pfad(self):
        return "C:/Test Claude/claude.exe"

    def git(self, *args, **kw):
        if args == ("rev-parse", "--show-toplevel"):
            return SimpleNamespace(stdout=str(self.ordner))
        return super().git(*args, **kw)

    def abgekoppelt_starten(self, argv, cwd):
        self.start_argv.append((argv, cwd))
        if self.start_fehler:
            raise self.start_fehler
        self.tote.discard(202)
        return 202

    def pause(self):
        self.pausen += 1
        if self.beim_pause:
            self.beim_pause()
        elif self.start_argv:
            daten = ot.selbst_lesen(self.merker)
            ot.selbst_wechsel(self.merker, daten["zeichen"], {"anmeldung"}, "wartet",
                              eigner=self.kennung(202), erster_herzschlag="test-herzschlag")
        else:
            # Nur die Testattrappe hat einen Sicherheitswaechter gegen Endlosfehler.
            assert self.pausen < 100, "Warte-Schleife erreicht keinen beobachtbaren Endzustand"

    def sitzungen_im(self, ordner):
        if self.folge:
            schritt = self.folge.pop(0)
            if isinstance(schritt, Exception):
                raise schritt
            if isinstance(schritt, tuple):
                self.chat_agenten[0].update(state=schritt[0], updatedAt=schritt[1])
            else:
                self.chat_agenten[0]["state"] = schritt
        return super().sitzungen_im(ordner)

    def gh(self, *args, **kw):
        if args[:2] == ("issue", "comment"):
            self.log.append(("kommentar", *args))
            if self.gh_fehler:
                raise ot.Abbruch("gh offline")
            return "ok"
        return super().gh(*args, **kw)

    def orca(self, *args):
        if args[:2] == ("orchestration", "send"):
            self.log.append(("orca", *args))
            if self.send_fehler:
                raise ot.OrcaAusfall("Versand offline")
            return {"accepted": True}
        return super().orca(*args)


@pytest.fixture
def selbst_welt(tmp_path, monkeypatch):
    return FakeSelbst(tmp_path, monkeypatch)


def selbst_vormerken(w):
    """Eingabe fuer Teil B, wie sie Teil A vor dem WMI-Aufruf hinterlaesst."""
    daten, _ = ot.selbst_reservieren(w, w.merker, "anmeldung")
    return ot.selbst_wechsel(w.merker, daten["zeichen"], {"anmeldung"}, "anmeldung",
                            nr=w.nr, ordner=str(w.ordner), alt="alt-1", starter="ursprung",
                            rolle=w.role, agent=None, model=None, orca_pfad=w.orca_pfad())


def selbst_lauf(w):
    daten = selbst_vormerken(w)
    w.pid = 202
    return ot.main(["neustart", w.nr, "--selbst-lauf", str(w.merker),
                    "--zeichen", daten["zeichen"]], naht=w)


@pytest.mark.parametrize("h7", ["an", None])
def test_selbst_a_tafel_verweigert_ohne_merker(selbst_welt, monkeypatch, capsys, h7):
    w = selbst_welt
    w.h7 = h7
    if h7 is None:
        def unlesbar(*args):
            assert ot.selbst_lesen(w.merker)["zustand"] == "anmeldung"
            raise ot.Abbruch("unlesbar")
        monkeypatch.setattr(w, "halte_stellung", unlesbar)
    assert ot.main(["neustart", w.nr, "--selbst"], naht=w) == 1
    assert "--selbst verweigert sich" in capsys.readouterr().err
    assert not w.merker.exists() and not w.start_argv
    assert not orca_calls(w, "agent", "launch")


@pytest.mark.parametrize("h7", ["semi", "aus"])
def test_selbst_b_anmeldung_erst_herzschlag_keine_wirkung(selbst_welt, capsys, h7):
    w = selbst_welt
    w.h7 = h7
    vorher = (w.ordner / "Auftrag.md").read_bytes()
    assert ot.main(["neustart", w.nr, "--selbst"], naht=w) == 0
    daten = ot.selbst_lesen(w.merker)
    assert daten["zustand"] == "wartet" and daten["erster_herzschlag"]
    assert daten["orca_pfad"] == w.orca_pfad()
    assert len(w.start_argv) == 1 and "--selbst-lauf" in w.start_argv[0][0]
    assert w.pausen == 1
    assert (w.ordner / "Auftrag.md").read_bytes() == vorher
    assert not orca_calls(w, "chat", "rename") and not orca_calls(w, "agent", "launch")
    aus = capsys.readouterr().out
    assert "Nachfolge angemeldet" in aus and str(w.merker) in aus and "202" in aus


@pytest.mark.parametrize("fehler", ["zwei", "fremd", "starter", "ordner", "terminal", "host"])
def test_selbst_b_ungueltige_anmeldung_raeumt_eigenen_merker(selbst_welt, monkeypatch, fehler):
    w = selbst_welt
    if fehler == "zwei":
        w.chat_agenten.append(chat_eintrag("zweiter"))
    elif fehler == "fremd":
        monkeypatch.setenv(ot.SESSION_VAR, "fremd")
    elif fehler == "starter":
        # Abweichung (#4033, E1): "keine Starter-Zeile" ist jetzt zulaessig (T1.1); der Fall
        # prueft stattdessen die weiter verbotene Mehrdeutigkeit: zwei Zeilen -> Abbruch, kein Merker.
        with (w.ordner / "Auftrag.md").open("a", encoding="utf-8") as f:
            f.write("Starter: orca_session_id:zweiter\n")
    elif fehler == "ordner":
        monkeypatch.chdir(w.caller)
    elif fehler == "terminal":
        w.chat_agenten[0]["kind"] = "terminal"
    else:
        w.chat_agenten[0].pop("hostId")
    assert ot.main(["neustart", w.nr, "--selbst"], naht=w) == 1
    assert not w.merker.exists() and not w.start_argv


def test_selbst_c_entprellung_sechs_updated_reset_starter_mini_bleibt(selbst_welt):
    w = selbst_welt
    w.role = "planer"
    vorher = (w.ordner / "Auftrag.md").read_text(encoding="utf-8")
    w.folge = ["working", "done", "done", "working"] + [("done", "a")] * 5 + [("done", "b")] * 6
    assert selbst_lauf(w) == 0
    assert w.pausen == 14  # alle 15 Lesungen, kein Start beim Flackern/updatedAt-Wechsel
    daten = ot.selbst_lesen(w.merker)
    assert daten["zustand"] == "erledigt" and daten["neue_sitzung"] == "neu-1"
    text = (w.ordner / "Auftrag.md").read_text(encoding="utf-8")
    for z in vorher.splitlines():
        if z.startswith(("Starter:", "Starter-Ticket:")):
            assert z in text
    assert w.orca_befehl == (w.orca_pfad(),)
    assert len(orca_calls(w, "agent", "launch")) == 1
    # E7.12l: Alt-Markierung und neuer Chat-Name auch beim Selbst-Neustart.
    assert len(orca_calls(w, "chat", "rename")) == 2
    assert not orca_calls(w, "orchestration", "send")
    assert ".opencode/agent/ks-steuer.md" in orca_calls(w, "agent", "launch")[0][-1]
    # Derselbe Warte-Aufruf startet nie zweimal.
    assert ot.selbst_warten(w, w.merker, daten["zeichen"]) == 0
    assert len(orca_calls(w, "agent", "launch")) == 1


def test_selbst_c2_updated_at_als_zahl_zaehlt_ruhige_done_lesung(selbst_welt):
    """Orca liefert `updatedAt` als Zahl (gemessen 2026-12-09: 1796785780966). Fangt: Typ-Pruefung nur auf str."""
    w = selbst_welt
    w.folge = [("done", 1796785780966)] * 5 + [("done", 1796785780967)] * 6
    assert selbst_lauf(w) == 0
    assert w.pausen == 10  # 11 Lesungen: Zahlenwechsel setzt den Zaehler zurueck, Start erst nach sechs gleichen
    assert ot.selbst_lesen(w.merker)["zustand"] == "erledigt"
    assert len(orca_calls(w, "agent", "launch")) == 1


def test_selbst_d_h7_waehrend_warten_an(selbst_welt):
    w = selbst_welt
    w.h7 = "an"
    w.folge = ["done"] * 6
    assert selbst_lauf(w) == 1
    assert ot.selbst_lesen(w.merker)["zustand"] == "abgebrochen"
    assert not orca_calls(w, "agent", "launch")
    assert orca_calls(w, "orchestration", "send")[0][3] == "orca_session_id:alt-1"
    assert [a for a in w.log if a[0] == "kommentar"]


@pytest.mark.parametrize("anzahl", [1, 2])
@pytest.mark.parametrize("gh_fehler", [False, True])
def test_selbst_e_r_orca_wiederholung_lokaler_befund(selbst_welt, anzahl, gh_fehler, capsys):
    w = selbst_welt
    w.gh_fehler = gh_fehler
    w.folge = [ot.OrcaAusfall("offline")] * anzahl + ["done"] * 6
    vorher = (w.ordner / "Auftrag.md").read_bytes()
    assert selbst_lauf(w) == (0 if anzahl == 1 else 1)
    daten = ot.selbst_lesen(w.merker)
    assert daten["zustand"] == ("erledigt" if anzahl == 1 else "fehler")
    if anzahl == 2:
        assert not orca_calls(w, "orchestration", "send")
        assert not orca_calls(w, "chat", "rename")
        assert (w.ordner / "Auftrag.md").read_bytes() == vorher
        assert "offline" in w.merker.with_suffix(".log").read_text(encoding="utf-8")
        assert ot.main(["neustart", w.nr, "--pruefen"], naht=w) == 1
        aus = capsys.readouterr().out
        assert "Nachfolge: fehler" in aus and "Starter-Weg frei: ja" in aus
        if gh_fehler:
            assert "gh offline" in aus and "gh offline" in daten["meldefehler"]


def test_selbst_f_chat_geschlossen_ohne_meldung(selbst_welt):
    w = selbst_welt
    w.offen["alt-1"] = False
    assert selbst_lauf(w) == 0
    assert ot.selbst_lesen(w.merker)["zustand"] == "chat_geschlossen"
    assert not orca_calls(w, "orchestration", "send")
    assert not [a for a in w.log if a[0] == "kommentar"]


@pytest.mark.parametrize("zustand", ["anmeldung", "wartet", "startet", "starter", "unklar", "ruecknahme_offen"])
@pytest.mark.parametrize("tot", [False, True])
def test_selbst_g_o_zustandstabelle_beide_wege(selbst_welt, monkeypatch, capsys, zustand, tot):
    w = selbst_welt
    daten = selbst_vormerken(w)
    ot.selbst_wechsel(w.merker, daten["zeichen"], {"anmeldung"}, zustand, eigner=w.kennung(202))
    if tot:
        w.tote.add(202)
    frei = tot and zustand in ("anmeldung", "wartet")
    assert ("Starter-Weg frei: ja" in ot.selbst_bericht(w, w.merker)) is frei
    if not frei:
        assert ot.main(["neustart", w.nr, "--selbst"], naht=w) == 1
        w.role = "planer"
        monkeypatch.setenv(ot.SESSION_VAR, "sess-mini-1")
        assert ot.main(["neustart", w.nr], naht=w) == 1
        assert not orca_calls(w, "agent", "launch") and not w.start_argv
        if tot and zustand in ("startet", "starter"):
            assert ot.selbst_lesen(w.merker)["zustand"] == "unklar"
            assert "Start unklar" in capsys.readouterr().err
    else:
        assert ot.main(["neustart", w.nr, "--selbst"], naht=w) == 0
        assert len(w.start_argv) == 1


def test_selbst_h_abbrechen_beendet_wartenden_und_starter_frei(selbst_welt, monkeypatch):
    w = selbst_welt
    assert ot.main(["neustart", w.nr, "--selbst"], naht=w) == 0
    def ende():
        assert ot.selbst_lesen(w.merker)["zustand"] == "zurueckgezogen"
        w.tote.add(202)
    w.beim_pause = ende
    assert ot.main(["neustart", w.nr, "--selbst", "--abbrechen"], naht=w) == 0
    assert ot.selbst_lesen(w.merker)["zustand"] == "zurueckgezogen"
    w.role = "planer"
    monkeypatch.setenv(ot.SESSION_VAR, "sess-mini-1")
    w.chat_agenten[0]["state"] = "done"
    assert ot.main(["neustart", w.nr], naht=w) == 0
    assert len(orca_calls(w, "agent", "launch")) == 1


@pytest.mark.parametrize("fehler", ["sicher", "titel", "zeile", "unklar", "ohne_id"])
def test_selbst_i_q_ruecknahme_und_unklar(selbst_welt, monkeypatch, fehler):
    w = selbst_welt
    w.folge = ["done"] * 6
    original, schreiben = w.orca, ot.alt_chat_setzen
    if fehler in ("sicher", "titel", "zeile"):
        def prompt(*args):
            raise ot.Abbruch("vor Launch kaputt")
        monkeypatch.setattr(ot, "sitzungs_prompt", prompt)
    def orca(*args):
        if args[:2] == ("chat", "rename") and args[5] == "Arbeit alt-1" and fehler == "titel":
            raise ot.OrcaAusfall("Rueckname kaputt")
        if args[:2] == ("agent", "launch") and fehler == "ohne_id":
            w.log.append(("orca", *args))
            return {"outcome": {"kind": "chat"}}
        return original(*args)
    def zeile(ordner, sid, *, entfernen=False):
        if entfernen and fehler == "zeile":
            raise OSError("Rueckzeile kaputt")
        return schreiben(ordner, sid, entfernen=entfernen)
    monkeypatch.setattr(w, "orca", orca)
    monkeypatch.setattr(ot, "alt_chat_setzen", zeile)
    w.launch_fehler = fehler == "unklar"
    assert selbst_lauf(w) == 1
    daten = ot.selbst_lesen(w.merker)
    erwartet = "fehler" if fehler == "sicher" else "ruecknahme_offen" if fehler in ("titel", "zeile") else "unklar"
    assert daten["zustand"] == erwartet
    if erwartet == "fehler":
        # #4281: Fixture hat Starter-Ticket #872; Fehler geht jetzt als Uebergabe dorthin.
        assert orca_calls(w, "orchestration", "send") == []
        assert [a[3] for a in w.log if a[0] == "kommentar"] == [w.nr, "872"]
    else:
        assert orca_calls(w, "orchestration", "send")[0][3] == "orca_session_id:alt-1"
    assert len(orca_calls(w, "agent", "launch")) == (1 if erwartet == "unklar" else 0)
    if erwartet == "unklar":
        assert ot.alt_chats_lesen(w.ordner) == {"alt-1"}
        assert w.chat_agenten[0]["title"].startswith("alt –")
    elif erwartet == "fehler":
        assert ot.alt_chats_lesen(w.ordner) == set()
        assert w.chat_agenten[0]["title"] == "Arbeit alt-1"
    if erwartet != "fehler":
        assert daten["handgriff"]
        assert ot.main(["neustart", w.nr, "--selbst", "--abbrechen"], naht=w) == 1
        assert ot.main(["neustart", w.nr, "--selbst", "--abbrechen", "--geprueft"], naht=w) == 0
        assert ot.selbst_lesen(w.merker)["zustand"] == "zurueckgezogen"


def test_selbst_j_herzschlag_ohne_frist(selbst_welt):
    w = selbst_welt
    def spaet():
        if w.pausen == 12:
            daten = ot.selbst_lesen(w.merker)
            ot.selbst_wechsel(w.merker, daten["zeichen"], {"anmeldung"}, "wartet",
                              eigner=w.kennung(202), erster_herzschlag="spaet")
        assert not orca_calls(w, "agent", "launch")
    w.beim_pause = spaet
    assert ot.main(["neustart", w.nr, "--selbst"], naht=w) == 0
    assert w.pausen == 12


@pytest.mark.parametrize("unklar", [False, True])
def test_selbst_k_wmi_start_sicher_oder_unklar(selbst_welt, unklar):
    w = selbst_welt
    w.start_fehler = ot.SelbstStartUnklar("WMI Antwort verloren") if unklar else ot.Abbruch("WMI ReturnValue=21")
    assert ot.main(["neustart", w.nr, "--selbst"], naht=w) == 1
    assert ot.selbst_lesen(w.merker)["zustand"] == ("unklar" if unklar else "fehler")
    assert len(w.start_argv) == 1 and not orca_calls(w, "agent", "launch")


@pytest.mark.parametrize("unklar", [False, True])
def test_selbst_start_scheitert_grund_code_bleibt_bis_zur_letzten_zeile(selbst_welt, capsys, unklar):
    """Audit-Einwand 2 (#4033). Fängt: `raise Abbruch(str(exc))` ohne Code -> `NACHFOLGE-GRUND: sonstig` statt
    `start-fehlgeschlagen`/`start-unklar`. Fängt nicht: den echten WMI-Start."""
    w = selbst_welt
    w.start_fehler = ot.SelbstStartUnklar("WMI Antwort verloren") if unklar else ot.Abbruch("WMI ReturnValue=21")
    assert ot.main(["neustart", w.nr, "--selbst"], naht=w) == 1
    erwartet = "start-unklar" if unklar else "start-fehlgeschlagen"
    assert capsys.readouterr().err.rstrip().splitlines()[-1] == f"NACHFOLGE-GRUND: {erwartet}"


@pytest.mark.parametrize("unklar", [False, True])
def test_selbst_angemeldet_nicht_protokolliert_wenn_start_scheitert(selbst_welt, unklar):
    """Audit-Einwand 3 (#4033). Fängt: `angemeldet` vor dem Start des Warte-Prozesses geschrieben (Messgröße zählt
    eine Anmeldung, die nie lief); stattdessen genau `verweigert` mit Code. Fängt nicht: Parallelschreiber."""
    w = selbst_welt
    w.start_fehler = ot.SelbstStartUnklar("WMI Antwort verloren") if unklar else ot.Abbruch("WMI ReturnValue=21")
    assert ot.main(["neustart", w.nr, "--selbst"], naht=w) == 1
    protokoll = w.merker.with_name("neustart_selbst_protokoll.jsonl")
    zeilen = [json.loads(z) for z in protokoll.read_text(encoding="utf-8").splitlines()]
    assert [z["art"] for z in zeilen] == ["verweigert"]
    assert zeilen[0]["code"] == ("start-unklar" if unklar else "start-fehlgeschlagen")


def test_selbst_angemeldet_nicht_protokolliert_wenn_warteprozess_vor_herzschlag_stirbt(selbst_welt):
    """Audit-Einwand 3 (#4033), zweiter Auslöser. Fängt: `angemeldet` trotz Tod vor dem ersten Herzschlag.
    Fängt nicht: den echten Prozess-Tod."""
    w = selbst_welt
    w.beim_pause = lambda: w.tote.add(202)
    assert ot.main(["neustart", w.nr, "--selbst"], naht=w) == 1
    protokoll = w.merker.with_name("neustart_selbst_protokoll.jsonl")
    zeilen = [json.loads(z) for z in protokoll.read_text(encoding="utf-8").splitlines()]
    assert [z["art"] for z in zeilen] == ["verweigert"] and zeilen[0]["code"] == "warteprozess-tot"


def test_selbst_verweigerung_ohne_ticket_worktree_wird_protokolliert(selbst_welt, capsys):
    """Audit-Einwand 3 (#4033). Faengt: Verweigerung bei fehlendem Ticket-Worktree entsteht vor `selbst_anmelden()`
    und fehlt im Nachfolge-Protokoll (Erfolgsquote zaehlt sie nicht); erwartet genau eine Zeile `verweigert` mit
    Code `worktree-anzahl` unter `_runtime/<nr>/` und weiter Exit 1 mit Grund-Zeile. Faengt nicht: mehrere Worktrees
    zur selben Nummer (gleicher Codepfad) und den Fall ohne beschreibbares Verzeichnis (laute stderr-Zeile)."""
    w = selbst_welt
    fremd = "9999"
    assert ot.main(["neustart", fremd, "--selbst"], naht=w) == 1
    assert capsys.readouterr().err.rstrip().splitlines()[-1] == "NACHFOLGE-GRUND: worktree-anzahl"
    protokoll = w.ordner / "_runtime" / fremd / "neustart_selbst_protokoll.jsonl"
    zeilen = [json.loads(z) for z in protokoll.read_text(encoding="utf-8").splitlines()]
    assert [(z["art"], z["code"], z["ticket"]) for z in zeilen] == [("verweigert", "worktree-anzahl", fremd)]


def test_selbst_m_windows_verlangt(selbst_welt):
    w = selbst_welt
    w.nt = False
    assert ot.main(["neustart", w.nr, "--selbst"], naht=w) == 1
    assert not w.merker.exists() and not w.start_argv


def test_selbst_n_os_sperre_serialisiert_auch_tote_uebernahme(selbst_welt):
    w = selbst_welt
    daten = selbst_vormerken(w)
    ot.selbst_wechsel(w.merker, daten["zeichen"], {"anmeldung"}, "wartet", eigner=w.kennung(303))
    with ot.selbst_sperre(w.merker), pytest.raises(ot.Abbruch, match="Merker gesperrt"):
        ot.selbst_reservieren(w, w.merker, "starter")
    erster, _ = ot.selbst_reservieren(w, w.merker, "starter")
    with pytest.raises(ot.Abbruch, match="Neustart laeuft schon"):
        ot.selbst_reservieren(w, w.merker, "anmeldung")
    assert ot.selbst_lesen(w.merker)["zeichen"] == erster["zeichen"]


def test_selbst_o_pruefen_lokal_vor_orca_ohne_wirkung(selbst_welt, monkeypatch, capsys):
    w = selbst_welt
    daten = selbst_vormerken(w)
    ot.selbst_wechsel(w.merker, daten["zeichen"], {"anmeldung"}, "fehler", grund="Start scheiterte")
    vorher = w.merker.read_bytes()
    original = w.orca
    def offline(*args):
        if args[:2] == ("worktree", "list"):
            raise ot.OrcaAusfall("offline")
        return original(*args)
    monkeypatch.setattr(w, "orca", offline)
    assert ot.main(["neustart", w.nr, "--pruefen"], naht=w) == 1
    aus = capsys.readouterr()
    assert "Nachfolge: fehler" in aus.out and "Starter-Weg frei: ja" in aus.out
    assert "offline" in aus.err and w.merker.read_bytes() == vorher


def test_selbst_erledigt_nachfolge_done_sperrt_starter_bis_trotzdem(selbst_welt, monkeypatch, capsys):
    w = selbst_welt
    w.folge = ["done"] * 6
    assert selbst_lauf(w) == 0
    w.chat_agenten.append(chat_eintrag("neu-1"))
    w.role = "planer"
    monkeypatch.setenv(ot.SESSION_VAR, "sess-mini-1")
    assert ot.main(["neustart", w.nr], naht=w) == 1
    assert "Nachfolge ist schon gestartet (Selbststart" in capsys.readouterr().err
    assert len(orca_calls(w, "agent", "launch")) == 1
    assert ot.main(["neustart", w.nr, "--trotzdem"], naht=w) == 0
    assert len(orca_calls(w, "agent", "launch")) == 2


@pytest.mark.parametrize("fehler", ["working", "h7", "orca", "vor_launch"])
def test_selbst_erledigt_nachweis_ueberlebt_starter_abbruch(selbst_welt, monkeypatch, capsys, fehler):
    w = selbst_welt
    w.folge = ["done"] * 6
    assert selbst_lauf(w) == 0
    w.chat_agenten.append(chat_eintrag("neu-1"))
    w.role, w.pid = "planer", 101
    monkeypatch.setenv(ot.SESSION_VAR, "sess-mini-1")
    vorher = ot.selbst_lesen(w.merker)
    with monkeypatch.context() as m:
        if fehler == "working":
            w.chat_agenten[-1]["state"] = "working"
        elif fehler == "h7":
            w.h7 = "an"
        elif fehler == "orca":
            original = w.orca
            def offline(*args):
                if args[:2] == ("agent", "list"):
                    raise ot.OrcaAusfall("offline")
                return original(*args)
            m.setattr(w, "orca", offline)
        else:
            def prompt(*args):
                raise ot.Abbruch("vor Launch kaputt")
            m.setattr(ot, "sitzungs_prompt", prompt)
        # --trotzdem hebt nur den Doppelstart-Schutz auf, nicht die anderen Gates.
        extra = ["--trotzdem"] if fehler in ("h7", "vor_launch") else []
        assert ot.main(["neustart", w.nr, *extra], naht=w) == 1
    nachher = ot.selbst_lesen(w.merker)
    for feld in ("zustand", "art", "zeichen", "neue_sitzung", "selbststart_zeit"):
        assert nachher[feld] == vorher[feld]
    w.chat_agenten[-1]["state"], w.h7 = "done", "semi"
    capsys.readouterr()
    assert ot.main(["neustart", w.nr], naht=w) == 1
    assert "Nachfolge ist schon gestartet (Selbststart" in capsys.readouterr().err
    assert len(orca_calls(w, "agent", "launch")) == 1
    assert ot.alt_chats_lesen(w.ordner) == {"alt-1"}


@pytest.mark.parametrize("fehler", ["h7", "rolle", "starter", "orca", "werkstueck"])
def test_selbst_erledigt_nachweis_ueberlebt_selbst_vorpruefung(selbst_welt, monkeypatch, capsys, fehler):
    w = selbst_welt
    w.folge = ["done"] * 6
    assert selbst_lauf(w) == 0
    w.chat_agenten.append(chat_eintrag("neu-1"))
    w.pid = 101
    monkeypatch.setenv(ot.SESSION_VAR, "neu-1")
    vorher = ot.selbst_lesen(w.merker)
    auftrag = (w.ordner / "Auftrag.md").read_bytes()
    with monkeypatch.context() as m:
        if fehler == "h7":
            w.h7 = "an"
        elif fehler == "rolle":
            w.role = "unbekannt"
        elif fehler == "starter":
            (w.ordner / "Auftrag.md").write_text("# Kein Starter\n", encoding="utf-8")
        elif fehler == "orca":
            def offline(*args):
                raise ot.OrcaAusfall("offline")
            m.setattr(w, "sitzungen_im", offline)
        else:
            def vorpruefung(*args, **kwargs):
                raise ot.Abbruch("Werkstueck nicht startbar")
            m.setattr(ot, "neustart_plan", vorpruefung)
        assert ot.main(["neustart", w.nr, "--selbst"], naht=w) == 1
    nachher = ot.selbst_lesen(w.merker)
    for feld in ("zustand", "art", "zeichen", "neue_sitzung", "selbststart_zeit"):
        assert nachher[feld] == vorher[feld]
    (w.ordner / "Auftrag.md").write_bytes(auftrag)
    w.role, w.h7 = "planer", "semi"
    monkeypatch.setenv(ot.SESSION_VAR, "sess-mini-1")
    capsys.readouterr()
    assert ot.main(["neustart", w.nr, "--pruefen"], naht=w) == 1
    assert "Starter-Weg frei: nein" in capsys.readouterr().out
    assert ot.main(["neustart", w.nr], naht=w) == 1
    assert "Nachfolge ist schon gestartet (Selbststart" in capsys.readouterr().err
    assert len(orca_calls(w, "agent", "launch")) == 1
    assert not w.start_argv
    assert ot.alt_chats_lesen(w.ordner) == {"alt-1"}


@pytest.mark.parametrize("fall", ["nachfolge", "working", "offline", "anderer", "trotzdem"])
def test_selbst_erledigt_pruefen_entspricht_starter_weg(selbst_welt, monkeypatch, capsys, fall):
    w = selbst_welt
    w.folge = ["done"] * 6
    assert selbst_lauf(w) == 0
    w.chat_agenten.append(chat_eintrag("neu-1"))
    w.role, w.pid = "planer", 101
    monkeypatch.setenv(ot.SESSION_VAR, "sess-mini-1")
    if fall == "working":
        w.chat_agenten[-1]["state"] = "working"
    elif fall == "offline":
        original = w.orca
        def offline(*args):
            if args[:2] == ("agent", "list"):
                raise ot.OrcaAusfall("offline")
            return original(*args)
        monkeypatch.setattr(w, "orca", offline)
    elif fall == "anderer":
        w.offen["neu-1"] = False
        w.chat_agenten.append(chat_eintrag("anderer"))
    extra = ["--trotzdem"] if fall == "trotzdem" else []
    frei = fall in ("anderer", "trotzdem")
    vorher = w.merker.read_bytes()
    capsys.readouterr()
    assert ot.main(["neustart", w.nr, "--pruefen", *extra], naht=w) == (0 if frei else 1)
    aus = capsys.readouterr().out
    assert aus.count("Starter-Weg frei:") == 1
    assert "Starter-Weg frei: " + ("ja" if frei else "nein") in aus
    assert w.merker.read_bytes() == vorher
    assert len(orca_calls(w, "agent", "launch")) == 1
    assert ot.main(["neustart", w.nr, *extra], naht=w) == (0 if frei else 1)
    assert len(orca_calls(w, "agent", "launch")) == (2 if frei else 1)


@pytest.mark.parametrize("phase", ["pruefung", "wmi_start"])
def test_selbst_abbruch_anmeldung_beendet_nie_den_aufrufer(selbst_welt, monkeypatch, capsys, phase):
    w = selbst_welt
    vorher = (w.ordner / "Auftrag.md").read_bytes()
    original = w.halte_stellung if phase == "pruefung" else w.abgekoppelt_starten
    abbrueche = []
    def unterbrechen(*args):
        monkeypatch.setattr(w, "halte_stellung" if phase == "pruefung" else "abgekoppelt_starten", original)
        merker = ot.selbst_lesen(w.merker)
        assert merker["zustand"] == "anmeldung" and merker["eigner"] == w.kennung(101)
        abbrueche.append(ot.main(["neustart", w.nr, "--selbst", "--abbrechen"], naht=w))
        assert 101 not in w.tote  # Der Anmelde-Aufruf darf geordnet zurueckkehren.
        if phase == "wmi_start":
            w.pid = 202
            try:
                assert ot.main(["neustart", w.nr, "--selbst-lauf", str(w.merker),
                                "--zeichen", merker["zeichen"]], naht=w) == 0
            finally:
                w.pid = 101
        return original(*args)
    monkeypatch.setattr(w, "halte_stellung" if phase == "pruefung" else "abgekoppelt_starten", unterbrechen)
    assert ot.main(["neustart", w.nr, "--selbst"], naht=w) == 1
    assert abbrueche and all(code == 0 for code in abbrueche)
    assert "zurueckgezogen" in capsys.readouterr().err
    assert ot.selbst_lesen(w.merker)["zustand"] == "zurueckgezogen"
    assert not w.tote
    assert not orca_calls(w, "agent", "launch") and not orca_calls(w, "chat", "rename")
    assert (w.ordner / "Auftrag.md").read_bytes() == vorher


@pytest.mark.parametrize("selbst", [False, True])
def test_selbst_posix_sperre_starter_bleibt_nutzbar(selbst_welt, monkeypatch, capsys, selbst):
    import builtins
    w = selbst_welt
    w.nt = False
    sperren = []
    # OS-Grenze auf Windows nachbilden; kein POSIX-Prozessstart und kein Orca.
    monkeypatch.setitem(sys.modules, "fcntl", SimpleNamespace(
        LOCK_EX=2, LOCK_NB=4, LOCK_UN=8,
        flock=lambda fd, operation: sperren.append(operation)))
    original = builtins.__import__
    def ohne_msvcrt(name, *args, **kwargs):
        if name == "msvcrt":
            raise ModuleNotFoundError("Kein msvcrt auf POSIX")
        return original(name, *args, **kwargs)
    monkeypatch.setattr(builtins, "__import__", ohne_msvcrt)
    if not selbst:
        w.role = "planer"
        w.chat_agenten[0]["state"] = "done"
        monkeypatch.setenv(ot.SESSION_VAR, "sess-mini-1")
    assert ot.main(["neustart", w.nr] + (["--selbst"] if selbst else []), naht=w) == int(selbst)
    assert sperren and sperren == [6, 8] * (len(sperren) // 2)
    assert not w.start_argv
    assert len(orca_calls(w, "agent", "launch")) == (0 if selbst else 1)
    if selbst:
        assert "--selbst braucht den Windows-Start ueber WMI" in capsys.readouterr().err
        assert not w.merker.exists()
    else:
        assert ot.selbst_lesen(w.merker)["zustand"] == "erledigt"


@pytest.mark.parametrize("selbst_zuerst", [False, True])
def test_selbst_n_verschraenkte_echte_aufrufe(selbst_welt, monkeypatch, selbst_zuerst):
    w = selbst_welt
    original = w.halte_stellung
    anderer = []
    def verschraenkt(*args):
        monkeypatch.setattr(w, "halte_stellung", original)
        rolle = w.role
        sitzung = ot.os.environ[ot.SESSION_VAR]
        w.role = "planer" if selbst_zuerst else "ticket"
        monkeypatch.setenv(ot.SESSION_VAR, "sess-mini-1" if selbst_zuerst else "alt-1")
        anderer.append(ot.main(["neustart", w.nr] + ([] if selbst_zuerst else ["--selbst"]), naht=w))
        w.role = rolle
        monkeypatch.setenv(ot.SESSION_VAR, sitzung)
        return original(*args)
    monkeypatch.setattr(w, "halte_stellung", verschraenkt)
    if not selbst_zuerst:
        w.role = "planer"
        w.chat_agenten[0]["state"] = "done"
        monkeypatch.setenv(ot.SESSION_VAR, "sess-mini-1")
    assert ot.main(["neustart", w.nr] + (["--selbst"] if selbst_zuerst else []), naht=w) == 0
    assert anderer == [1]
    assert len(orca_calls(w, "agent", "launch")) == (0 if selbst_zuerst else 1)
    assert len(w.start_argv) == (1 if selbst_zuerst else 0)


@pytest.mark.parametrize("zustand", ["fehler", "abgebrochen", "unklar", "ruecknahme_offen",
                                     "chat_geschlossen", "zurueckgezogen", "erledigt"])
def test_selbst_p_lage_zeigt_fehlerzustand(lage_welt, tmp_path, monkeypatch, capsys, zustand):
    w = lage_welt
    pfad = str(tmp_path)
    w.worktrees.append({"id": "r::" + pfad, "path": pfad, "branch": "refs/heads/ticket/2700-kurz"})
    w.agenten[pfad] = [{"orcaSessionId": "alt-1", "state": "done", "updatedAt": "stand"}]
    w.shows = {"alt-1": {"places": [{"orcaSessionId": "alt-1"}]}}
    w.tickets = [{"number": 2700, "labels": [{"name": "laeuft"}]}]
    merker = ot.selbst_pfad(tmp_path, "2700")
    with ot.selbst_sperre(merker):
        ot.selbst_schreiben(merker, {"zustand": zustand, "zeichen": "test-zeichen", "eigner": {}})
    vorher = merker.read_bytes()
    assert ot.main(["lage"], naht=w) == 0
    aus = capsys.readouterr().out
    if zustand in ("fehler", "abgebrochen", "unklar", "ruecknahme_offen"):
        assert "Nachfolge: " + zustand in aus
    else:
        assert "Nachfolge:" not in aus
    assert merker.read_bytes() == vorher


@pytest.mark.parametrize("antwort,exitcode,erwartet", [
    ("ReturnValue=0 ProcessId=202", 0, None),
    ("ReturnValue=21 ProcessId=0", 0, ot.Abbruch),
    ("unlesbar", 0, ot.SelbstStartUnklar),
    ("FEHLER", 1, ot.SelbstStartUnklar),
    (None, None, ot.SelbstStartUnklar),
])
def test_selbst_wmi_naht_parameter_und_antwort_ohne_prozess(selbst_welt, monkeypatch, antwort, exitcode, erwartet):
    w = selbst_welt
    gesehen = []
    def prozess(argv, cwd, erlaubt, zeit):
        gesehen.append(argv)
        param = json.loads(Path(argv[-1]).read_text(encoding="utf-8"))
        assert param["cwd"] == str(w.ordner) and param["show_window"] == 0
        assert param["commandline"] == subprocess.list2cmdline(["C:/Test Python/python.exe", "warte.py"])
        assert "Win32_Process" in Path(argv[-2]).read_text(encoding="utf-8-sig")
        assert zeit == 60 and "powershell.exe" == argv[0]
        if antwort is None:
            raise subprocess.TimeoutExpired(argv, zeit)
        return SimpleNamespace(stdout=antwort, stderr="", returncode=exitcode)
    monkeypatch.setattr(w, "prozess", prozess, raising=False)
    if erwartet:
        with pytest.raises(erwartet):
            ot.Naht.abgekoppelt_starten(w, ["C:/Test Python/python.exe", "warte.py"], w.ordner)
    else:
        assert ot.Naht.abgekoppelt_starten(w, ["C:/Test Python/python.exe", "warte.py"], w.ordner) == 202
    assert len(gesehen) == 1 and not orca_calls(w, "agent", "launch")


def test_selbst_merker_unlesbar_sperrt(selbst_welt):
    w = selbst_welt
    w.merker.parent.mkdir(parents=True)
    w.merker.write_text("{kaputt", encoding="utf-8")
    assert "Starter-Weg frei: nein" in ot.selbst_bericht(w, w.merker)
    assert ot.main(["neustart", w.nr, "--selbst"], naht=w) == 1
    assert not w.start_argv
    assert ot.main(["neustart", w.nr, "--selbst", "--abbrechen", "--geprueft"], naht=w) == 0


def test_selbst_wmi_kind_ohne_session_variablen(selbst_welt, monkeypatch):
    w = selbst_welt
    daten = selbst_vormerken(w)
    w.pid = 202
    monkeypatch.delenv(ot.SESSION_VAR)
    w.starter_agenten = []  # urspruenglicher Starter ist nicht mehr erreichbar
    w.folge = ["done"] * 6
    assert ot.main(["neustart", w.nr, "--selbst-lauf", str(w.merker), "--zeichen", daten["zeichen"]], naht=w) == 0
    assert ot.selbst_lesen(w.merker)["zustand"] == "erledigt"
    assert w.orca_befehl == ("C:/Test Orca/orca.exe",)
    assert "Starter: orca_session_id:ursprung" in (w.ordner / "Auftrag.md").read_text(encoding="utf-8")


def test_selbst_m53_voller_orca_pfad_am_echten_aufrufweg(selbst_welt, monkeypatch):
    w = selbst_welt
    original = w.orca
    programme = []
    def prozess(argv, cwd, **kw):
        programme.append(argv[0])
        assert argv[-1] == "--json"
        result = original(*argv[1:-1])
        return SimpleNamespace(stdout=json.dumps({"ok": True, "result": result}))
    monkeypatch.setattr(w, "prozess", prozess, raising=False)
    monkeypatch.setattr(w, "orca", lambda *a: ot.Naht.orca(w, *a))
    monkeypatch.setenv("PATH", "")
    w.folge = ["done"] * 6
    assert selbst_lauf(w) == 0
    assert programme and set(programme) == {w.orca_pfad()}
    assert len(orca_calls(w, "agent", "launch")) == 1


def test_selbst_neustart_reicht_claude_pfad_weiter(selbst_welt, monkeypatch):
    """RED: Der Warte-Prozess sucht das Modell-Programm in seinem PATH statt am angemeldeten Pfad."""
    import shutil
    from functools import partial
    import ereignis
    import herzschlag
    w = selbst_welt
    monkeypatch.delenv("KS_ABGLEICH_MODELL_BIN", raising=False)

    def ohne_testriegel(aufruf, fund):
        # Nur fuer die Programmsuche: Pytest-Riegel weg, PATH-Suche ersetzt; nichts wird gestartet.
        with monkeypatch.context() as m:
            m.delenv("PYTEST_CURRENT_TEST")
            m.setattr(shutil, "which", lambda name: fund)
            return aufruf()

    # Anmeldung: echte Suche; nicht auffindbar ist kein Fehler.
    assert ohne_testriegel(lambda: ot.Naht.claude_pfad(w), "C:/Test Claude/claude") == "C:/Test Claude/claude"
    assert ohne_testriegel(lambda: ot.Naht.claude_pfad(w), None) is None
    assert ot.main(["neustart", w.nr, "--selbst"], naht=w) == 0
    daten = ot.selbst_lesen(w.merker)
    assert daten["claude_pfad"] == w.claude_pfad()

    # Warte-Prozess: ohne claude im PATH bis zum Modell-Aufruf; Modell an herzschlag._lauf ersetzt.
    befehle = []
    echt = ereignis._abgleich_befehl
    monkeypatch.setattr(ereignis, "_abgleich_befehl", lambda prompt: ohne_testriegel(lambda: echt(prompt), None))
    monkeypatch.setattr(ereignis, "vorfahren_lesen", lambda nr: [7])
    monkeypatch.setattr(ereignis, "_abgleich_kind_paare", lambda *args: [(1, "Bot eins", None, None, False)])
    monkeypatch.setattr(ereignis, "_abgleich_senden", lambda *args: 1)
    monkeypatch.setattr(herzschlag, "_lauf", lambda befehl, *args, **kw: befehle.append(befehl))
    w.treue_abgleich = partial(ot.Naht.treue_abgleich, w)
    ot.selbst_wechsel(w.merker, daten["zeichen"], {"wartet"}, "anmeldung")
    w.pid, w.folge = 202, [("done", "a")] * 6
    assert ot.main(["neustart", w.nr, "--selbst-lauf", str(w.merker), "--zeichen", daten["zeichen"]], naht=w) == 0
    assert [b[0] for b in befehle] == [w.claude_pfad()]


@pytest.mark.parametrize("lebt,start,erwartet", [
    (False, None, False), (None, None, None), (True, None, None),
    (True, "alte-startzeit", True), (True, "neue-startzeit", False),
])
def test_selbst_prozess_kennung_keine_freigabe_bei_unbestimmbar(monkeypatch, lebt, start, erwartet):
    import prozess_kennung as pk
    monkeypatch.setattr(pk, "_pid_alive", lambda pid: lebt)
    monkeypatch.setattr(pk, "_pid_start_time_iso", lambda pid: start)
    assert ot.Naht.prozess_lebt(None, {"pid": 202, "startzeit": "alte-startzeit"}) is erwartet


def test_selbst_abbruch_quittiert_nie_lebenden_startet(selbst_welt):
    w = selbst_welt
    daten = selbst_vormerken(w)
    ot.selbst_wechsel(w.merker, daten["zeichen"], {"anmeldung"}, "startet")
    assert ot.main(["neustart", w.nr, "--selbst", "--abbrechen", "--geprueft"], naht=w) == 1
    assert ot.selbst_lesen(w.merker)["zustand"] == "startet"


def test_selbst_warteprozess_vor_herzschlag_tot(selbst_welt, capsys):
    w = selbst_welt
    w.beim_pause = lambda: w.tote.add(202)
    assert ot.main(["neustart", w.nr, "--selbst"], naht=w) == 1
    assert "vor erstem Herzschlag gestorben" in capsys.readouterr().err
    assert ot.selbst_lesen(w.merker)["zustand"] == "fehler"
    assert not orca_calls(w, "agent", "launch")


def test_selbst_marker_zurueckgezogen_oder_fremdes_zeichen_startet_nichts(selbst_welt):
    w = selbst_welt
    daten = selbst_vormerken(w)
    vorher = w.merker.read_bytes()
    assert ot.selbst_warten(w, w.merker, "fremdes-zeichen") == 0
    assert w.merker.read_bytes() == vorher
    ot.selbst_wechsel(w.merker, daten["zeichen"], {"anmeldung"}, "zurueckgezogen")
    assert ot.selbst_warten(w, w.merker, daten["zeichen"]) == 0
    assert not orca_calls(w, "agent", "launch")


@pytest.mark.parametrize("gleiche_startzeit", [False, True])
def test_selbst_abbrechen_kill_nur_am_identischen_griff(selbst_welt, monkeypatch, gleiche_startzeit):
    import prozess_kennung as pk
    w = selbst_welt
    aufrufe = []
    ticks = 10_000_000  # selbst gesetzte Test-Startzeit, keine echte PID/Uhr
    start = (pk._FILETIME_EPOCHE + pk.timedelta(microseconds=ticks // 10)).isoformat()
    def warten(handle, zeit):
        aufrufe.append(("warten", handle, zeit))
        return pk._WAIT_TIMEOUT if zeit == 0 else pk._WAIT_OBJECT_0
    def kill(handle, code):
        aufrufe.append(("kill", handle, code))
        return True
    k = SimpleNamespace(WaitForSingleObject=warten, TerminateProcess=kill,
                        CloseHandle=lambda h: aufrufe.append(("close", h)))
    monkeypatch.setattr(pk, "_win_handle", lambda pid, rechte: "gehaltener-griff")
    monkeypatch.setattr(pk, "_win_start_filetime", lambda h: ticks)
    monkeypatch.setattr(pk, "_win_api", lambda: {"k": k})
    eigner = {"pid": 202, "startzeit": start if gleiche_startzeit else "andere-startzeit"}
    if gleiche_startzeit:
        ot.Naht.prozess_beenden(w, eigner)
        assert ("kill", "gehaltener-griff", 1) in aufrufe
        assert ("warten", "gehaltener-griff", 0xFFFFFFFF) in aufrufe
    else:
        with pytest.raises(ot.Abbruch, match="andere Startzeit, kein Kill"):
            ot.Naht.prozess_beenden(w, eigner)
        assert not any(a[0] == "kill" for a in aufrufe)
    assert aufrufe[-1] == ("close", "gehaltener-griff")


def test_selbst_meldewege_versuch_genau_einmal_fehler_lokal(selbst_welt):
    w = selbst_welt
    w.h7, w.gh_fehler, w.send_fehler = "an", True, True
    w.folge = ["done"] * 6
    assert selbst_lauf(w) == 1
    daten = ot.selbst_lesen(w.merker)
    assert daten["zustand"] == "abgebrochen"
    assert "gh offline" in daten["meldefehler"] and "Versand offline" in daten["meldefehler"]
    assert len(orca_calls(w, "orchestration", "send")) == 1
    assert len([a for a in w.log if a[0] == "kommentar"]) == 1
    assert "Versand offline" in w.merker.with_suffix(".log").read_text(encoding="utf-8")


def _selbst_mit_meldeweg(w, weg):
    if weg is not None:
        datei = w.ordner / "Auftrag.md"
        datei.write_text(datei.read_text(encoding="utf-8").rstrip("\n") + f"\nMeldeweg: {weg}\n",
                         encoding="utf-8")
    return selbst_vormerken(w)


def test_selbst_melden_kommentar_an_starter_ticket(selbst_welt):
    """T18: `Meldeweg: kommentar` + `Starter-Ticket: #872`: Zustand `fehler` schreibt einen Kommentar an #872
    mit Uebergabe-Kopf und sendet KEIN `orchestration send` an den Starter; der Kommentar am eigenen
    Ticket bleibt."""
    w = selbst_welt
    daten = _selbst_mit_meldeweg(w, "kommentar")
    ot.selbst_melden(w, w.merker, daten["zeichen"], "fehler", "Orca kaputt")
    kommentare = [a for a in w.log if a[0] == "kommentar"]
    assert [k[3] for k in kommentare] == [w.nr, "872"]
    starter = kommentare[1][kommentare[1].index("--body") + 1]
    erste = starter.split("\n", 1)[0]
    assert erste.startswith(f"Übergabe von ticket-{w.nr} (") and "an ticket-872:" in erste, erste
    assert "Orca kaputt" in starter
    assert orca_calls(w, "orchestration", "send") == []


def test_selbst_melden_worker_fehler_kommentar_am_starter_ticket(selbst_welt):
    # Fehler: Worker-Neustartfehler geht trotz Starter-Ticket an daten['starter'].
    w = selbst_welt
    ot.starter_ticket_setzen(w.ordner / "Auftrag.md", "1839")
    daten = _selbst_mit_meldeweg(w, "worker")
    ot.selbst_melden(w, w.merker, daten["zeichen"], "fehler", "Orca kaputt")
    kommentare = [a for a in w.log if a[0] == "kommentar"]
    assert [k[3] for k in kommentare] == [w.nr, "1839"]
    assert "an ticket-1839:" in kommentare[1][kommentare[1].index("--body") + 1].splitlines()[0]
    assert orca_calls(w, "orchestration", "send") == []


def test_selbst_melden_kommentar_ohne_starter_ticket_kein_weckruf(selbst_welt):
    w = selbst_welt
    ot.starter_ticket_setzen(w.ordner / "Auftrag.md", None)
    daten = _selbst_mit_meldeweg(w, "kommentar")
    ot.selbst_melden(w, w.merker, daten["zeichen"], "fehler", "Orca kaputt")
    kommentare = [a for a in w.log if a[0] == "kommentar"]
    assert len(kommentare) == 1 and kommentare[0][3] == w.nr
    assert "kein Weckruf: Starter-Ticket unbekannt" in kommentare[0][kommentare[0].index("--body") + 1]
    assert orca_calls(w, "orchestration", "send") == []


@pytest.mark.parametrize("weg,zustand,ziel", [
    ("kommentar", "abgebrochen", "alt-1"),     # Nachricht an die eigene alte Sitzung bleibt lokal per Orca
    # #4281: Faelle worker/fehler und ohne Zeile/fehler erwarten jetzt den Kommentarweg (Parameter-ID ohne 'ursprung').
    ("worker", "fehler", None),               # #4281: Starter-Ticket statt fester Starter-Kennung
    (None, "fehler", None),                   # #4281: lokaler Standard ist jetzt Kommentar
])
def test_selbst_melden_orca_weg_unveraendert(selbst_welt, weg, zustand, ziel):
    w = selbst_welt
    daten = _selbst_mit_meldeweg(w, weg)
    ot.selbst_melden(w, w.merker, daten["zeichen"], zustand, "Grund")
    sendungen = orca_calls(w, "orchestration", "send")
    if ziel is None:
        # #4281: Absichtliche Umstellung; Worker und fehlende Meldeweg-Zeile mit bekanntem Starter-Ticket.
        assert sendungen == []
        assert [a[3] for a in w.log if a[0] == "kommentar"] == [w.nr, "872"]
    else:
        assert len(sendungen) == 1 and sendungen[0][sendungen[0].index("--to") + 1] == "orca_session_id:" + ziel
        assert [a[3] for a in w.log if a[0] == "kommentar"] == [w.nr]


def test_selbst_melden_kommentar_fehler_landet_in_meldefehler(selbst_welt):
    w = selbst_welt
    w.gh_fehler = True
    daten = _selbst_mit_meldeweg(w, "kommentar")
    ot.selbst_melden(w, w.merker, daten["zeichen"], "fehler", "Orca kaputt")
    assert "Starter-Kommentar gescheitert: gh offline" in ot.selbst_lesen(w.merker)["meldefehler"]
    assert orca_calls(w, "orchestration", "send") == []


def test_selbst_starter_abbruch_ohne_behandelten_ausgang_bleibt_gesperrt(neustart_welt, monkeypatch):
    w = neustart_welt
    def unterbrochen(*args):
        raise KeyboardInterrupt
    monkeypatch.setattr(ot, "neustart_starter_ausfuehren", unterbrochen)
    with pytest.raises(KeyboardInterrupt):
        ot.main(["neustart", w.nr], naht=w)
    assert ot.selbst_lesen(ot.selbst_pfad(w.ordner, w.nr))["zustand"] == "starter"


def test_selbst_nach_launch_abschluss_schreibfehler_ist_nie_fehler_frei(selbst_welt, monkeypatch):
    w = selbst_welt
    original = Path.write_text
    fehler = []
    def schreiben(pfad, text, *args, **kw):
        if pfad == w.merker and '"zustand": "erledigt"' in text and not fehler:
            fehler.append("einmaliger Schreibfehler")
            raise OSError("Abschluss nicht gespeichert")
        return original(pfad, text, *args, **kw)
    monkeypatch.setattr(Path, "write_text", schreiben)
    w.folge = ["done"] * 6
    assert selbst_lauf(w) == 1
    assert ot.selbst_lesen(w.merker)["zustand"] == "unklar"
    assert "Starter-Weg frei: nein" in ot.selbst_bericht(w, w.merker)
    assert len(orca_calls(w, "agent", "launch")) == 1
    assert w.chat_agenten[0]["title"].startswith("alt –")
    assert ot.alt_chats_lesen(w.ordner) == {"alt-1"}


# --- GL25-E1: Klon-Pfad aus Orca (Ticket #3806) --------------------------------------------------

KS_KENNUNG = "github.com/Hans-Henschel/kalter-stern"


class _KlonNaht:
    """Minimal-Naht: gibt eine feste `repo list`-Antwort zurueck und merkt sich jeden Aufruf."""

    def __init__(self, repos=None, fehler=None):
        self.repos, self.fehler, self.aufrufe = repos, fehler, []

    def orca(self, *args, **kw):
        self.aufrufe.append(args)
        if self.fehler:
            raise ot.Abbruch(self.fehler)
        return {"repos": self.repos}


def _repo(pfad, kennung=KS_KENNUNG):
    return {"id": pfad, "path": pfad, "kind": "git", "gitRemoteIdentity": {"canonicalKey": kennung}}


RAZER_KLON_DATEN = r"C:\ks\kalter-stern\_haupt"  # Wert aus config/rechner.json (razer.klon), razer ist umgezogen
RAZER_SSH_DATEN = "hansh@razer"                 # Wert aus config/rechner.json (razer.fern_zugang)


# RV-3 (#4645): ersetzt test_razer_klon_und_ssh_unveraendert_ohne_abfrage (Klon und ssh aus config/rechner.json).
def test_razer_klon_und_ssh_aus_rechner_daten_ohne_abfrage():
    # Razer-Besonderheiten stehen als Daten in config/rechner.json (klon, fern_zugang), nicht im Code.
    naht = _KlonNaht(repos=[_repo("X:/falsch")])
    assert ot.klon_pfad(naht, "razer") == RAZER_KLON_DATEN
    assert naht.aufrufe == []
    text = ot.fern_ersatz("9", "sess-1", None, "razer", RAZER_KLON_DATEN)
    assert text == (f'Ersatz: ssh {RAZER_SSH_DATEN} "set KS_TICKET_WEG={ot.fern_weg_wert()}&& cd {RAZER_KLON_DATEN} && python scripts/orca_ticket.py '
                    'auf 9 --starter orca_session_id:sess-1 --ohne-start" und danach '
                    # #5444 V-3a-2: Worker legt ohne Eltern an; der Hand-Ersatz
                    # nennt deshalb nach dem Launch den bedingten Einhaenge-Weg.
                    '`orca agent launch --environment razer --surface chat ...` von Hand; '
                    'bei Eltern-Ticket auf GitHub danach `python scripts/orca_ticket.py einhaengen 9`')   # GL-31: kein worker-start


def test_klon_pfad_kein_namenszweig(monkeypatch):
    """Faengt: klon_pfad() vergleicht wieder auf ein festes Rechner-Wort. Ein beliebiger Rechner MIT Daten-Klon
    bekommt ihn ohne Orca-Abfrage, ein Rechner OHNE Daten-Klon (auch `razer`, wenn seine Daten keinen haetten)
    geht ueber die Orca-Abfrage. Faengt nicht: ob Orca am echten Razer genau einen Klon liefert (RV-8)."""
    daten = {"bastel": {"klon": "Q:/klon"}, "razer": {}}
    monkeypatch.setattr(ot, "lade_rechner", lambda pfad=None: daten)
    naht = _KlonNaht(repos=[_repo("Q:/orca/Bau_System")])
    assert ot.klon_pfad(naht, "bastel") == "Q:/klon" and naht.aufrufe == []
    assert ot.klon_pfad(naht, "razer") == "Q:/orca/Bau_System"
    assert naht.aufrufe == [("repo", "list", "--environment", "razer")]


def test_fern_ersatz_ssh_aus_daten(monkeypatch):
    """Faengt: ssh-Ziel (Benutzer@Host) wieder im Code. Ohne `fern_zugang` in den Daten kommt der Lokal-Text,
    mit `fern_zugang` genau dieses Ziel. Faengt nicht: ob der ssh-Zugang am echten Razer funktioniert."""
    monkeypatch.setattr(ot, "lade_rechner", lambda pfad=None: {"x": {"fern_zugang": "u@h"}})
    # R3: der Ersatz traegt den Schalter (cmd-Schreibweise); Einzelheiten: test_wksbau6_b7.py
    assert 'Ersatz: ssh u@h "set KS_TICKET_WEG=%s&& cd K && ' % ot.fern_weg_wert() in ot.fern_ersatz("1", "s", None, "x", "K")
    monkeypatch.setattr(ot, "lade_rechner", lambda pfad=None: {"x": {}})
    text = ot.fern_ersatz("1", "s", None, "x", "K")
    assert "ssh" not in text and "am Rechner x lokal angemeldet (PowerShell) im Klon K" in text
    src = Path(ot.__file__).read_text(encoding="utf-8")
    assert "hansh@razer" not in src and "RAZER_KLON" not in src


class Klon5329(_KlonNaht):
    """E0: fernes repo/worktree list; jede andere Wirkung scheitert an der Naht."""

    def __init__(self, repos, worktrees):
        super().__init__(repos=repos)
        self.worktrees = worktrees

    def orca(self, *args, **kw):
        assert args in (("repo", "list", "--environment", "Hans02"),
                        ("worktree", "list", "--environment", "Hans02"))
        if args[0] == "repo":
            return super().orca(*args, **kw)
        self.aufrufe.append(args)
        return self.worktrees


def klon5329():
    repo = _repo("D:/ks/Bau_System.worktrees/867")
    eintrag = {"repoId": repo["id"], "isMainWorktree": True, "path": "D:/ks/Bau_System"}
    return repo, eintrag


def test_5329_t1_klon_ueber_haupt_worktree():
    """T1 | E0: test_klon_aus_orca_repo_list hat kein nur als Worktree angemeldetes Repo.
    Faengt den heutigen 0-Treffer-Abbruch, nicht eine falsche Kopplung in Orca.
    """
    repo, haupt = klon5329()
    naht = Klon5329([repo], {"worktrees": [haupt]})
    assert ot.klon_pfad(naht, "Hans02") == haupt["path"]
    assert naht.aufrufe == [("repo", "list", "--environment", "Hans02"),
                            ("worktree", "list", "--environment", "Hans02")]


def test_5329_t2_mehrere_haupt_worktrees():
    """T2 | E0: bisherige Mehrdeutigkeit prueft nur repo list, nicht isMainWorktree."""
    repo, haupt = klon5329()
    zweiter = dict(haupt, path="E:/ks/Bau_System")
    naht = Klon5329([repo], {"worktrees": [haupt, zweiter]})
    with pytest.raises(ot.Abbruch) as exc:
        ot.klon_pfad(naht, "Hans02")
    assert haupt["path"] in str(exc.value) and zweiter["path"] in str(exc.value)


def test_5329_t2b_haupt_worktree_falsches_repo():
    """T2b | E0: T1 hat passende repoId; ein anderer Haupt-Ordner darf nicht gewinnen."""
    repo, haupt = klon5329()
    haupt["repoId"] = "anderes-repo"
    with pytest.raises(ot.Abbruch):
        ot.klon_pfad(Klon5329([repo], {"worktrees": [haupt]}), "Hans02")


def test_5329_t2c_mehrere_worktree_anmeldungen():
    """T2c | E0: kein Raten zwischen zwei .worktrees-Repo-Anmeldungen; keine zweite Lesung."""
    repo, haupt = klon5329()
    zweiter = _repo("E:/ks/Bau_System.worktrees/867")
    naht = Klon5329([repo, zweiter], {"worktrees": [haupt]})
    with pytest.raises(ot.Abbruch) as exc:
        ot.klon_pfad(naht, "Hans02")
    assert naht.aufrufe == [("repo", "list", "--environment", "Hans02")]
    assert repo["path"] in str(exc.value) and zweiter["path"] in str(exc.value)


@pytest.mark.parametrize("antwort", [None, {}, {"worktrees": None}, {"worktrees": {}},
                                     {"worktrees": [{"repoId": "r", "path": "D:/ks"}]},
                                     {"worktrees": [None]}])
def test_5329_t2d_worktree_schema(antwort):
    """T2d | E0: test_klon_abfrage_fehler betrifft nur repo list, nicht worktree-Schema."""
    repo, _ = klon5329()
    with pytest.raises(ot.Abbruch):
        ot.klon_pfad(Klon5329([repo], antwort), "Hans02")


def test_5329_t2d_gekuerzte_worktree_liste():
    """T2d | E0: T1 hat eine volle Liste; ein verschwiegener zweiter Haupt-Eintrag
    darf nicht durch truncated=True verdeckt werden. Faengt nicht Orcas echte Fernsicht.
    Rueckverfolgung E0: 'Mehrdeutig oder kein Treffer' (Reissleine).
    """
    repo, haupt = klon5329()
    naht = Klon5329([repo], {"worktrees": [haupt], "truncated": True})
    with pytest.raises(ot.Abbruch, match="truncated"):
        ot.klon_pfad(naht, "Hans02")
    assert naht.aufrufe == [("repo", "list", "--environment", "Hans02"),
                            ("worktree", "list", "--environment", "Hans02")]


def test_5329_t2e_lokales_repo_id_unveraendert(welt):
    """T2e | E0: test_naht_repo_id_ueber_git_common_dir hat keinen .worktrees-Pfad;
    nur dieser Test prueft zudem ausdruecklich fehlendes repo add.
    """
    # Gleiche Hans02-Form, aber ausschliesslich eigene Temp-Ordner (H5).
    pfad = welt.caller.parent / "Bau_System.worktrees" / "867"
    pfad.mkdir(parents=True)
    repo = _repo(str(pfad))
    welt.repos = [repo]
    welt.legacy = SimpleNamespace(wurzeln=SimpleNamespace(DEFAULT_MAIN_ROOT=welt.caller))
    assert ot.Naht.repo_id(welt) == repo["id"]
    assert welt.effects == []
    assert ("orca", "repo", "list") in welt.calls
    assert not any(c[:3] == ("orca", "repo", "add") for c in welt.calls)


def test_klon_aus_orca_repo_list_genau_ein_treffer():
    naht = _KlonNaht(repos=[_repo("D:/ks/Bau_System"), _repo("D:/anderes", "github.com/x/y")])
    assert ot.klon_pfad(naht, "mini") == "D:/ks/Bau_System"
    assert naht.aufrufe == [("repo", "list", "--environment", "mini")]  # Naht.orca haengt --json selbst an


@pytest.mark.parametrize("worktrees", ["D:/ks/Bau_System.worktrees/867", "D:\\ks\\Bau_System.worktrees\\867"])
def test_klon_abfrage_schliesst_worktrees_pfade_aus(worktrees):
    naht = _KlonNaht(repos=[_repo(worktrees), _repo("D:/ks/Bau_System")])
    assert ot.klon_pfad(naht, "mini") == "D:/ks/Bau_System"


def test_klon_abfrage_mehrdeutig_bricht_laut_ab_mit_kandidaten_und_hinweis():
    naht = _KlonNaht(repos=[_repo("D:/a/Bau_System"), _repo("E:/b/Bau_System")])
    with pytest.raises(ot.Abbruch) as exc:
        ot.klon_pfad(naht, "mini")
    text = str(exc.value)
    assert "D:/a/Bau_System" in text and "E:/b/Bau_System" in text
    assert "Orca-Anmeldung berichtigen" in text and "Rechner mini" in text
    assert "repo add/remove" not in text


def test_klon_pfad_uebergeht_das_ausgeblendete_alte_projekt():
    """P-B′8-6 Punkt 9: nach dem Umzug fuehrt Orca das alte Projekt ausgeblendet neben dem neuen.
    Faengt nicht: ob Orca am echten Rechner `hiddenAt` setzt."""
    alt = dict(_repo("D:/ks/Bau_System"), hiddenAt=1)
    neu = _repo("D:/ks/kalter-stern/_haupt")
    for repos in ([alt, neu], [neu, alt]):
        assert ot.klon_pfad(_KlonNaht(repos=repos), "mini") == neu["path"]
    assert ot.klon_pfad(_KlonNaht(repos=[alt]), "mini") == alt["path"]
    zweiter = _repo("E:/ks/kalter-stern/_haupt")
    with pytest.raises(ot.Abbruch) as exc:
        ot.klon_pfad(_KlonNaht(repos=[alt, neu, zweiter]), "mini")
    assert neu["path"] in str(exc.value) and zweiter["path"] in str(exc.value)


def test_klon_abfrage_null_treffer_bricht_laut_ab():
    # Kein KS-Repo: prueft 0 Treffer, nicht den Schema-Abbruch der E0-Zweitlesung.
    naht = _KlonNaht(repos=[_repo("D:/x", "github.com/x/y")])
    with pytest.raises(ot.Abbruch) as exc:
        ot.klon_pfad(naht, "mini")
    assert str(exc.value) == (
        f"Klon am Rechner mini nicht eindeutig (0 Treffer fuer {KS_KENNUNG}); "
        "Kandidaten: keiner\nOrca-Anmeldung berichtigen (Rechner mini); nichts geaendert"
    )
    assert naht.aufrufe == [("repo", "list", "--environment", "mini")]


def test_klon_abfrage_fehler_bricht_laut_ab():
    with pytest.raises(ot.Abbruch) as exc:
        ot.klon_pfad(_KlonNaht(fehler="orca weg"), "mini")
    assert "orca weg" in str(exc.value) and "Orca-Anmeldung berichtigen" in str(exc.value)


def test_klon_option_gibt_es_nicht():
    with pytest.raises(SystemExit) as exc:
        ot.main(["auf", "1", "--rechner", "mini", "--klon", "D:/x"], naht=_KlonNaht())
    assert exc.value.code == 2


def test_ersatz_hinweis_nicht_razer_lokale_anmeldung_ohne_ssh():
    text = ot.fern_ersatz("9", "sess-1", None, "mini", "D:/ks/Bau_System")
    assert "ssh" not in text.lower()
    assert "mini" in text and "D:/ks/Bau_System" in text and "python scripts/orca_ticket.py" in text


# --- GL25-E1 Nachbesserung (Audit Runde 1): Meldungen nennen den tatsaechlichen Rechner -----------

# GL-31 (#4046): Parameter bestaetigung prueft den Chat-Zustand blocked (vorher Worker starting), ohne-id ersetzt dispatch.
@pytest.mark.parametrize("modus,erwartet", [
    ("close", "Anlage am mini erfolgt (Ordner C:\\ticket ordner\\2700), Terminal-Schließen fehlgeschlagen:"),
    ("bestaetigung", "wartet auf Bestätigung am mini (state=blocked)"),
    ("ohne-id", "Angelegter mini-Ordner:"),
    ("lesen-weg", "mini-Stand unklar (Anlage evtl. teilweise erfolgt)"),
    ("spaeter-fehler", "mini-Ausgabe:\n"),
])
def test_gl25_fern_texte_nennen_mini_statt_razer(fern_3202, monkeypatch, capsys, modus, erwartet):
    w, spur = fern_3202
    monkeypatch.setenv("FERN_MODUS", modus)
    ot.main(["auf", "2700", "--rechner", "mini"], naht=w)
    capture = capsys.readouterr()
    text = capture.out + capture.err
    assert erwartet in text
    calls = [json.loads(z) for z in spur.read_text(encoding="utf-8").splitlines()]
    create = next(c for c in calls if c[:2] == ["terminal", "create"])
    assert create[create.index("--worktree") + 1] == "path:D:/ks/Bau_System"
    # Eigene Meldungen des Programms: kein Razer-Festtext (Orca-Rohtext der Fake-Fehler ausgenommen).
    eigen = [z for z in text.splitlines() if "ws://razer" not in z]
    assert not any("Razer" in z or "razer" in z for z in eigen), eigen


# GL-36: am mini gemessen (`orca agent list --environment hans-mini --json`, 2026-12-09):
# truncated false, hostScope.hostIds ['local'], hostScope.omittedHostIds = zwei `runtime:`-Hosts.
# Dieselben ausgelassenen Hosts traegt die worktree-Liste; beide Listen werden hier so gefahren.
GL36_OMITTED = ["runtime:mini-a", "runtime:mini-b"]


def _gl36_naht(welt, host="local", truncated=False):
    basis = orca_mit_fremdhost(welt, host, truncated=truncated)

    def orca(*args, **kwargs):
        if args[:2] == ("agent", "list"):
            return {"agents": [], "truncated": truncated,
                    "hostScope": {"hostIds": ["local"], "omittedHostIds": list(GL36_OMITTED)}}
        return basis(*args, **kwargs)

    return orca


def test_gl36_fern_beenden_nimmt_ausgelassene_hosts_hin(welt, monkeypatch):
    # Fehler: der fremde Host verhindert schon die Terminal-Anlage.
    basis = _gl36_naht(welt)
    calls = []

    def orca(*args, **kwargs):
        calls.append(args)
        if args[:2] == ("terminal", "create"):
            raise ot.Abbruch("Terminal-Testgrenze")
        return basis(*args, **kwargs)

    monkeypatch.setattr(welt, "orca", orca)
    monkeypatch.setattr(ot, "klon_pfad", lambda *_: "D:/test")
    args = SimpleNamespace(rechner="hans-mini", ticket="2118", hans_wort="", pruefen=True)
    with pytest.raises(ot.Abbruch, match="Terminal-Testgrenze"):
        ot.fern_beenden(welt, args)
    assert any(c[:2] == ("terminal", "create") for c in calls)


def test_gl36_fern_beenden_truncated_bricht_ab(welt, monkeypatch):
    monkeypatch.setattr(welt, "orca", _gl36_naht(welt, truncated=True))
    monkeypatch.setattr(ot, "klon_pfad", lambda *_: "D:/test")
    args = SimpleNamespace(rechner="hans-mini", ticket="2118", hans_wort="", pruefen=True)
    with pytest.raises(ot.Abbruch, match="hans-mini-Worktree-Liste unvollstaendig"):
        ot.fern_beenden(welt, args)
    assert not any(c[:3] == ("orca", "terminal", "create") for c in welt.calls)


def test_gl36_vor_ort_lokal_belegt_kommt_durch(welt, monkeypatch):
    monkeypatch.setattr(welt, "orca", _gl36_naht(welt))
    text = ot.fern_beenden_vor_ort(welt, "2118", "", True, "hans-mini")
    assert "nur geprueft" in text and "2118" not in text
    assert welt.effects == []


def test_gl36_vor_ort_ohne_lokalen_beleg_bricht_ab(welt, monkeypatch):
    monkeypatch.setattr(welt, "orca", _gl36_naht(welt, "fremd"))
    with pytest.raises(ot.Abbruch, match="unvollstaendig"):
        ot.fern_beenden_vor_ort(welt, "2118", "", True, "hans-mini")
    assert welt.effects == [] and welt.target.is_dir()


def test_gl36_vor_ort_ohne_ziel_wie_lokal(welt, monkeypatch):
    welt.ziele = []
    welt.entry = False
    monkeypatch.setattr(welt, "orca", _gl36_naht(welt))
    # V7: #5329 E5 supersedes the former omitted-host permission, including read-only calls.
    with pytest.raises(ot.Abbruch, match="nicht belegbar"):
        ot.nachzug_ohne_worktree(welt, "2118", "", True)
    with pytest.raises(ot.Abbruch, match="kein Ordner zu #2118"):
        ot.fern_beenden_vor_ort(welt, "2118", "", True, "hans-mini")
    assert welt.effects == []


def test_gl36_ohne_ordner_offen_schliesst_trotz_ausgelassener_hosts(welt, monkeypatch, capsys):
    # V7: #5329 E5 requires complete remote sight BEFORE closing or branch removal.
    welt.ziele = []
    welt.entry = False
    monkeypatch.setattr(welt, "orca", _gl36_naht(welt))
    assert run(welt, "--hans-wort", "schliessen") == 1
    text = capsys.readouterr().err
    assert "nicht belegbar" in text and "fremder-host" in text
    assert welt.effects == [] and welt.state == "OPEN" and welt.branch
    assert welt.target.is_dir()  # kein Pfad geraten, kein Ordner geloescht


@pytest.mark.parametrize("fern", [False, True])
def test_gl36_ohne_ordner_orca_rest_bricht_ab(welt, monkeypatch, fern):
    # Fehler: ausgelassene Hosts duerfen einen sichtbaren lokalen Ticket-Rest nicht verdecken.
    welt.ziele = []
    monkeypatch.setattr(welt, "orca", _gl36_naht(welt))
    # V7: #5329 rejects before the old rest check; neither route may now enter that core.
    if fern:
        with pytest.raises(ot.Abbruch, match="kein Ordner zu #2118"):
            ot.fern_beenden_vor_ort(welt, "2118", "schliessen", False, "hans-mini")
    else:
        with pytest.raises(ot.Abbruch, match="nicht belegbar"):
            ot.nachzug_ohne_worktree(welt, "2118", "schliessen", False)
    assert welt.effects == [] and welt.state == "OPEN" and welt.target.is_dir()


@pytest.mark.parametrize("liste", ["worktree", "agent"])
@pytest.mark.parametrize("fern", [False, True])
def test_gl36_ohne_ordner_truncated_bricht_ab(welt, monkeypatch, liste, fern):
    # Fehler: ohne Ordner darf weder die Worktree- noch die Sitzungs-Liste gekuerzt sein.
    welt.ziele = []
    welt.entry = False
    basis = _gl36_naht(welt)

    def orca(*args, **kwargs):
        daten = basis(*args, **kwargs)
        if args[:2] == ("worktree", "list"):
            # #5329: empty complete peer sight so this test isolates truncated, not E5 gaps.
            daten["hostScope"]["omittedHostIds"] = []
        if args[:2] == (liste, "list"):
            daten["truncated"] = True
        return daten

    monkeypatch.setattr(welt, "orca", orca)
    with pytest.raises(ot.Abbruch, match="unvollstaendig"):
        if fern:
            # Unit test of the authorized target core, AFTER a caller's E5 clearance.
            ot.fern_beenden_vor_ort(welt, "2118", "schliessen", False, "hans-mini", ordnerlos_erlaubt=True)
        else:
            ot.nachzug_ohne_worktree(welt, "2118", "schliessen", False)
    assert welt.effects == [] and welt.state == "OPEN"


def test_gl36_agent_liste_mit_ausgelassenen_hosts_blockiert_nicht(welt, monkeypatch):
    """Faengt: `orca agent list` mit ausgelassenen Runtime-Hosts bricht den Ende-Weg ab, obwohl
    der Ziel-Ordner lokal belegt ist — an drei Stellen (Wrapper `gezielt`, Vorpruefung des
    Fern-Laufs, Sitzungslesung in `beenden`/`_stand_im_ordner`); `sitzungen_im` faehrt hier die
    echte Naht-Lesung statt der Test-Attrappe, sonst waere die Sitzungslesung schein-gruen.
    Faengt nicht: das echte Orca-Schema am mini und den PowerShell-Transport des Fern-Codes."""
    orca = _gl36_naht(welt)
    monkeypatch.setattr(welt, "orca", orca)
    gelesen = []

    def echte_lesung(ordner, selektor=(), **kwargs):
        gelesen.append(ordner)
        return ot.Naht.sitzungen_im(SimpleNamespace(orca=orca), ordner, selektor)

    monkeypatch.setattr(welt, "sitzungen_im", echte_lesung)
    text = ot.fern_beenden_vor_ort(welt, "2118", "schliessen", False, "hans-mini")
    assert "Ticket zu" in text
    assert not welt.target.is_dir()
    assert ("orca", "worktree", "rm", "--worktree", "id:repo-id::" + str(welt.target),
            "--delete-branch") in welt.effects
    assert gelesen and gelesen[0] == welt.target


def test_gl36_fern_transport_laeuft_gegen_alte_bibliothek(welt, monkeypatch):
    # V7 T24/E7: Praemisse umgekehrt: Ziel-Klon liefert Einstieg, kein Quelltext-Mischstand.
    import base64

    basis = _gl36_naht(welt)
    code = []

    def orca(*args, **kwargs):
        if args[:2] == ("terminal", "create"):
            befehl = args[args.index("--command") + 1]
            kodiert = re.search(r"base64\.b64decode\(''([A-Za-z0-9+/=]+)''\)", befehl)
            assert kodiert is not None
            code.append(base64.b64decode(kodiert.group(1)).decode("utf-8"))
            raise ot.Abbruch("Terminal-Testgrenze")
        return basis(*args, **kwargs)

    monkeypatch.setattr(welt, "orca", orca)
    monkeypatch.setattr(ot, "klon_pfad", lambda *_: "D:/test")
    args = SimpleNamespace(rechner="hans-mini", ticket="2118", hans_wort="", pruefen=True)
    with pytest.raises(ot.Abbruch, match="Terminal-Testgrenze"):
        ot.fern_beenden(welt, args)
    assert len(code) == 1
    assert "def ohne_ordner_beenden(" not in code[0]
    assert "def fern_beenden_vor_ort(" not in code[0]
    assert "getattr(_ks_modul, _ks_name)" in code[0]
    assert "ergebnis = fern_beenden_vor_ort(Naht()," in code[0]


def test_gl36_verstuemmelte_zustandszeile_kippt_erfolg_nicht(welt, monkeypatch):
    # Fehler: kaputtes Zustands-JSON macht einen belegten Fern-Erfolg zum Fehlschlag.
    basis = _gl36_naht(welt)
    exitcode = [0]

    def orca(*args):
        if args[:2] == ("terminal", "create"):
            return {"terminal": {"handle": "test-gl36"}}
        if args[:2] == ("terminal", "read"):
            return {"terminal": {"tail": ['KS_ENDE_RESULT "erledigt"',
                                           'KS_ENDE_ZUSTAND {kaputt',
                                           f'KS_ENDE_EXIT {exitcode[0]}'],
                                 "nextCursor": 1, "status": "running"}}
        if args[:2] == ("terminal", "close"):
            return {}
        return basis(*args)

    monkeypatch.setattr(welt, "orca", orca)
    monkeypatch.setattr(ot, "klon_pfad", lambda *_: "D:/test")
    args = SimpleNamespace(rechner="hans-mini", ticket="2118", hans_wort="", pruefen=True)
    assert ot.fern_beenden(welt, args) == "erledigt"
    exitcode[0] = 1
    with pytest.raises(ot.Abbruch) as exc:
        ot.fern_beenden(welt, args)
    assert "KS_ENDE_ZUSTAND unlesbar: {kaputt" in str(exc.value)
    assert "Teilzustand:" in str(exc.value)


def test_gl36_fern_exit1_nennt_grund_der_gegenseite(fern_ende_3202, capsys):
    """Ticket-Kommentar 7661277935, Befund 2: `ende --rechner` bricht bei Exit 1 der Gegenseite
    bisher nur mit "Fern-Befehl beendet (Exit 1), kein belegter Abschluss" ab - ohne Grund.
    Am Fern-Rechner faengt der transportierte Code jede Ausnahme in `fern_beenden_vor_ort` und
    meldet sie als KS_ENDE_FEHLER-Zeile (Exit 1 bleibt); lokal steht der Grund als erste Zeile.
    Faengt nicht: das echte Orca-/Terminal-Schema am mini (Abnahme `ende --ticket 2062
    --rechner hans-mini`) und die echte gh-Antwort."""
    f = fern_ende_3202
    f.konfigurieren(modus="working")
    assert run(f.welt, "--rechner", "razer", "--hans-wort", "schliessen") == 1
    s = f.lesen()
    assert s["effects"] == [] and s["state"] == "OPEN" and f.ziel.is_dir()
    err = capsys.readouterr().err
    assert "Grund der Gegenseite: KindArbeitet: Kind arbeitet wieder" in err
    assert "Fern-Befehl beendet (Exit 1)" in err


def test_gl36_fern_exit1_ohne_fehler_zeile_nennt_letzte_ausgabe(welt, monkeypatch):
    """Fehlt die KS_ENDE_FEHLER-Zeile (alter Ziel-Klon, Abbruch vor dem Rueckmelde-Wrap), nennt
    der Abbruch die letzten Ausgabe-Zeilen der Gegenseite statt nichts."""
    basis = _gl36_naht(welt)

    def orca(*args):
        if args[:2] == ("terminal", "create"):
            return {"terminal": {"handle": "test-gl36"}}
        if args[:2] == ("terminal", "read"):
            return {"terminal": {"tail": ["alte Gegenseiten-Zeile", "KS_ENDE_EXIT 1"],
                                 "nextCursor": 1, "status": "running"}}
        if args[:2] == ("terminal", "close"):
            return {}
        return basis(*args)

    monkeypatch.setattr(welt, "orca", orca)
    monkeypatch.setattr(ot, "klon_pfad", lambda *_: "D:/test")
    args = SimpleNamespace(rechner="hans-mini", ticket="2118", hans_wort="", pruefen=True)
    with pytest.raises(ot.Abbruch, match="letzte Ausgabe-Zeilen der Gegenseite") as exc:
        ot.fern_beenden(welt, args)
    assert "alte Gegenseiten-Zeile" in str(exc.value)


def test_gl36_fern_fehler_prueft_und_nennt_teilzustand(fern_ende_3202, capsys):
    """Ticket-Kommentar 7661277935, Befund 2: nach Fern-Fehler NACH Terminal-Anlage wird der
    Ist-Zustand geprueft statt nur vermutet (lesend: `orca worktree list --environment` nach
    Ticket-Zweig/Ordner, `gh issue view --json state` lokal) und benannt - hier unveraendert.
    Faengt nicht: echte gh-/Orca-Antworten (Abnahme-Lauf) und neue Wirkung im Fern-Weg."""
    f = fern_ende_3202
    f.konfigurieren(modus="working")
    assert run(f.welt, "--rechner", "razer", "--hans-wort", "schliessen") == 1
    err = capsys.readouterr().err
    # V7: Keine Abschwaechung: Orca ist nur Registrierung; Git/Pfade jetzt separat belegen.
    assert "Teilzustand: unveraendert: Orca-Registrierung" in err
    assert "Ticket offen" in err
    # #6080: die Nachlese nennt jetzt ausdruecklich das gelesene Code-Repo.
    assert "Zweige am razer (Repo ks-bau): ['ticket/2118-test']" in err
    assert "'existiert': True" in err


def test_gl36_fern_teilzustand_liest_fehler_laut():
    """Ein Lesefehler bei der Teilzustands-Pruefung wird genannt ("nicht pruefbar"), nie
    verschluckt - je Teil (Orca-Liste, Issue-Zustand) einzeln."""
    class N:
        def orca(self, *a):
            raise ot.OrcaAusfall("Orca nicht erreichbar")

        def gh(self, *a):
            raise ot.Abbruch("gh kaputt")

    text = ot.fern_teilzustand(N(), "hans-mini", "2062",
                               {(r"C:/ks/Bau_System.worktrees/2062",
                                 "refs/heads/ticket/2062-a")})
    assert "Teilzustand: " in text
    assert "Orca-Teilzustand nicht pruefbar: Orca nicht erreichbar" in text
    assert "Issue-Zustand nicht pruefbar: gh kaputt" in text


def _gl36_transport_probe(welt, monkeypatch, tmp_path, importfehler=False, gitfehler=False,
                          pfadfehler=False):
    """Fuehrt den echten Payload aus; nur Import-/Git-/Terminal-Grenzen sind ersetzt."""
    # V7 (B′7.3 (c)): die Vorgabe des Schalters ist jetzt `ks-bau`; dieser Fern-Weg-Test bildet den Alt-Weg ab
    # (seit B′7.5a laeuft der Fern-Weg auch bei `ks-bau`; `alt` bleibt hier ausdruecklich gewaehlt).
    monkeypatch.setenv("KS_TICKET_WEG", "alt")
    import base64
    import builtins
    import contextlib
    import io
    from types import ModuleType

    basis = _gl36_naht(welt)
    gelesen, zeilen = [], []
    pfad = tmp_path / "remote-ticket"
    pfad.mkdir()
    remote = ModuleType("orca_ticket")
    remote.__dict__.update(vars(ot))  # #5329: complete target module before injecting one boundary fault.
    remote.Naht = lambda: welt
    # #6080: Der Ziel-Klon muss auch die Grundkopie sein, sonst sperrt das Orts-Tor vor dem Testfehler.
    monkeypatch.setattr(welt, "grundkopie_pfad", lambda projekt: tmp_path)
    remote.Abbruch = ot.Abbruch
    remote.json = json

    worktrees_aufrufe = []

    # V7 (B′7.3b (b), #5280): `worktrees()` nimmt jetzt `nr=` (Weg-Erkennung bei unlesbarem Klon); der Fake reicht es durch.
    def worktrees(_, **kw):
        worktrees_aufrufe.append(True)
        raise ot.Abbruch("Fern-Testfehler")

    # V7 E7: gleiche Fehlerstelle/Exit/Erwartungen; Einspritzort folgt Ziel-__globals__.
    # Die Ziel-Funktion bindet an ot, nicht mehr an die exec-Kopie der Attrappe.
    original_import = builtins.__import__

    def laden(name, *args, **kwargs):
        if name == "orca_ticket":
            if importfehler:
                raise ImportError("Alt-Klon fehlt Abhaengigkeit")
            return remote
        return original_import(name, *args, **kwargs)

    def git(argv, **kwargs):
        gelesen.append((argv, kwargs))
        assert kwargs["cwd"] == str(tmp_path)
        assert kwargs["stdin"] == subprocess.DEVNULL
        if gitfehler:
            raise subprocess.CalledProcessError(128, argv, stderr="Git nicht lesbar")
        if argv[1:3] == ["merge-base", "--is-ancestor"]:
            return SimpleNamespace(stdout="", returncode=0)
        if "branch" in argv:
            return SimpleNamespace(stdout="ticket/2118-rest\n")
        assert argv[-3:] == ["worktree", "list", "--porcelain"]
        if pfadfehler and any("branch" in aufruf for aufruf, _ in gelesen):
            raise subprocess.CalledProcessError(128, argv, stderr="Pfad nicht lesbar")
        return SimpleNamespace(stdout=f"worktree {pfad.as_posix()}\nHEAD abc\n"
                               "branch refs/heads/ticket/2118-rest\n\n")

    def orca(*args, **kwargs):
        if args[:2] == ("terminal", "create"):
            befehl = args[args.index("--command") + 1]
            kodiert = re.search(r"base64\.b64decode\(''([A-Za-z0-9+/=]+)''\)", befehl)
            aus = io.StringIO()
            with monkeypatch.context() as m, contextlib.redirect_stdout(aus):
                m.setattr(builtins, "__import__", laden)
                m.setattr(subprocess, "run", git)
                m.setattr(ot, "worktrees", worktrees)
                # Der Payload setzt sys.path; der Test baut ihn gemaess H4 zurueck.
                m.setattr(sys, "path", list(sys.path))
                try:
                    exec(base64.b64decode(kodiert.group(1)), {})
                except SystemExit as exc:
                    assert exc.code == 1
                except (ImportError, NameError):
                    # Terminal liefert stdout/Exit; ein ungekapselter Import ist kein Beleg.
                    pass
                else:
                    pytest.fail("Fern-Testfehler muss Exit 1 bleiben")
            zeilen.extend(aus.getvalue().splitlines())
            return {"terminal": {"handle": "gl36-probe"}}
        if args[:2] == ("terminal", "read"):
            return {"terminal": {"tail": [*zeilen, "KS_ENDE_EXIT 1"],
                                 "nextCursor": 1, "status": "running"}}
        if args[:2] == ("terminal", "close"):
            return {}
        return basis(*args, **kwargs)

    monkeypatch.setattr(welt, "orca", orca)
    monkeypatch.setattr(ot, "klon_pfad", lambda *_: str(tmp_path))
    args = SimpleNamespace(rechner="hans-mini", ticket="2118", hans_wort="", pruefen=True)
    with pytest.raises(ot.Abbruch) as exc:
        ot.fern_beenden(welt, args)
    if not importfehler and not gitfehler:
        assert len(worktrees_aufrufe) >= 1
    return str(exc.value), gelesen, zeilen, pfad


def test_gl36_pfadfehler_behaelt_gelesene_zweige(welt, monkeypatch, tmp_path):
    # Fehler: der Pfadfehler vernichtet bereits gelesene Zweige im transportierten finally.
    text, _, zeilen, _ = _gl36_transport_probe(welt, monkeypatch, tmp_path, pfadfehler=True)
    zustand = [json.loads(z[len("KS_ENDE_ZUSTAND "):]) for z in zeilen
               if z.startswith("KS_ENDE_ZUSTAND ")]
    assert len(zustand) == 1
    assert zustand[0]["zweige"] == ["ticket/2118-rest"]
    assert "CalledProcessError" in zustand[0]["fehler"]
    # #6080: Die Teilzustands-Lesung benennt nun das ausgewaehlte Repo.
    assert "Zweige am hans-mini (Repo ks-bau): ['ticket/2118-rest']" in text
    assert "nicht pruefbar: CalledProcessError" in text


@pytest.mark.parametrize("gitfehler", [False, True])
def test_gl36_teilzustand_liest_zweige_der_gegenseite(welt, monkeypatch, tmp_path, gitfehler):
    # Vorher: Orca-Eintraege wurden ohne Git-/Pfad-Lesung als Zweig-/Ordnerbeweis benutzt.
    text, gelesen, zeilen, pfad = _gl36_transport_probe(
        welt, monkeypatch, tmp_path, gitfehler=gitfehler)
    zustand = [json.loads(z[len("KS_ENDE_ZUSTAND "):]) for z in zeilen
               if z.startswith("KS_ENDE_ZUSTAND ")]
    assert len(zustand) == 1
    assert any("branch" in argv and "--list" in argv and "ticket/2118-*" in argv
               for argv, _ in gelesen)
    if gitfehler:
        assert "fehler" in zustand[0]
        # #6080: Lesefehler bleibt zwingend, jetzt mit ausdruecklicher Repo-Zuordnung.
        assert "Zweige/Ordner am hans-mini (Repo ks-bau) nicht pruefbar:" in text
    else:
        assert zustand[0]["zweige"] == ["ticket/2118-rest"]
        assert zustand[0]["ordner"] == [{"pfad": pfad.as_posix(), "existiert": True}]
        assert "ticket/2118-rest" in text and pfad.as_posix() in text
    assert "kein Zweig" not in text
    # Ohne transportierten Beleg bleibt die Git-/Dateisystem-Lesung ausdruecklich offen.
    ohne = ot.fern_teilzustand(welt, "hans-mini", "2118", set())
    # #6080: Kein transportierter Beleg bleibt offen, einschliesslich Repo-Angabe.
    assert "Zweige/Ordner am hans-mini (Repo kalter-stern) nicht gelesen" in ohne
    assert "kein Zweig" not in ohne


@pytest.mark.parametrize("defekt", ["truncated", "hostScope", "worktrees"])
def test_gl36_teilzustand_gekuerzte_nachlese_nicht_pruefbar(welt, monkeypatch, defekt):
    # Vorher: Nachlese pruefte nur worktrees, nicht truncated/hostScope wie die Vorpruefung.
    daten = {"worktrees": [], "truncated": False, "hostScope": {"omittedHostIds": []}}
    if defekt == "truncated":
        daten[defekt] = True
    else:
        daten[defekt] = None
    monkeypatch.setattr(welt, "orca", lambda *a: daten)
    text = ot.fern_teilzustand(welt, "hans-mini", "2118", set())
    assert "Orca-Teilzustand nicht pruefbar:" in text
    assert "unveraendert:" not in text and "geaendert:" not in text
    assert "Ticket offen" in text


def test_gl36_teilzustand_geaendert_wird_benannt(welt, monkeypatch):
    # Absicherung: geaenderte Orca-Registrierung wird samt Vorher/Nachher benannt, nicht Git.
    monkeypatch.setattr(welt, "orca", lambda *a: {
        "worktrees": [], "truncated": False, "hostScope": {"omittedHostIds": []}})
    vorher = {(ot.norm(str(welt.target)), "refs/heads/ticket/2118-test")}
    text = ot.fern_teilzustand(welt, "hans-mini", "2118", vorher)
    assert "geaendert:" in text and repr(sorted(vorher)) in text and "jetzt []" in text
    assert "Orca-Registrierung" in text
    assert "Ticket offen" in text
    # #6080: Die fehlende Lesung bleibt benannt; die Meldung traegt jetzt das Repo.
    assert "Zweige/Ordner am hans-mini (Repo kalter-stern) nicht gelesen" in text


def test_gl36_fern_importfehler_meldet_grund(welt, monkeypatch, tmp_path):
    # Vorher: from orca_ticket import * lag vor dem try; stdout trug keinen Fehlergrund.
    text, _, zeilen, _ = _gl36_transport_probe(welt, monkeypatch, tmp_path, importfehler=True)
    # V7: #5329 E1 standardizes missing target dependencies as a stale-clone error.
    assert any(z.startswith('KS_ENDE_FEHLER "RuntimeError: Klon am Rechner hans-mini veraltet') for z in zeilen)
    assert "git pull --ff-only" in text and "Alt-Klon fehlt Abhaengigkeit" in text
    assert "Fern-Befehl beendet (Exit 1)" in text
    assert any(z.startswith("KS_ENDE_ZUSTAND ") for z in zeilen)


def test_gl25_fern_beenden_vor_ort_nennt_ort(monkeypatch):
    # V7 (B′7.3 (c)): kein Fake dieser Datei -> Alt-Weg ausdruecklich setzen; die Vorgabe ist jetzt `ks-bau`
    # (sonst bricht `worktrees()` an einem fehlenden ks-bau-Klon ab, bevor die geprueften Meldungen entstehen).
    monkeypatch.setenv("KS_TICKET_WEG", "alt")

    class _N:
        orca = None

        def git(self, *a, **kw):
            return SimpleNamespace(stdout="", returncode=0)

        def grundkopie_pfad(self, projekt):      # V7 (#5280): `worktrees()` fragt den Klon ueber die Naht; hier: kein Klon
            return Path("klon-nicht-vorhanden")

    def unvollstaendig(*a, **kw):
        return {"truncated": True, "worktrees": [], "hostScope": {"omittedHostIds": []}}

    for ort, name in [("mini", "mini-Worktree-Liste unvollstaendig"),
                      (None, "Fern-Rechner-Worktree-Liste unvollstaendig")]:
        n = _N()
        n.orca = unvollstaendig
        kw = {} if ort is None else {"ort": ort}
        with pytest.raises(ot.Abbruch) as exc:
            ot.fern_beenden_vor_ort(n, "1", "", True, **kw)
        assert name in str(exc.value)


def _orca_mit_selektor(welt, selektor):
    basis = orca_mit_fremdhost(welt, "fremder-host")

    def f(*args):
        daten = basis(*args)
        if args[:2] == ("worktree", "list") and selektor is not None:
            daten["hostScope"]["omittedHostSelectors"] = [{"hostId": "fremder-host", "selector": selektor}]
        return daten
    return f


# RV-3 (#4645): Parameter-IDs geaendert, ort_name() zeigt den Orca-Namen ohne Grossschreibung ("razer" statt "Razer").
@pytest.mark.parametrize("selektor,erwartet,verboten", [
    ("--environment razer", " Liegt der Ordner am razer? Dann `ende --ticket <nr> --rechner razer`.", "mini"),
    ("--environment mini", " Liegt der Ordner am mini? Dann `ende --ticket <nr> --rechner mini`.", "razer"),
])
def test_gl25_ende_hinweis_nennt_rechner_aus_ausgelassenem_host(welt, monkeypatch, capsys, selektor, erwartet, verboten):
    monkeypatch.setattr(welt, "orca", _orca_mit_selektor(welt, selektor))
    assert run(welt, "--hans-wort", "schliessen") == 1
    err = capsys.readouterr().err
    assert err.endswith(erwartet + "\n")
    assert verboten not in err
    assert welt.effects == [] and welt.state == "OPEN"


def test_gl25_ende_hinweis_ohne_selektor_nennt_kandidaten_laut(welt, monkeypatch, capsys):
    monkeypatch.setattr(welt, "orca", _orca_mit_selektor(welt, None))
    assert run(welt, "--hans-wort", "schliessen") == 1
    err = capsys.readouterr().err
    # keine feste Rechnerliste: kein `mini` geraten; Host-Id und Verweis auf die Orca-Liste stehen laut da
    # RV-3: ohne Selektor auch kein Razer-Satz mehr (kein Rechnername im Code)
    assert "mini" not in err
    assert "Rechner nicht bestimmbar" in err and "fremder-host" in err and "orca host list" in err and "--rechner <name>" in err


# --- #4033 E1: Starter optional bei `neustart --selbst`, Grund-Zeile, keine Compact-Bitte -------

VERBOTEN_H7 = ("compact", "neuer chat", "neuen chat")


def selbst_ohne_starter(w):
    """Auftrag.md wie bei einer von Hand geoeffneten Sitzung: keine Zeile `Starter:`."""
    w.ohne_starter = True
    (w.ordner / "Auftrag.md").write_text(
        "# Auftrag zu Ticket #2700: Neuer Bau Test\n\n## Erster Schritt\nx\n", encoding="utf-8")


def test_selbst_ohne_starter_zeile_meldet_an(selbst_welt, capsys):
    """T1.1: Fängt die Starter-Prüfung. Fängt nicht: echter WMI/Orca-Start und echte Fremd-Sitzung."""
    w = selbst_welt
    selbst_ohne_starter(w)
    assert ot.main(["neustart", w.nr, "--selbst"], naht=w) == 0
    daten = ot.selbst_lesen(w.merker)
    assert daten["zustand"] == "wartet" and daten["starter"] is None
    assert len(w.start_argv) == 1
    assert "Nachfolge angemeldet" in capsys.readouterr().out


def test_selbst_zwei_starter_zeilen_bleibt_abbruch(selbst_welt, capsys):
    """T1.2: Schutz gegen Aufweichen. Fängt: Mehrdeutigkeit. Fängt nicht: Leerzeichen-Varianten."""
    w = selbst_welt
    with (w.ordner / "Auftrag.md").open("a", encoding="utf-8") as f:
        f.write("Starter: orca_session_id:zweiter\n")
    assert ot.main(["neustart", w.nr, "--selbst"], naht=w) == 1
    err = capsys.readouterr().err
    assert err.rstrip().splitlines()[-1] == "NACHFOLGE-GRUND: starter-mehrdeutig"
    assert not w.merker.exists() and not w.start_argv


@pytest.mark.parametrize("starter_ticket", [None, "872"])
def test_selbst_fehler_ohne_starter_geht_an_alte_sitzung(selbst_welt, starter_ticket):
    """T1.3: Fängt das Meldeziel. Fängt nicht: Zustellung bei Orca-Ausfall (nur lokaler Merker)."""
    w = selbst_welt
    # #4281: fehlende Starter-Kennung ist nicht dasselbe wie fehlendes Starter-Ticket.
    ot.starter_ticket_setzen(w.ordner / "Auftrag.md", starter_ticket)
    daten, _ = ot.selbst_reservieren(w, w.merker, "anmeldung")
    ot.selbst_wechsel(w.merker, daten["zeichen"], {"anmeldung"}, "anmeldung", nr=w.nr,
                      ordner=str(w.ordner), alt="alt-1", starter=None, rolle=w.role,
                      agent=None, model=None, orca_pfad=w.orca_pfad())
    ot.selbst_melden(w, w.merker, daten["zeichen"], "fehler", "Warte-Prozess tot", code="warteprozess-tot")
    sendung = orca_calls(w, "orchestration", "send")
    if starter_ticket is None:
        assert len(sendung) == 1 and sendung[0][3] == "orca_session_id:alt-1"
        text = sendung[0][-1]
    else:
        assert sendung == []
        kommentare = [a for a in w.log if a[0] == "kommentar"]
        assert [a[3] for a in kommentare] == [w.nr, starter_ticket]
        text = kommentare[1][kommentare[1].index("--body") + 1]
    assert "NACHFOLGE-GRUND: warteprozess-tot" in text
    assert "compact" not in text.lower()


def test_neustart_ausfuehren_selbst_ohne_starter_erfindet_keine_zeile(selbst_welt):
    """T1.4: Fängt eine erfundene Zeile. Fängt nicht: Zeilen, die ein anderer Prozess später schreibt."""
    w = selbst_welt
    selbst_ohne_starter(w)
    w.role = "planer"
    w.folge = [("done", "a")] * 7
    roh, _ = ot.selbst_reservieren(w, w.merker, "anmeldung")
    daten = ot.selbst_wechsel(w.merker, roh["zeichen"], {"anmeldung"}, "anmeldung", nr=w.nr,
                              ordner=str(w.ordner), alt="alt-1", starter=None, rolle=w.role,
                              agent=None, model=None, orca_pfad=w.orca_pfad())
    w.pid = 202
    assert ot.main(["neustart", w.nr, "--selbst-lauf", str(w.merker), "--zeichen", daten["zeichen"]],
                   naht=w) == 0
    assert ot.selbst_lesen(w.merker)["zustand"] == "erledigt"
    assert len(orca_calls(w, "agent", "launch")) == 1
    text = (w.ordner / "Auftrag.md").read_text(encoding="utf-8")
    assert "Starter:" not in text


def _grund_h7_an(w, mp):
    w.h7 = "an"


def _grund_h7_unlesbar(w, mp):
    def unlesbar(*args):
        raise ot.Abbruch("unlesbar")
    mp.setattr(w, "halte_stellung", unlesbar)


def _grund_starter_mehrdeutig(w, mp):
    with (w.ordner / "Auftrag.md").open("a", encoding="utf-8") as f:
        f.write("Starter: orca_session_id:zweiter\n")


def _grund_chats_anzahl(w, mp):
    w.chat_agenten.append(chat_eintrag("zweiter"))


def _grund_terminal_offen(w, mp):
    w.chat_agenten[0]["kind"] = "terminal"


def _grund_fremde_host(w, mp):
    w.chat_agenten.append(chat_eintrag("fern", hostId="anderer-rechner"))


def _grund_sitzung_laeuft(w, mp):
    w.chat_agenten.append(chat_eintrag("fremd-arbeitet", state="working"))


def _grund_eigener_chat_nicht_einziger(w, mp):
    ot.alt_chat_setzen(w.ordner, "alt-1")
    w.chat_agenten[0]["state"] = "done"
    w.chat_agenten.append(chat_eintrag("zweiter"))


def _grund_eigene_sitzung_fehlt(w, mp):
    ot.alt_chat_setzen(w.ordner, "alt-1")
    w.chat_agenten[0]["state"] = "done"


def _grund_kein_windows(w, mp):
    w.nt = False


def _grund_rolle_unlesbar(w, mp):
    w.role = None


def _grund_ordner_abweichend(w, mp):
    mp.chdir(w.caller)


def _grund_worktree_anzahl(w, mp):
    w.ziele.clear()


def _grund_merker_aktiv(w, mp):
    selbst_vormerken(w)


def _grund_merker_gesperrt(w, mp):
    daten, _ = ot.selbst_reservieren(w, w.merker, "anmeldung")
    with ot.selbst_sperre(w.merker):
        daten.update(zustand="unklar", handgriff=ot.selbst_handgriff())
        ot.selbst_schreiben(w.merker, daten)


def _grund_warteprozess_tot(w, mp):
    w.beim_pause = lambda: w.tote.add(202)


def _grund_anmeldung_zurueckgezogen(w, mp):
    w.beim_pause = lambda: w.merker.unlink()


GRUND_FAELLE = [
    ("h7-an", _grund_h7_an), ("h7-unlesbar", _grund_h7_unlesbar),
    ("starter-mehrdeutig", _grund_starter_mehrdeutig), ("chats-anzahl", _grund_chats_anzahl),
    ("terminal-offen", _grund_terminal_offen), ("fremde-host", _grund_fremde_host),
    ("sitzung-laeuft", _grund_sitzung_laeuft),
    ("eigener-chat-nicht-einziger", _grund_eigener_chat_nicht_einziger),
    ("eigene-sitzung-fehlt", _grund_eigene_sitzung_fehlt), ("kein-windows-start", _grund_kein_windows),
    ("rolle-unlesbar", _grund_rolle_unlesbar), ("ordner-abweichend", _grund_ordner_abweichend),
    ("worktree-anzahl", _grund_worktree_anzahl), ("merker-aktiv", _grund_merker_aktiv),
    ("merker-gesperrt", _grund_merker_gesperrt), ("warteprozess-tot", _grund_warteprozess_tot),
    ("anmeldung-zurueckgezogen", _grund_anmeldung_zurueckgezogen),
]


@pytest.mark.parametrize("code,lage", GRUND_FAELLE, ids=[c for c, _ in GRUND_FAELLE])
def test_selbst_verweigerung_nennt_konkreten_grund(selbst_welt, monkeypatch, capsys, code, lage):
    """T1.5: Fängt fehlenden oder vertauschten Grund. Fängt nicht: Gründe, die erst im echten Orca
    auftreten (z. B. Zustandsflackern)."""
    w = selbst_welt
    lage(w, monkeypatch)
    assert ot.main(["neustart", w.nr, "--selbst"], naht=w) == 1
    err = capsys.readouterr().err
    zeilen = err.rstrip().splitlines()
    assert zeilen[-1] == f"NACHFOLGE-GRUND: {code}", err
    assert any(z.startswith("ABBRUCH: ") or z.startswith("Orca nicht erreichbar") for z in zeilen)
    assert not orca_calls(w, "agent", "launch")
    if code not in ("merker-aktiv", "merker-gesperrt", "warteprozess-tot", "anmeldung-zurueckgezogen"):
        assert not w.merker.exists() and not w.start_argv
    if code == "worktree-anzahl":
        return  # kein Ticket-Ordner bekannt: die Protokolldatei hat keinen Ort (nur die Grund-Zeile)
    protokoll = w.merker.with_name("neustart_selbst_protokoll.jsonl")
    letzte = json.loads(protokoll.read_text(encoding="utf-8").splitlines()[-1])
    assert letzte["art"] == "verweigert" and letzte["code"] == code


def test_selbst_h7_an_und_unlesbar_sind_zwei_gruende(selbst_welt, monkeypatch, capsys):
    """T1.5 (Zusatz): `h7-an` und `h7-unlesbar` geben nie dieselbe Meldung."""
    w = selbst_welt
    w.h7 = "an"
    ot.main(["neustart", w.nr, "--selbst"], naht=w)
    an = capsys.readouterr().err
    _grund_h7_unlesbar(w, monkeypatch)
    ot.main(["neustart", w.nr, "--selbst"], naht=w)
    unlesbar = capsys.readouterr().err
    assert "steht auf an" in an and "Tafel unlesbar" not in an
    assert "Tafel unlesbar" in unlesbar and "steht auf an" not in unlesbar


@pytest.mark.parametrize("code,lage", [
    ("terminal-offen", _grund_terminal_offen), ("chats-anzahl", _grund_chats_anzahl),
    ("eigener-chat-nicht-einziger", _grund_eigener_chat_nicht_einziger),
])
def test_selbst_grund_code_ueberlebt_neustart_plan(selbst_welt, monkeypatch, capsys, code, lage):
    """T1.7: Fängt Codeverlust zwischen `neustart_plan()` und `selbst_anmelden()` (nie `sonstig`).
    Fängt nicht: mehrere gleichzeitige Fehler (es gilt der erste, siehe naechster Test)."""
    w = selbst_welt
    lage(w, monkeypatch)
    plan = ot.neustart_plan(w, w.nr, "alt-1", selbst=True, eigener_arbeitet=True)
    assert plan["fehler_codes"][0] == code and len(plan["fehler"]) == len(plan["fehler_codes"])
    assert ot.main(["neustart", w.nr, "--selbst"], naht=w) == 1
    assert capsys.readouterr().err.rstrip().splitlines()[-1] == f"NACHFOLGE-GRUND: {code}"


def test_neustart_plan_worktree_anzahl_und_erster_fehler_gilt(selbst_welt):
    """T1.7 (Zusatz): `worktree-anzahl` direkt am Plan; bei zwei Fehlern gilt der erste."""
    w = selbst_welt
    w.chat_agenten[0].pop("hostId")  # erster Fehler: Starter ohne hostId (sonstig), danach fremde-host
    plan = ot.neustart_plan(w, w.nr, "alt-1", selbst=True, eigener_arbeitet=True)
    assert plan["fehler_codes"][0] == "sonstig" and "fremde-host" in plan["fehler_codes"]
    w.ziele.clear()
    plan = ot.neustart_plan(w, w.nr, "alt-1", selbst=True, eigener_arbeitet=True)
    assert plan["fehler_codes"] == ["worktree-anzahl"]


def test_selbst_protokollzeile_angehaengt(selbst_welt):
    """T1.8: Fängt überschriebene Spur, verlorene Verweigerung. Fängt nicht: Parallelschreiber."""
    w = selbst_welt
    protokoll = w.merker.with_name("neustart_selbst_protokoll.jsonl")
    assert ot.main(["neustart", w.nr, "--selbst"], naht=w) == 0
    zeilen = [json.loads(z) for z in protokoll.read_text(encoding="utf-8").splitlines()]
    assert len(zeilen) == 1 and zeilen[0]["art"] == "angemeldet"
    assert zeilen[0]["ticket"] == w.nr and zeilen[0]["sitzung"] == "alt-1" and zeilen[0]["zeit"]
    # zweiter Lauf: Merker aktiv -> Verweigerung, der Merker aendert sich, die Spur waechst
    assert ot.main(["neustart", w.nr, "--selbst"], naht=w) == 1
    zeilen = [json.loads(z) for z in protokoll.read_text(encoding="utf-8").splitlines()]
    assert [z["art"] for z in zeilen] == ["angemeldet", "verweigert"] and zeilen[1]["code"] == "merker-aktiv"


def test_selbst_protokoll_schreibfehler_ist_laut_nie_abbruch(selbst_welt, monkeypatch, capsys):
    """T1.8 (Zusatz): Schreibfehler -> stderr-Zeile, die Anmeldung laeuft weiter."""
    w = selbst_welt
    orig = Path.open

    def kaputt(self, *a, **k):
        if self.name == "neustart_selbst_protokoll.jsonl":
            raise OSError("voll")
        return orig(self, *a, **k)

    monkeypatch.setattr(Path, "open", kaputt)
    assert ot.main(["neustart", w.nr, "--selbst"], naht=w) == 0
    assert "Nachfolge-Protokoll nicht geschrieben: voll" in capsys.readouterr().err


def test_halt7_texte_enthalten_nie_compact_bitte(selbst_welt, monkeypatch, capsys):
    """T1.6 (Hans 2026-12-10): kein „compact“, „neuer Chat“, „neuen Chat“ in Texten des Halt-7-Wegs.
    Fängt: Wiedereinladung der Bitte aus dem Code. Fängt nicht: Regeln/Kern (T4.1), frei formulierte
    Sitzungstexte."""
    w = selbst_welt
    w.role = "planer"
    texte = []
    for h7 in ("an", "semi", "aus"):
        w.h7 = h7
        ot.main(["neustart", w.nr, "--pruefen"], naht=w)
        ot.main(["neustart", w.nr, "--selbst", "--pruefen"], naht=w)
        ot.main(["neustart", w.nr], naht=w)  # Starter-Weg: bei `an` der Halt-Text
        texte.append(capsys.readouterr())
    w.h7 = "an"
    ot.main(["neustart", w.nr, "--selbst"], naht=w)
    texte.append(capsys.readouterr())
    _grund_h7_unlesbar(w, monkeypatch)
    ot.main(["neustart", w.nr, "--selbst"], naht=w)
    texte.append(capsys.readouterr())
    text = "\n".join(t.out + t.err for t in texte).lower()
    assert "steht auf an" in text and "tafel unlesbar" in text
    for verboten in VERBOTEN_H7:
        assert verboten not in text, verboten
    # selbst_melden mit und ohne Starter
    for starter in ("ursprung", None):
        daten, _ = ot.selbst_reservieren(w, w.merker, "anmeldung")
        ot.selbst_wechsel(w.merker, daten["zeichen"], {"anmeldung"}, "anmeldung", nr=w.nr,
                          ordner=str(w.ordner), alt="alt-1", starter=starter, rolle=w.role,
                          agent=None, model=None, orca_pfad=w.orca_pfad())
        ot.selbst_melden(w, w.merker, daten["zeichen"], "abgebrochen", "Tafel h7 nicht mehr semi/aus",
                         code="h7-an")
    gesendet = " ".join(str(a) for a in orca_calls(w, "orchestration", "send")).lower()
    assert "nachfolge-grund: h7-an" in gesendet
    for verboten in VERBOTEN_H7:
        assert verboten not in gesendet, verboten
    # Starter-Meldung des Hooks (nachzug.py)
    hook = nachzug._fuellstand_text("2700", 70, 700, 1000, "aus der Umgebung").lower()
    for verboten in VERBOTEN_H7:
        assert verboten not in hook, verboten


def _nachfolge_grund_gesendet(w):
    # #4281: Fehler mit Starter-Ticket gehen als Uebergabe-Kommentar; die Code-Pruefung bleibt gleich streng.
    if ot.selbst_lesen(w.merker)["zustand"] == "fehler":
        assert orca_calls(w, "orchestration", "send") == []
        kommentare = [a for a in w.log if a[0] == "kommentar" and a[3] == "872"]
        kommentar, = kommentare
        return kommentar[kommentar.index("--body") + 1]
    return " ".join(str(a[-1]) for a in orca_calls(w, "orchestration", "send"))


@pytest.mark.parametrize("lage,code", [("an", "h7-an"), ("unlesbar", "h7-unlesbar")])
def test_selbst_warteprozess_h7_grund_code_bis_nachfolge_grund(selbst_welt, monkeypatch, lage, code):
    """Audit-Nachbesserung 2 (#4033), Einwand 3. Fängt: `selbst_melden(..., str(exc))` im Warteprozess ohne
    `code=exc.code` -> `NACHFOLGE-GRUND: sonstig`. Fängt nicht: den Tafel-Wechsel im echten Orca-Zug."""
    w = selbst_welt
    w.folge = ["done"] * 6
    if lage == "an":
        w.h7 = "an"
    else:
        def unlesbar(*args):
            raise ot.Abbruch("unlesbar")
        monkeypatch.setattr(w, "halte_stellung", unlesbar)
    assert selbst_lauf(w) == 1
    assert f"NACHFOLGE-GRUND: {code}" in _nachfolge_grund_gesendet(w)


def test_selbst_warteprozess_plan_fehlercode_bis_nachfolge_grund(selbst_welt, monkeypatch):
    """Audit Runde 3 (#4033), Einwand 2. Fängt: `Abbruch("; ".join(plan["fehler"]))` ohne `code=` und
    `selbst_melden(..., str(exc))` ohne Code in der zweiten Planprüfung des Warteprozesses -> `NACHFOLGE-GRUND:
    sonstig` statt `chats-anzahl`. Fängt nicht: das Auftreten eines zweiten Chats im echten Orca-Zug."""
    w = selbst_welt
    w.folge = ["done"] * 6
    echt = ot.neustart_plan

    def plan_mit_fehler(*args, **kwargs):
        plan = echt(*args, **kwargs)
        ot.plan_fehler(plan, "2 erreichbare Chat-Sitzungen im Ordner (erwartet: 1)", "chats-anzahl")
        plan["startbar"] = False
        return plan
    monkeypatch.setattr(ot, "neustart_plan", plan_mit_fehler)
    assert selbst_lauf(w) == 1
    gesendet = _nachfolge_grund_gesendet(w)
    assert "NACHFOLGE-GRUND: chats-anzahl" in gesendet and "NACHFOLGE-GRUND: sonstig" not in gesendet


def test_selbst_warteprozess_ausfuehren_abbruch_code_bis_nachfolge_grund(selbst_welt, monkeypatch):
    """Audit Runde 3 (#4033), Einwand 2. Fängt: Abbruch-Code aus `neustart_ausfuehren` geht im Warteprozess
    verloren (`sonstig`). Fängt nicht: den echten Orca-Start."""
    w = selbst_welt
    w.folge = ["done"] * 6

    def ausfuehren(*args, **kwargs):
        raise ot.Abbruch("Start verweigert", code="orca-ausfall")
    monkeypatch.setattr(ot, "neustart_ausfuehren", ausfuehren)
    assert selbst_lauf(w) == 1
    gesendet = _nachfolge_grund_gesendet(w)
    assert "NACHFOLGE-GRUND: orca-ausfall" in gesendet and "NACHFOLGE-GRUND: sonstig" not in gesendet


def test_selbst_zweite_planpruefung_h7_unlesbar_ist_nicht_h7_an(selbst_welt, monkeypatch):
    """Audit-Nachbesserung 2 (#4033), Einwand 3. Fängt: pauschales `code="h7-an"` bei unlesbarer Tafel in der
    zweiten Planprüfung. Fängt nicht: eine Tafel, die erst nach dem Plan unlesbar wird."""
    w = selbst_welt
    w.folge = ["done"] * 6
    aufrufe = []

    def zweimal(*args):
        aufrufe.append(args)
        if len(aufrufe) >= 2:
            raise ot.Abbruch("unlesbar")
        return "aus", "Test-Tafel"
    monkeypatch.setattr(w, "halte_stellung", zweimal)
    assert selbst_lauf(w) == 1
    gesendet = _nachfolge_grund_gesendet(w)
    assert "NACHFOLGE-GRUND: h7-unlesbar" in gesendet and "NACHFOLGE-GRUND: h7-an" not in gesendet


# ---------------------------------------------------------------------------------------------
# GL-39 (#4343) N1: Halter nach gescheitertem `rm` nennen. Fakes fangen Logik, Reihenfolge und
# Meldungen; sie fangen nicht das echte Windows-Sperrverhalten (dafuer der Windows-Einzeltest unten
# und die Messprotokolle) und nicht Orcas internen Stopp.
# ---------------------------------------------------------------------------------------------

def _halter(treffer=(), fehler=()):
    return SimpleNamespace(treffer=list(treffer), fehler=list(fehler), nicht_lesbar=0, nicht_lesbar_eigen=0, dateien=0)


def test_gl39_normalfall_kein_halter_aufruf(welt, capsys):
    # Faengt: eine Vorab-Sperre oder Halter-Lesung im Normalfall (rm klappt). Absicherung: gruen auf dem alten Stand.
    assert run(welt, "--hans-wort", "ja") == 0
    assert not welt.target.exists() and not welt.branch and not welt.entry
    assert len([e for e in welt.effects if e[:3] == ("orca", "worktree", "rm")]) == 1
    assert not any(c[0] == "halter" for c in welt.calls)
    assert not any(c[:2] == ("git", "ls-tree") or (c[0] == "git" and "restore" in c[:3]) for c in welt.calls)


def test_gl39_halter_rm_exit0_ordner_noch_da(welt, capsys):
    # Faengt: rm Exit 0, Ordner bleibt (Muster M2b) -> Meldung nennt keinen Halter.
    welt.rm_ohne_wirkung = True
    welt.halter = _halter(treffer=[(4711, "python.exe")])
    assert run(welt, "--hans-wort", "ja") == 1
    err = capsys.readouterr().err
    assert "Rest-Ordner, Halter: PID 4711 python.exe" in err
    assert "erneut `ende`, sobald die Halter weg sind" in err
    assert welt.target.is_dir()
    assert len([e for e in welt.effects if e[:3] == ("orca", "worktree", "rm")]) == 1
    assert not any("--force" in e for e in welt.effects)
    assert len([c for c in welt.calls if c[0] == "halter"]) == 1


@pytest.mark.parametrize("mit_halter", [True, False], ids=["mit_halter", "ohne_halter_a3"])
def test_gl39_halter_rm_orcaausfall(welt, capsys, mit_halter):
    # Faengt: rm Exit!=0 (OrcaAusfall aus Naht.orca) ueberspringt die "noch da"-Pruefung, der Halter wird
    # nicht gelesen. A3: ohne Halter kein leeres "erneut ende", sondern Befund/Handgriff.
    welt.rm_fehler = True
    welt.rm_fehler_art = ot.OrcaAusfall
    if mit_halter:
        welt.halter = _halter(treffer=[(4711, "python.exe")])
    assert run(welt, "--hans-wort", "ja") == 1
    err = capsys.readouterr().err
    assert any(c[0] == "halter" for c in welt.calls)     # Halter-Lesung lief trotz uebersprungener "noch da"-Pruefung
    if mit_halter:
        assert "Rest-Ordner, Halter: PID 4711 python.exe" in err
        assert "erneut `ende`, sobald die Halter weg sind" in err
    else:
        assert "kein Halter gefunden" in err and "scripts/befunde.py" in err
        assert "sobald die Halter weg sind" not in err


def test_gl39_halter_meldung_ohne_registrierung(welt, capsys):
    # Faengt: Rest ohne Registrierung (Fall b, GL39-P1 geparkt) bekommt dieselbe "erneut ende"-Meldung statt
    # Handgriff; es wird nichts geloescht.
    welt.rm_ohne_wirkung = True
    welt.rm_entregistriert = True
    welt.halter = _halter(treffer=[(4711, "python.exe")])
    assert run(welt, "--hans-wort", "ja") == 1
    err = capsys.readouterr().err
    assert "Rest ohne Registrierung (GL39-P1 geparkt): die Sitzung prueft den Ordner selbst" in err
    assert 'halte_tafel.py handgriff --ticket 2118 --handgriff "Loeschen freigeben: <Ordner>"' in err
    assert '--vorbereitet "<Pruefergebnis>"' in err and '--fester-halt loeschung' in err
    assert "sobald die Halter weg sind" not in err
    assert welt.target.is_dir()
    assert len([e for e in welt.effects if e[:3] == ("orca", "worktree", "rm")]) == 1


class _RmFake:
    """Restart-Manager-Ersatz: je Aufruf der Liste der Reihe nach (rc, need, treffer)."""

    def __init__(self, registrieren=0, listen=((0, 0, []),)):
        self.reg, self.listen, self.aufrufe, self.beendet = registrieren, list(listen), [], 0

    def start(self):
        return "sitzung"

    def registrieren(self, sitzung, dateien):
        return self.reg

    def liste(self, sitzung, kapazitaet):
        self.aufrufe.append(kapazitaet)
        return self.listen.pop(0)

    def ende(self, sitzung):
        self.beendet += 1


def test_gl39_halter_nicht_bestimmbar(welt, capsys):
    # Faengt: Messfehler wird zu Entwarnung ("kein Halter"). Jeder Messfehler -> "Halter nicht bestimmbar".
    welt.rm_ohne_wirkung = True
    welt.halter = _halter(fehler=["Restart Manager rc=5"])
    assert run(welt, "--hans-wort", "ja") == 1
    err = capsys.readouterr().err
    assert "Halter nicht bestimmbar" in err and "Restart Manager rc=5" in err
    assert "kein Halter gefunden" not in err and "Entwarnung" not in err
    assert welt.target.is_dir()
    # Restart-Manager-Rueckgaben: 0 = kein Halter; 234 -> nachfassen, zweiter Rueckgabewert muss 0 sein;
    # jeder andere Wert = nicht bestimmbar.
    assert ot.restart_manager_halter(_RmFake(listen=[(0, 0, [])]), ["a"]) == []
    nachfassen = _RmFake(listen=[(234, 1, []), (0, 1, [(99, "x.exe")])])
    assert ot.restart_manager_halter(nachfassen, ["a"]) == [(99, "x.exe")]
    assert nachfassen.aufrufe == [0, 1] and nachfassen.beendet == 1
    for rm in (_RmFake(listen=[(5, 0, [])]), _RmFake(listen=[(234, 1, []), (87, 1, [])]),
               _RmFake(listen=[(234, 1, []), (234, 2, [])]), _RmFake(registrieren=5)):
        with pytest.raises(ot.HalterFehler):
            ot.restart_manager_halter(rm, ["a"])
        assert rm.beendet == 1                      # Sitzung wird auch im Fehlerfall beendet


def test_gl39_halter_echt_windows(tmp_path):
    # Windows-Einzeltest ohne skip: unter Windows echter Unterprozess mit cwd UND offener Datei im Ordner
    # (Restart Manager + psutil); sonst gilt die Gegenprobe: ohne Windows ist die Messung "nicht bestimmbar"
    # und kein Halter-Treffer wird erfunden (Begruendung: der Restart Manager ist Windows-API).
    ordner, leer = tmp_path / "ordner", tmp_path / "leer"
    ordner.mkdir()
    leer.mkdir()
    (ordner / "halt.txt").write_text("x", encoding="utf-8")
    if sys.platform != "win32":
        h = ot.Naht.halter_messen(ordner)
        assert h.fehler and any("Restart Manager" in f for f in h.fehler)
        return
    kind = subprocess.Popen(
        [sys.executable, "-c", "import time; h=open('halt.txt','rb'); print('bereit',flush=True); time.sleep(60)"],
        cwd=ordner, stdout=subprocess.PIPE, text=True, **verborgen_kwargs())
    try:
        assert kind.stdout.readline().strip() == "bereit"
        h = ot.Naht.halter_messen(ordner)
        assert kind.pid in [pid for pid, _ in h.treffer], h
        leer_h = ot.Naht.halter_messen(leer)
        # Begruendung (Halt-Protokoll #4343 issuecomment-7688575678): unlesbare Prozesse sind kein Messfehler mehr;
        # im leeren Ordner darf es weder Treffer noch Messfehler geben (nur gezaehlte unlesbare Prozesse).
        assert leer_h.treffer == [] and leer_h.fehler == []
    finally:
        kind.kill()
        kind.wait()


# --- GL-39 Runde 2, E1: AccessDenied bei cwd/exe/cmdline (Router-Urteil) ----------------------------------
# Rückverfolgung: test_gl39_halter_accessdenied_eigener_benutzer_nur_restart_manager | Halt-Protokoll #4343 issuecomment-7688575678 | „Unlesbare Prozesse jedes Kontos = nur über Restart Manager geprüft (wie fremde), nicht Messfehler; Meldung nennt Zahl“
# Rückverfolgung: test_gl39_halter_accessdenied_fremder_benutzer_nur_genannt | Router-Urteil Runde 1 E1 (b) | „n Prozesse anderer Benutzer nur über Restart Manager geprüft“
class _PsError(Exception):
    pass


class _PsDenied(_PsError):
    pass


class _PsProz:
    def __init__(self, pid, benutzer, verweigert=False, benutzer_lesbar=True):
        self.pid, self._b, self._v, self._bl = pid, benutzer, verweigert, benutzer_lesbar

    def _lesen(self, wert):
        if self._v:
            raise _PsDenied("verweigert")
        return wert

    def cwd(self):
        return self._lesen("C:/anderswo")

    def exe(self):
        return self._lesen("C:/anderswo/x.exe")

    def cmdline(self):
        return self._lesen(["x.exe"])

    def username(self):
        if not self._bl:
            raise _PsDenied("Benutzer")
        return self._b

    def name(self):
        return "x.exe"

    def children(self, recursive=True):
        return []

    def open_files(self):
        return []


def _ps_fake(*prozesse):
    eigen = _PsProz(os.getpid(), "DOM\\hans")
    alle = {p.pid: p for p in (eigen, *prozesse)}
    return SimpleNamespace(Error=_PsError, AccessDenied=_PsDenied, NoSuchProcess=type("NoSuchProcess", (_PsError,), {}),
                           ZombieProcess=type("ZombieProcess", (_PsError,), {}),
                           process_iter=lambda: list(prozesse), Process=lambda pid: alle[pid])


# Umbenannt aus test_gl39_halter_accessdenied_eigener_benutzer_ist_messfehler (Abnahme Mini, Halt-Protokoll #4343 issuecomment-7688575678).
@pytest.mark.parametrize("proz", [_PsProz(7001, "DOM\\hans", verweigert=True),
                                  _PsProz(7002, "DOM\\hans", verweigert=True, benutzer_lesbar=False)],
                         ids=["eigener_benutzer", "benutzer_nicht_lesbar"])
def test_gl39_halter_accessdenied_eigener_benutzer_nur_restart_manager(tmp_path, proz):
    # Begruendung (Router-Entscheid, Halt-Protokoll #4343 issuecomment-7688575678): ersetzt
    # `..._eigener_benutzer_ist_messfehler`. Unlesbare Prozesse jedes Kontos sind kein Messfehler mehr (171
    # geschuetzte eigene Prozesse blockierten jede Rest-Raeumung); nur der Restart Manager prueft sie, die
    # Meldung nennt die Zahl. Faengt: Blockade durch unlesbare eigene Prozesse.
    h = ot.HalterBefund()
    ot.prozess_halter(tmp_path, _ps_fake(proz), {os.getpid()}, h)
    assert h.fehler == [] and h.nicht_lesbar_eigen == 1 and h.nicht_lesbar == 0
    text = ot.halter_text(h)
    assert "Halter nicht bestimmbar" not in text
    assert "kein Halter gefunden" in text and "1 eigene Prozesse ohne Leserecht nur ueber Restart Manager geprueft" in text


def test_gl39_halter_accessdenied_beide_zahlen_in_meldung(tmp_path):
    h = ot.HalterBefund()
    ot.prozess_halter(tmp_path, _ps_fake(_PsProz(7001, "DOM\\hans", verweigert=True),
                                         _PsProz(7003, "NT AUTHORITY\\SYSTEM", verweigert=True)), {os.getpid()}, h)
    assert h.fehler == []
    assert ot.halter_text(h) == ("kein Halter gefunden · 1 eigene und 1 fremde Prozesse ohne Leserecht "
                                 "nur ueber Restart Manager geprueft")


def test_gl39_halter_accessdenied_fremder_benutzer_nur_genannt(tmp_path):
    # Fremde Benutzer/Dienste: kein Fehler, aber nie "kein Halter gefunden" ohne den Zusatz (Router-Urteil E1 b).
    h = ot.HalterBefund()
    ot.prozess_halter(tmp_path, _ps_fake(_PsProz(7003, "NT AUTHORITY\\SYSTEM", verweigert=True)), {os.getpid()}, h)
    assert h.fehler == [] and h.nicht_lesbar == 1
    assert "1 Prozesse anderer Benutzer nur ueber Restart Manager geprueft" in ot.halter_text(h)
    h.treffer = [(5, "p.exe")]
    assert "PID 5 p.exe" in ot.halter_text(h) and "anderer Benutzer" in ot.halter_text(h)


# --- E1d (#4834): Rollenwerte manager/planer/ticket innen, alte Werte an den Einlese-Grenzen ---------------

def _auftrag_auf(tmp_path, monkeypatch, name, rolle):
    """Ein eigener `auf`-Lauf je Rolle; Rueckgabe: Auftrag.md mit dem Wegwerf-Ort durch <B> ersetzt."""
    (tmp_path / name).mkdir()
    w = FakeAuf(tmp_path / name, monkeypatch)
    assert ot.main(["auf", "2700", "--rolle", rolle], naht=w) == 0
    text = (w.basis_dir / "2700" / "Auftrag.md").read_text(encoding="utf-8")
    return text.replace(str(w.basis_dir), "<B>").replace(w.basis_dir.as_posix(), "<B>")


def test_t4_auf_rolle_neu_und_alt_gleiche_bytes(tmp_path, monkeypatch):
    """E1e: Alt-Wert entfernt, Gegentest T4/T12: alt Exit 2, neu schreibt unveraendert."""
    planer = _auftrag_auf(tmp_path, monkeypatch, "a", "planer")
    manager = _auftrag_auf(tmp_path, monkeypatch, "c", "manager")
    for wert in ("mini", "chef"):
        with pytest.raises(SystemExit) as exc:
            _auftrag_auf(tmp_path, monkeypatch, "alt-" + wert, wert)
        assert exc.value.code == 2
        assert not (tmp_path / ("alt-" + wert) / "worktrees" / "2700").exists()
    assert "## Rolle\nPlaner: Du führst dieses Ticket als Delegator" in planer
    assert "## Rolle\nManager: Du führst dein Projekt als Delegator, delegierst nur" in manager
    assert planer != manager


# E1e: Alt-Wert entfernt, Gegentest T1/T4: echte argparse-Grenze, keine Seiteneffekte.
@pytest.mark.parametrize("wert", ["mini", "chef", "xyz", "Mini", "ja"])
@pytest.mark.parametrize("befehl", ["auf", "neustart"])
def test_t5_rolle_unbekannt_exit2_nichts_angelegt(auf_welt, capsys, befehl, wert):
    """T5/B7. Faengt: ein unbekannter Rollenwert wird still durchgelassen; Exit 2 mit der Liste, kein Ordner,
    kein gh-/Orca-Aufruf."""
    with pytest.raises(SystemExit) as exc:
        ot.main([befehl, "2700", "--rolle", wert], naht=auf_welt)
    assert exc.value.code == 2
    err = capsys.readouterr().err
    assert "manager, planer, ticket" in err and "invalid choice" in err
    assert auf_welt.log == [] and auf_welt.calls == [] and auf_welt.effects == []
    assert not (auf_welt.basis_dir / "2700").exists()


@pytest.mark.parametrize("befehl", ["auf", "neustart"])
def test_e1e_t8_hilfe_ohne_alt_zusatz(auf_welt, capsys, befehl):
    """T8: echte CLI-Hilfe nennt nur neue Rollen, kein veralteter Hinweis."""
    with pytest.raises(SystemExit) as exc:
        ot.main([befehl, "--help"], naht=auf_welt)
    assert exc.value.code == 0
    out = capsys.readouterr().out
    assert "{manager,planer,ticket}" in out
    assert "chef" not in out and "mini" not in out
    assert auf_welt.log == [] and auf_welt.calls == [] and auf_welt.effects == []


def test_t6_wechseldatei_alt_gelesen_neu_geschrieben(selbst_welt, monkeypatch):
    """E1e: Alt-Wert entfernt, Gegentest T5/T12: alte Wechsel-Datei fehler, kein Start; neue traegt planer.
    Faengt nicht: einen echten Warte-Prozess (hier Fake-Naht)."""
    w = selbst_welt
    # (a) Schreibteil: `neustart --selbst` aus einer Planer-Sitzung schreibt `planer`.
    w.role = "planer"
    assert ot.main(["neustart", w.nr, "--selbst"], naht=w) == 0
    assert ot.selbst_lesen(w.merker)["rolle"] == "planer"
    w.merker.unlink()
    # (b) Leseteil: eine alte Datei endet laut, ohne Nachfolge.
    rollen = []
    echt = ot.sitzung_launchen
    monkeypatch.setattr(ot, "sitzung_launchen", lambda *a, **k: (rollen.append(k["rolle"]), echt(*a, **k))[1])
    w.role = "mini"                       # selbst_vormerken schreibt den Wert unveraendert in die Datei
    w.folge = [("done", "a")] * 7
    daten = selbst_vormerken(w)
    assert ot.selbst_lesen(w.merker)["rolle"] == "mini"
    w.pid = 202
    assert ot.main(["neustart", w.nr, "--selbst-lauf", str(w.merker), "--zeichen", daten["zeichen"]],
                   naht=w) == 1
    danach = ot.selbst_lesen(w.merker)
    assert danach["zustand"] == "fehler"
    assert "mini" in danach["grund"] and "manager, planer, ticket" in danach["grund"]
    assert rollen == []
    assert not orca_calls(w, "agent", "launch")


def test_t6_wechseldatei_rolle_null_ist_laut(selbst_welt, monkeypatch):
    """T6 (Rand, Nachbesserung Runde 1). Faengt: `"rolle": null` startet still als Ticket-Sitzung statt laut zu
    scheitern. Faengt nicht: eine von Hand zerstoerte Datei anderer Form."""
    w = selbst_welt
    w.role = "planer"
    w.folge = [("done", "a")] * 7
    daten = selbst_vormerken(w)
    pfad = w.merker
    roh = json.loads(pfad.read_text(encoding="utf-8"))
    roh["rolle"] = None
    pfad.write_text(json.dumps(roh), encoding="utf-8")
    starts = []
    monkeypatch.setattr(ot, "sitzung_launchen", lambda *a, **k: starts.append(k) or None)
    w.pid = 202
    ot.main(["neustart", w.nr, "--selbst-lauf", str(pfad), "--zeichen", daten["zeichen"]], naht=w)
    assert starts == []
    assert ot.selbst_lesen(pfad)["zustand"] == "fehler"


WEITER = "ROLLEN-PRUEFUNG-BESTANDEN"


# E1e: Alt-Wert entfernt, Gegentest T16: jeder Delegator-Abbruch nennt den Grund.
@pytest.mark.parametrize("anfang, erlaubt", [("Planer:", True), ("Manager:", True), ("Ticket-Sitzung:", False),
                                            ("Mini:", False), ("Chef:", False)])
@pytest.mark.parametrize("befehl", ["auf", "ruhen", "neustart", "ende"])
def test_t7_delegator_pruefung_neue_werte(tmp_path, monkeypatch, capsys, befehl, anfang, erlaubt):
    """T7. Faengt: ein Vergleich gegen den alten Wert bleibt stehen (dann scheitert der Planer/Manager an der
    eigenen Pruefung). Die Rolle kommt wie im Betrieb aus der Auftrag.md des Aufrufer-Ordners."""
    if befehl == "auf":
        w, argv = FakeAuf(tmp_path, monkeypatch), ["auf", "2700"]
    elif befehl == "neustart":
        w, argv = FakeNeustart(tmp_path, monkeypatch), ["neustart", "2700"]
    elif befehl == "ruhen":
        w, argv = Fake(tmp_path, monkeypatch), ["ruhen", "--ticket", "2118", "--hans-wort", "ja"]
        # Der Fake kennt die Ticket-Kommentare nicht: die Pruefung wird an der ersten Stelle NACH P1 sichtbar.
        for name in ("_ruhe_ticket", "ruhen_ohne_ordner"):
            monkeypatch.setattr(ot, name, lambda *a, **k: (_ for _ in ()).throw(ot.Abbruch(WEITER)))
    else:
        w, argv = Fake(tmp_path, monkeypatch), ["ende", "--alle-pruefen"]      # lesend, laeuft bis rc 0
    (w.caller / "Auftrag.md").write_text("## Rolle\n%s Test\n" % anfang, encoding="utf-8")
    monkeypatch.chdir(w.caller)
    rc = ot.main(argv, naht=w)
    err = capsys.readouterr().err
    if erlaubt:
        # Positiv: auf/neustart/ende laufen durch (rc 0); ruhen erreicht den Schritt nach der Rollen-Pruefung.
        assert (rc == 1 and WEITER in err) if befehl == "ruhen" else rc == 0, err
        assert "nur Manager oder Planer" not in err
    else:
        assert rc == 1 and "nur Manager oder Planer" in err
        if anfang in ("Mini:", "Chef:"):
            assert nachzug._veraltet(w.caller) in err
        else:
            assert "Rollen-Zeile veraltet" not in err


# E1e: Alt-Wert entfernt, Gegentest T6/T12: kein Rueckuebersetzen am Draht.
@pytest.mark.parametrize("rolle, draht", [("planer", "planer"), ("manager", "manager"), ("ticket", "ticket")])
@pytest.mark.parametrize("rechner", ["razer", "mini"])
def test_t10_fern_draht_traegt_alt_wert_fuer_mini_und_planer(fern_3202, rolle, draht, rechner):
    """E1e T6: Ersatz und Terminal-Befehl tragen die neue Rolle. Faengt nicht: echte Klone."""
    w, spur = fern_3202
    for ziel, klon in (("razer", RAZER_KLON_DATEN), ("mini", "D:/ks/Bau_System")):
        assert "--ohne-start --rolle %s" % draht in ot.fern_ersatz("2700", "s", rolle, ziel, klon)
    assert ot.main(["auf", "2700", "--rechner", rechner, "--rolle", rolle], naht=w) == 0
    calls = [json.loads(z) for z in spur.read_text(encoding="utf-8").splitlines()]
    create = next(c for c in calls if c[:2] == ["terminal", "create"])
    assert "'--rolle' '%s'" % draht in create[create.index("--command") + 1]


@pytest.fixture
def welt_5327(auf_welt, monkeypatch):
    """Nur externe Orca-Antworten ersetzt; main, Auswahl und Beleg bleiben echt."""
    w = auf_welt
    w.hosts = {}
    w.host_fehler = {}
    w.shows = {}
    w.set_fehler_pfade = set()
    w.remote_klon = "C:/ks/Bau_System"
    w.fern_erreichbar = False
    original = w.orca
    monkeypatch.setattr(ot, "lade_rechner", lambda: {
        h: {"klon": w.remote_klon} for h in ("hans-mini", "razer")})
    w.starter_eintraege[0]["hostId"] = "local"

    def ordner_anlegen(nr, host=None, parent=None, lineage=None):
        pfad = str(w.basis_dir / str(nr)) if host is None else w.remote_klon + ".worktrees/" + str(nr)
        repo = "repo-1" if host is None else "repo-" + host
        e = {"id": repo + "::" + pfad, "path": pfad, "repoId": repo,
             "hostId": "local", "branch": "refs/heads/ticket/" + str(nr) + "-test"}
        if host is None:
            w.starter_eintraege.append(e)
            # #5444 V-3a-2: derselbe Pfad-/Platten-Beleg wie bei einhaengen.
            Path(pfad).mkdir(parents=True, exist_ok=True)
        else:
            if host not in w.hosts:
                w.hosts[host] = []
            if not any(ot.norm(x["path"]) == ot.norm(w.remote_klon) for x in w.hosts[host]):
                w.hosts[host].append({"id": repo + "::" + w.remote_klon, "path": w.remote_klon,
                                      "repoId": repo, "hostId": "local"})
            w.hosts[host].append(e)
        w.shows[(host, ot.norm(pfad))] = dict(e, parentWorktreeId=parent, crossStoreLineage=lineage)
        return e

    def orca(*args, **kw):
        host = args[args.index("--environment") + 1] if "--environment" in args else None
        if args[:2] == ("repo", "list") and host is not None:
            # #6080: Alt-Testwelt belegt auch die Repo-Zugehoerigkeit im Dach.
            return {"repos": [{"id": "repo-" + host, "path": w.remote_klon,
                               "gitRemoteIdentity": {"canonicalKey": ot.KS_KENNUNG}},
                              {"id": "ks-bau", "path": w.remote_klon,
                               "gitRemoteIdentity": {"canonicalKey": ot.KS_BAU_KENNUNG}}]}
        if args[:2] == ("worktree", "list"):
            if host is None:
                data = original(*args)
                data["hostScope"] = {
                    "omittedHostIds": list(w.hosts), "omittedHostSelectors": [
                        {"hostId": h, "selector": "--environment " + h} for h in w.hosts]}
                return data
            w.log.append(("orca", *args))
            if host in w.host_fehler:
                raise ot.OrcaAusfall(w.host_fehler[host])
            if host not in w.hosts:
                repo = "repo-" + host
                w.hosts[host] = [{"id": repo + "::" + w.remote_klon, "path": w.remote_klon,
                                  "repoId": repo, "hostId": "local"}]
            return {"worktrees": w.hosts[host], "truncated": False,
                    "hostScope": {"omittedHostIds": []}}
        if args[:2] in (("worktree", "show"), ("worktree", "set")):
            selektor = args[args.index("--worktree") + 1]
            if selektor.startswith("id:"):
                kandidaten = [e for e in (w.starter_eintraege if host is None else w.hosts.get(host, []))
                              if e["id"] == selektor[3:]]
                if kandidaten:
                    pfad = kandidaten[0]["path"]
                else:
                    return original(*args)
            else:
                pfad = selektor[5:]
            key = (host, ot.norm(pfad))
            if key not in w.shows:
                if host is not None:
                    kandidaten = [e for e in w.hosts.get(host, []) if ot.norm(e["path"]) == ot.norm(pfad)]
                    if len(kandidaten) == 1:
                        w.log.append(("orca", *args))
                        return {"worktree": dict(kandidaten[0], parentWorktreeId=None)}
                    raise ot.OrcaAusfall("Worktree nicht vorhanden")
                return original(*args)
            w.log.append(("orca", *args))
            if args[1] == "show":
                return {"worktree": dict(w.shows[key])}
            if key in w.set_fehler_pfade:
                raise ot.OrcaAusfall("Set kaputt")
            parent = args[args.index("--parent-worktree") + 1][3:]
            if "--parent-environment" in args:
                w.shows[key].update(parentWorktreeId=None, crossStoreLineage={
                    "parent": {"workspaceKey": "worktree:" + parent, "state": "unknown-environment"}})
            else:
                w.shows[key].update(parentWorktreeId=parent, crossStoreLineage=None)
            return {}
        if args[:2] == ("worktree", "create"):
            data = original(*args)
            p = data["worktree"]["path"]
            w.shows[(None, ot.norm(p))] = {"id": "r::" + str(p), "path": str(p), "repoId": "repo-1",
                                         "parentWorktreeId": w.kind_eltern, "crossStoreLineage": w.kind_lineage}
            return data
        if args[:2] == ("terminal", "create"):
            w.log.append(("orca", *args))
            # #5444 V-3a-2: aktueller Worker legt mit --no-parent an.
            # Alte Klon-Verweise werden in den betreffenden Tests ausdruecklich gesetzt.
            if (host, ot.norm(w.remote_klon + ".worktrees/2700")) not in w.shows:
                ordner_anlegen(2700, host)
            return {"terminal": {"handle": "fern-terminal"}}
        if args[:2] == ("terminal", "read"):
            w.log.append(("orca", *args))
            if w.fern_erreichbar:
                return {"terminal": {"tail": ["KS_AUF_ERREICHBAR " + json.dumps({
                    "ordner": w.remote_klon + ".worktrees/2700", "sitzungen": "Sitzung fern-alt ist erreichbar (working)"}),
                    "KS_AUF_ENDE 1"], "nextCursor": 1, "status": "exited"}}
            return {"terminal": {"tail": ["Ticket-Ordner: " + w.remote_klon + ".worktrees/2700",
                                          "KS_AUF_ENDE 0"], "nextCursor": 1, "status": "exited"}}
        if args[:2] == ("terminal", "close"):
            w.log.append(("orca", *args))
            return {}
        if host is not None and args[:2] in (("agent", "launch"), ("chat", "rename"), ("agent", "list")):
            w.log.append(("orca", *args))
            return {"sessionId": "fern-1", "agents": [{"orcaSessionId": "fern-1", "kind": "chat", "state": "working"}]}
        return original(*args)

    monkeypatch.setattr(w, "orca", orca)
    w.eintrag = ordner_anlegen
    _5442_fern_rollen_antwort(w, monkeypatch)
    return w


# Audit Runde 4: Die Fehler stehen vor den Tests; alle treiben main bis zur CLI-Grenze.
@pytest.mark.parametrize("fall", ["kinder", "neu", "bestand", "ausfall"])
def test_5327_31_feste_sichtgrenze_ist_kein_ausfall(welt_5327, monkeypatch, capsys, fall):
    # Fehler: Mini ohne Host-Selektoren kann weder Kinder nachhaengen noch den Starter waehlen.
    w = welt_5327
    if fall in ("kinder", "ausfall"):
        kinder_5327(w, 5264)
        w.eintrag(5264)
        w.kind_lineage = {"parent": {"workspaceKey": "worktree:haupt::D:/worktrees/867"}}
    else:
        w.github_parent = {"number": 3330}
        if fall == "bestand":
            p = w.basis_dir / "2700"
            p.mkdir(parents=True)
            (p / "Auftrag.md").write_text("# Auftrag\n", encoding="utf-8")
            w.ziele = [(p, "ticket/2700-test")]
            w.kind_eltern = None
    if fall == "ausfall":
        w.hosts["razer"] = []
        w.host_fehler["razer"] = "remote_runtime_unavailable"
    original = w.orca
    def orca(*args, **kw):
        data = original(*args, **kw)
        if args == ("worktree", "list"):
            data["hostScope"]["omittedHostIds"].append("haupt-pc")
            data["hostScope"]["omittedHostSelectors"].append({"hostId": "haupt-pc", "selector": None})
        return data
    monkeypatch.setattr(w, "orca", orca)
    assert ot.main(["auf", "2700"], naht=w) == 0
    out = capsys.readouterr().out
    if fall == "ausfall":
        assert not sets_5327(w) and "Vorfahren-Kette unbekannt" in out
    elif fall in ("neu", "bestand"):
        # #5444 V-3a-2: feste Sichtgrenze ist fehlt, nie Starter-Ersatz.
        assert not sets_5327(w) and w.kind_eltern is None
        if fall == "neu":
            assert "--no-parent" in orca_calls(w, "worktree", "create")[0]
        assert "WARNUNG:" in out and "haupt-pc" in out and "feste Sichtgrenze" in out
        assert "python scripts/orca_ticket.py einhaengen 2700" in out
    else:
        assert len(sets_5327(w)) == 1
        assert "Vorfahren-Kette unbekannt" not in out


@pytest.mark.parametrize("fall", ["show", "pid", "lineage", "parent", "key", "nach-set"])
def test_5327_32_handgriff_braucht_gelesenen_bestand(welt_5327, monkeypatch, capsys, fall):
    # Fehler: ein ungelesener oder unlesbarer Bestand bekommt einen blinden Set-Handgriff.
    w = welt_5327
    kinder_5327(w, 5188)
    kind = w.eintrag(5188)
    wt = w.shows[(None, ot.norm(kind["path"]))]
    if fall == "pid":
        wt["parentWorktreeId"] = 17
    elif fall == "lineage":
        wt["crossStoreLineage"] = 17
    elif fall == "parent":
        wt["crossStoreLineage"] = {"parent": 17}
    elif fall == "key":
        wt["crossStoreLineage"] = {"parent": {"workspaceKey": 17}}
    original = w.orca
    def orca(*args, **kw):
        if args[:2] == ("worktree", "show") and args[args.index("--worktree") + 1] == "path:" + kind["path"]:
            if fall == "show" or (fall == "nach-set" and sets_5327(w)):
                raise ot.OrcaAusfall("Show-Testfehler")
        return original(*args, **kw)
    monkeypatch.setattr(w, "orca", orca)
    assert ot.main(["auf", "2700"], naht=w) == 0
    out = capsys.readouterr().out
    assert "Kind nicht eingehaengt" in out
    if fall == "nach-set":
        assert len(sets_5327(w)) == 1 and "Handgriff:" in out
    else:
        assert not sets_5327(w) and "Handgriff:" not in out


@pytest.mark.parametrize("fall", ["marker-neu", "marker-bestand", "alt-ausfall", "neu-ausfall", "alt-lesbar"])
def test_5327_33_fern_lauf_belegt_neuanlage(welt_5327, monkeypatch, capsys, fall):
    # Fehler: Vorab-Liste ersetzt die Entscheidung des Fern-Laufs; Ausfall-Snapshot bleibt leer.
    w = welt_5327
    w.parent_fehler = "gh Testfehler"
    if fall == "marker-neu":
        w.eintrag(2700, "hans-mini")  # Vorab-Liste kann gegenueber dem Fern-Lauf veraltet sein.
    original = w.orca
    listen = []
    def orca(*args, **kw):
        if args[:2] == ("worktree", "list") and "--environment" in args:
            listen.append(args)
            if fall in ("alt-ausfall", "neu-ausfall") and len(listen) == 1:
                raise ot.OrcaAusfall("Vorab-Liste Testausfall")
        data = original(*args, **kw)
        if args[:2] == ("terminal", "read") and fall.startswith(("marker-", "neu-")):
            data["terminal"]["tail"].insert(0, "KS_AUF_ORDNER " + json.dumps({"angelegt": fall != "marker-bestand"}))
        return data
    monkeypatch.setattr(w, "orca", orca)
    assert ot.main(["auf", "2700", "--rechner", "hans-mini"], naht=w) == 0
    out = capsys.readouterr().out
    # #5444 V-3a-2: Ziel-Liste nach erfolgreicher Fern-Anlage einmal erneuern;
    # getrennt von den weiter genau zwei GitHub-Eltern-Lesungen.
    assert len(listen) == (2 if fall in ("alt-ausfall", "neu-ausfall") else 1)
    assert len(parent_aufrufe_5165(w)) == 2
    assert not sets_5327(w) and "gh Testfehler" in out
    stand = "Eintrag unveraendert" if fall in ("marker-bestand", "alt-ausfall") else "ohne Eltern-Eintrag"
    assert stand in out and "python scripts/orca_ticket.py einhaengen 2700" in out


def test_5327_33_worker_meldet_ordner_herkunft(welt_5327, monkeypatch, capsys):
    # Fehler: --ohne-start meldet nicht maschinenlesbar, ob dieser Lauf angelegt hat.
    w = welt_5327
    original = w.git
    def git(*args, **kw):
        if args == ("rev-parse", "--show-toplevel"):
            return SimpleNamespace(stdout=str(w.caller))
        return original(*args, **kw)
    monkeypatch.setattr(w, "git", git)
    argv = ["auf", "2700", "--starter", "orca_session_id:fern", "--ohne-start"]
    for angelegt in (True, False):
        assert ot.main(argv, naht=w) == 0
        zeilen = capsys.readouterr().out.splitlines()
        marker = [z for z in zeilen if z.startswith("KS_AUF_ORDNER ")]
        assert len(marker) == 1
        assert json.loads(marker[0][len("KS_AUF_ORDNER "):]) == {"angelegt": angelegt}
        assert zeilen[-1].startswith("Ticket-Ordner: ")


@pytest.mark.parametrize("fall", ["leer", "vorfahr", "mehrdeutig"])
def test_5327_34_kein_klon_ist_kein_ausfall(welt_5327, monkeypatch, capsys, fall):
    # Fehler: eine lesbare Repo-Liste ohne KS-Klon wird als Rechnerausfall behandelt.
    w = welt_5327
    w.hosts["razer"] = []
    monkeypatch.setattr(ot, "lade_rechner", lambda: {})
    if fall == "vorfahr":
        kinder_5327(w, 5188)
        w.eintrag(5188)
        alt = {"id": "fremd::X:/vorfahr", "path": "X:/vorfahr", "hostId": "local"}
        w.hosts["razer"].append(alt)
        w.shows[("razer", ot.norm(alt["path"]))] = dict(alt, parentWorktreeId=None)
        w.kind_lineage = {"parent": {"workspaceKey": "worktree:" + alt["id"]}}
    else:
        w.github_parent = {"number": 3330}
        p = w.basis_dir / "2700"
        p.mkdir(parents=True)
        (p / "Auftrag.md").write_text("# Auftrag\n", encoding="utf-8")
        w.ziele = [(p, "ticket/2700-test")]
        w.kind_eltern = None
    original = w.orca
    def orca(*args, **kw):
        if args[:2] == ("repo", "list") and "--environment" in args:
            return {"repos": [] if fall != "mehrdeutig" else [
                {"path": p, "gitRemoteIdentity": {"canonicalKey": ot.KS_KENNUNG}}
                for p in ("C:/klon1", "C:/klon2")]}
        return original(*args, **kw)
    monkeypatch.setattr(w, "orca", orca)
    assert ot.main(["auf", "2700"], naht=w) == 0
    out = capsys.readouterr().out
    # #5444 V-3a-2: ohne Eltern-Ordner kein Starter; Mehrdeutigkeit genau einmal erneut lesen.
    if fall == "mehrdeutig":
        assert not sets_5327(w) and "nicht einsehbar (razer:" in out
    elif fall == "leer":
        assert not sets_5327(w) and "Eltern-Ordner fehlt" in out
        assert "nicht einsehbar" not in out
    else:
        assert len(sets_5327(w)) == 1
        assert "nicht einsehbar" not in out and "Vorfahren-Kette unbekannt" not in out
        assert any("id:fremd::X:/vorfahr" in c for c in orca_calls(w, "worktree", "show"))
    assert len([c for c in orca_calls(w, "worktree", "list") if "--environment" in c]) == (2 if fall == "mehrdeutig" else 1)


@pytest.mark.parametrize("bestand", [False, True])
def test_5327_35_unbekannte_repo_id_keine_fernen_eltern(welt_5327, monkeypatch, capsys, bestand):
    # Fehler: ein Fern-Treffer wird gewaehlt, obwohl lokale Eltern nicht ausgeschlossen sind.
    w = welt_5327
    w.github_parent = {"number": 3330}
    w.eintrag(3330, "hans-mini")
    if bestand:
        w.eintrag(2700, "hans-mini")
    def repo_id(*a, **kw):
        assert not kw.get("anlegen")
        raise ot.Abbruch("Repo-Testfehler")
    monkeypatch.setattr(w, "repo_id", repo_id)
    assert ot.main(["auf", "2700", "--rechner", "hans-mini"], naht=w) == 0
    out = capsys.readouterr().out
    # #5444 V-3a-2: die Eltern-Suche braucht keine lokale Repo-Id mehr.
    assert "Repo-Testfehler" not in out
    assert len(sets_5327(w)) == 1
    assert sets_5327(w)[0][sets_5327(w)[0].index("--parent-worktree") + 1] == "id:repo-hans-mini::" + w.remote_klon + ".worktrees/3330"


@pytest.mark.parametrize("fall", ["set", "beleg-fehlt", "beleg-ausfall", "beleg-doch", "fremd"])
def test_5327_36_neuanlage_behaelt_eltern_bei_fern_fehler(welt_5327, monkeypatch, capsys, fall):
    # Fehler: create --no-parent hinterlaesst nach fehlgeschlagenem Fern-Set einen Waisen.
    w = welt_5327
    w.github_parent = {"number": 3330}
    eltern = w.eintrag(3330, "hans-mini")
    original = w.orca
    gelesen = 0
    def orca(*args, **kw):
        nonlocal gelesen
        if args[:2] == ("worktree", "set") and "--parent-environment" in args:
            if fall == "set":
                w.log.append(("orca", *args))
                raise ot.OrcaAusfall("Fern-Set Testfehler")
            data = original(*args, **kw)
            wt = w.shows[(None, ot.norm(w.basis_dir / "2700"))]
            if fall == "beleg-fehlt":
                wt.update(parentWorktreeId=None, crossStoreLineage=None)
            elif fall == "fremd":
                wt.update(parentWorktreeId="fremd::X:/bestand", crossStoreLineage=None)
            return data
        if args[:2] == ("worktree", "show") and "path:" + str(w.basis_dir / "2700") in args:
            gelesen += 1
            if gelesen == 2 and fall in ("beleg-ausfall", "beleg-doch"):
                if fall == "beleg-ausfall":
                    w.shows[(None, ot.norm(w.basis_dir / "2700"))].update(parentWorktreeId=None, crossStoreLineage=None)
                raise ot.OrcaAusfall("Beleg-Testfehler")
        return original(*args, **kw)
    monkeypatch.setattr(w, "orca", orca)
    assert ot.main(["auf", "2700"], naht=w) == 0
    out = capsys.readouterr().out
    wt = w.shows[(None, ot.norm(w.basis_dir / "2700"))]
    assert "--no-parent" in orca_calls(w, "worktree", "create")[0]
    assert "Handgriff:" in out and "--parent-environment hans-mini" in out
    assert "id:" + eltern["id"] in out
    if fall in ("beleg-doch", "fremd"):
        assert len(sets_5327(w)) == 1
        if fall == "beleg-doch":
            assert wt["crossStoreLineage"]["parent"]["workspaceKey"] == "worktree:" + eltern["id"]
        else:
            assert wt["parentWorktreeId"] == "fremd::X:/bestand"
    else:
        # #5444 V-3a-2: gescheitertes Set bleibt ohne Eltern, niemals Starter-Ersatz.
        assert len(sets_5327(w)) == 1
        assert wt["parentWorktreeId"] is None and wt["crossStoreLineage"] is None
        assert "Starter als Ersatz" not in out
        assert "python scripts/orca_ticket.py einhaengen 2700" in out


@pytest.mark.parametrize("fall", ["eltern", "kinder"])
def test_5327_37_geloeschte_fern_ordner_zaehlen_nicht(welt_5327, capsys, fall):
    # Fehler: ein prunable-Eintrag wird als Eltern bzw. vorhandenes Kind ausgewaehlt.
    w = welt_5327
    nr = 3330 if fall == "eltern" else 5188
    e = w.eintrag(nr, "hans-mini")
    e["prunable"] = True
    if fall == "eltern":
        w.github_parent = {"number": nr}
    else:
        kinder_5327(w, nr)
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert not sets_5327(w)
    out = capsys.readouterr().out
    if fall == "eltern":
        # #5444 V-3a-2: prunable ist kein Eltern-Beleg, lauter fehlender Ordner.
        assert "--no-parent" in orca_calls(w, "worktree", "create")[0]
        assert "WARNUNG:" in out and "Eltern-Ticket #3330" in out
        assert "python scripts/orca_ticket.py einhaengen 2700" in out
    else:
        assert "WARNUNG" not in out


# Audit Runde 3: Fehler vor dem Fix jeweils im Kommentar, main bleibt der echte Einstieg.
@pytest.mark.parametrize("grund", ["kreis", "repo", "unbekannt", "set", "fremd"])
def test_5327_25_handgriff_nur_bei_reparierbarem_set(welt_5327, capsys, grund):
    # Fehler: der Handgriff bietet auch einen Kreis oder eine verbotene Repo-Kante an.
    w = welt_5327
    kinder_5327(w, 5188)
    kind = w.eintrag(5188)
    if grund == "kreis":
        w.kind_lineage = {"parent": {"workspaceKey": "worktree:" + kind["id"]}}
    elif grund == "repo":
        w.shows[(None, ot.norm(kind["path"]))]["repoId"] = "anderes-repo"
    elif grund == "unbekannt":
        w.kind_lineage = {"parent": {"workspaceKey": "worktree:weg::X:/fehlt"}}
    elif grund == "set":
        w.set_fehler_pfade.add((None, ot.norm(kind["path"])))
    else:
        w.shows[(None, ot.norm(kind["path"]))]["parentWorktreeId"] = "fremd::X:/alt"
    assert ot.main(["auf", "2700"], naht=w) == 0
    out = capsys.readouterr().out
    # #5444 V-3a-2: Repo-uebergreifende Eltern sind in Orca erlaubt.
    if grund == "repo":
        assert len(sets_5327(w)) == 1
        assert "Kind nicht eingehaengt" not in out
        assert w.shows[(None, ot.norm(kind["path"]))]["parentWorktreeId"] == "r::" + str(w.basis_dir / "2700")
    elif grund in ("kreis", "unbekannt"):
        assert "Kind nicht eingehaengt" in out
        assert "Handgriff:" not in out
        assert not sets_5327(w)
    else:
        assert "Handgriff: orca worktree set" in out
        if grund == "fremd":
            assert "vor dem Handgriff Bestand pruefen" in out
            assert not sets_5327(w)


@pytest.mark.parametrize("fern", [False, True])
def test_5327_26_starter_darf_repo_grenze_queren(welt_5327, capsys, fern):
    # Fehler: der Repo-Schutz fuer GitHub-Eltern verbietet auch den historischen Starter.
    w = welt_5327
    w.shows[(None, ot.norm(w.starter_eintraege[0]["path"]))] = dict(
        w.starter_eintraege[0], parentWorktreeId=None, repoId="planer-repo")
    if fern:
        # Rechneruebergreifende Starter-Kante bleibt ebenfalls erlaubt.
        w.eintrag(2700, "hans-mini")
    else:
        p = w.basis_dir / "2700"
        p.mkdir(parents=True)
        (p / "Auftrag.md").write_text("# Auftrag\n", encoding="utf-8")
        w.ziele = [(p, "ticket/2700-test")]
        w.kind_eltern = None
    assert ot.main(["auf", "2700"] + (["--rechner", "hans-mini"] if fern else []), naht=w) == 0
    assert sets_5327(w)[0][sets_5327(w)[0].index("--parent-worktree") + 1] == "id:" + w.starter_wt
    assert "verschiedene repoId" not in capsys.readouterr().out


@pytest.mark.parametrize("key", [None, "", "fehlend", 17])
def test_5327_27_leere_lineage_ist_keine_kante(welt_5327, capsys, key):
    # Fehler: null/fehlend wird unlesbar, leerer Text zum fremden Verweis oder Vorfahr.
    w = welt_5327
    kinder_5327(w, 5188)
    parent = {} if key == "fehlend" else {"workspaceKey": key}
    w.kind_lineage = {"parent": parent}
    kind = w.eintrag(5188, lineage={"parent": dict(parent)})
    assert ot.main(["auf", "2700"], naht=w) == 0
    out = capsys.readouterr().out
    if key == 17:
        assert not sets_5327(w)
        assert "unlesbar" in out
    else:
        assert len(sets_5327(w)) == 1
        assert w.shows[(None, ot.norm(kind["path"]))]["parentWorktreeId"]
        assert "WARNUNG" not in out


@pytest.mark.parametrize("bestand", [False, True])
def test_5327_28_neuer_fern_ordner_trotz_repo_fehler(welt_5327, monkeypatch, capsys, bestand):
    # Fehler: bei neuem Ordner widersprechen sich Starter-Ersatz und 'nichts gesetzt'.
    w = welt_5327
    w.github_parent = {"number": 3330}
    if bestand:
        w.eintrag(2700, "hans-mini")
    def repo_id(*a, **kw):
        assert not kw.get("anlegen")
        raise ot.Abbruch("Repo-Testfehler")
    monkeypatch.setattr(w, "repo_id", repo_id)
    assert ot.main(["auf", "2700", "--rechner", "hans-mini"], naht=w) == 0
    out = capsys.readouterr().out
    # #5444 V-3a-2: kein Repo-Nachschlag und kein Starter bei fehlenden Eltern.
    assert out.count("WARNUNG:") == 1 and "Repo-Testfehler" not in out
    assert not sets_5327(w) and "Eltern-Ticket #3330" in out
    assert "python scripts/orca_ticket.py einhaengen 2700" in out
    assert ("Eintrag unveraendert" if bestand else "ohne Eltern-Eintrag") in out


@pytest.mark.parametrize("fern", [False, True])
@pytest.mark.parametrize("bestand", [False, True])
def test_5327_29_nur_bestand_braucht_vorfahren(welt_5327, capsys, fern, bestand):
    # Fehler: ein neuer kinderloser Ordner scheitert an ausgeschalteten Vorfahren der Eltern.
    w = welt_5327
    w.github_parent = {"number": 3330}
    eltern_host = None if fern else "hans-mini"
    e = w.eintrag(3330, eltern_host, lineage={"parent": {
        "workspaceKey": "worktree:repo-razer::C:/ks/Bau_System.worktrees/7"}})
    w.hosts["razer"] = []
    w.host_fehler["razer"] = "remote_runtime_unavailable"
    if bestand:
        if fern:
            w.eintrag(2700, "hans-mini")
        else:
            p = w.basis_dir / "2700"
            p.mkdir(parents=True)
            (p / "Auftrag.md").write_text("# Auftrag\n", encoding="utf-8")
            w.ziele = [(p, "ticket/2700-test")]
            w.kind_eltern = None
    assert ot.main(["auf", "2700"] + (["--rechner", "hans-mini"] if fern else []), naht=w) == 0
    out = capsys.readouterr().out
    if bestand:
        assert not sets_5327(w) and "Vorfahren-Kette unbekannt" in out
    else:
        assert sets_5327(w)[0][sets_5327(w)[0].index("--parent-worktree") + 1] == "id:" + e["id"]
        assert "Vorfahren-Kette unbekannt" not in out


def test_5327_30_fern_listen_nutzen_gemessene_zeitgrenze(welt_5327, monkeypatch, capsys):
    # Fehler: die Fern-Liste hat keine Zeitgrenze, ein angenommener Aufruf kann ewig haengen.
    w = welt_5327
    w.github_parent = {"number": 3330}
    w.hosts["razer"] = []
    original = w.orca
    zeiten = []
    def orca(*args, **kw):
        if args[:2] == ("worktree", "list") and "--environment" in args:
            zeiten.append(kw.get("zeit"))
            assert kw.get("zeit") == ot.MARKEN_FREMD_ZEIT_S == 20
            raise ot.OrcaAusfall("Zeitgrenze 20 s: keine Antwort")
        assert "zeit" not in kw  # Lokal bleibt die bisherige Grenze unveraendert.
        return original(*args)
    monkeypatch.setattr(w, "orca", orca)
    assert ot.main(["auf", "2700"], naht=w) == 0
    # #5444 V-3a-2: genau ein zweiter Versuch, derselbe unveraenderte Zeitwert.
    assert zeiten == [20, 20]
    out = capsys.readouterr().out
    assert "nicht einsehbar (razer:" in out and "Zeitgrenze 20 s" in out
    assert "--no-parent" in orca_calls(w, "worktree", "create")[0]
    assert w.kind_eltern is None


def kinder_5327(w, *nummern):
    w.sub_issues = {"nodes": [{"number": n, "state": "OPEN", "url": w.issue["url"].rsplit("/", 1)[0] + "/" + str(n)}
                             for n in nummern], "totalCount": len(nummern)}


def sets_5327(w):
    return orca_calls(w, "worktree", "set")


def test_5327_1_fern_planer_lokale_kinder(welt_5327, capsys):
    # Fehler vor Bau: Fern-auf liest keine Unter-Tickets, lokale Kinder bleiben elternlos.
    w = welt_5327
    kinder_5327(w, 5188, 5189)
    for n in (5188, 5189):
        w.eintrag(n)
    assert ot.main(["auf", "2700", "--rechner", "hans-mini"], naht=w) == 0
    kinder = [s for s in sets_5327(w) if "--environment" not in s]
    assert len(kinder) == 2
    assert all(s[s.index("--parent-environment") + 1] == "hans-mini" for s in kinder)
    assert all(w.shows[(None, ot.norm(w.basis_dir / str(n)))]["crossStoreLineage"]["parent"]["workspaceKey"]
               == "worktree:repo-hans-mini::C:/ks/Bau_System.worktrees/2700" for n in (5188, 5189))
    assert "Kinder eingehaengt: #5188, #5189" in capsys.readouterr().out


def test_5327_2_lokaler_planer_kinder_auf_zwei_rechnern(welt_5327):
    # Fehler vor Bau: lokales auf repariert weder lokale noch ferne Kinder.
    w = welt_5327
    kinder_5327(w, 5188, 5189)
    a, b = w.eintrag(5188), w.eintrag(5189, "hans-mini")
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert len(sets_5327(w)) == 2
    lokal = next(s for s in sets_5327(w) if "--environment" not in s)
    fern = next(s for s in sets_5327(w) if "--environment" in s)
    assert "--parent-environment" not in lokal
    assert fern[fern.index("--parent-environment") + 1] == "local"
    assert w.shows[(None, ot.norm(a["path"]))]["parentWorktreeId"] == "r::" + str(w.basis_dir / "2700")
    assert w.shows[("hans-mini", ot.norm(b["path"]))]["crossStoreLineage"]


def test_5327_3_fremde_verweise_bleiben(welt_5327, capsys):
    w = welt_5327
    kinder_5327(w, 5188, 5189)
    w.eintrag(5188, parent="fremd::eins")
    w.eintrag(5189, lineage={"parent": {"workspaceKey": "worktree:fremd::zwei"}})
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert not sets_5327(w)
    out = capsys.readouterr().out
    assert "anderer Verweis unveraendert: #5188, #5189" in out


@pytest.mark.parametrize("mit_kind", [False, True])
def test_5327_4_richtig_oder_keine_kinder(welt_5327, mit_kind, capsys):
    w = welt_5327
    w.hosts["hans-mini"] = []
    if mit_kind:
        kinder_5327(w, 5188)
        w.eintrag(5188, parent="r::" + str(w.basis_dir / "2700"))
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert not sets_5327(w)
    fern_listen = [c for c in orca_calls(w, "worktree", "list") if "--environment" in c]
    assert len(fern_listen) == int(mit_kind)
    if mit_kind:
        assert "schon richtig: 1" in capsys.readouterr().out


@pytest.mark.parametrize("fehler", ["gh", "rechner", "set", "teilmenge"])
def test_5327_5_fehler_warnen_start_bleibt_erfolgreich(welt_5327, fehler, capsys):
    w = welt_5327
    kinder_5327(w, 5188, 5189)
    w.eintrag(5188)
    w.eintrag(5189)
    if fehler == "gh":
        w.sub_fehler = "gh Unter-Tickets kaputt"
    elif fehler == "rechner":
        w.hosts["razer"] = []
        w.host_fehler["razer"] = "offline"
        kinder_5327(w, 5188, 5190)
    elif fehler == "set":
        w.set_fehler_pfade.add((None, ot.norm(w.basis_dir / "5188")))
    else:
        w.sub_issues["totalCount"] = 3
    assert ot.main(["auf", "2700"], naht=w) == 0
    out = capsys.readouterr().out
    assert "WARNUNG" in out and "Sitzung gestartet" in out
    if fehler == "set":
        assert "Set kaputt" in out and "Handgriff:" in out
        assert w.shows[(None, ot.norm(w.basis_dir / "5189"))]["parentWorktreeId"]
    if fehler == "rechner":
        assert "nicht einsehbar (razer:" in out
        assert w.shows[(None, ot.norm(w.basis_dir / "5188"))]["parentWorktreeId"]
    if fehler == "teilmenge":
        assert "2" in out and "3" in out and "unvollstaendig" in out


def test_5327_6_kind_findet_ferne_eltern(welt_5327):
    # Fehler vor Bau: create nimmt Starter statt belegter ferner GitHub-Eltern.
    w = welt_5327
    w.github_parent = {"number": 3330}
    e = w.eintrag(3330, "hans-mini")
    # Derselbe Fern-Snapshot dient der Eltern-Suche und dem spaeteren Nachhaengen.
    kinder_5327(w, 5188)
    w.eintrag(5188, "hans-mini")
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert "--no-parent" in orca_calls(w, "worktree", "create")[0]
    s = sets_5327(w)[0]
    assert s[s.index("--parent-worktree") + 1] == "id:" + e["id"]
    assert s[s.index("--parent-environment") + 1] == "hans-mini"
    assert "Starter-Ticket: #872" in (w.basis_dir / "2700" / "Auftrag.md").read_text(encoding="utf-8")
    assert len([c for c in orca_calls(w, "worktree", "list") if "--environment" in c]) == 1
    assert w.shows[("hans-mini", ot.norm(w.remote_klon + ".worktrees/5188"))]["crossStoreLineage"]["parent"]["workspaceKey"] == "worktree:r::" + str(w.basis_dir / "2700")


def test_5327_7_lokale_eltern_keine_fern_abfrage(welt_5327):
    w = welt_5327
    e = eltern_5165(w)
    w.hosts["razer"] = []
    w.host_fehler["razer"] = "offline"
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert create_eltern_5165(w) == "id:" + e["id"]
    assert not [c for c in orca_calls(w, "worktree", "list") if "--environment" in c]


@pytest.mark.parametrize("bestand", [False, True])
@pytest.mark.parametrize("grund", ["offline", "doppelt", "gekuerzt", "selektor-fehlt"])
def test_5327_8_unbestimmte_eltern_warnen(welt_5327, monkeypatch, capsys, bestand, grund):
    w = welt_5327
    w.github_parent = {"number": 3330}
    w.hosts["hans-mini"] = []
    if grund == "offline":
        w.host_fehler["hans-mini"] = "offline"
    elif grund == "doppelt":
        w.eintrag(3330, "hans-mini")
        w.eintrag(3330, "razer")  # Gleiche Pfade, getrennte Rechner und Repo-Ids.
    else:
        original = w.orca
        def orca(*args, **kw):
            data = original(*args, **kw)
            if args[:2] == ("worktree", "list"):
                if grund == "gekuerzt" and "--environment" in args:
                    data["truncated"] = True
                if grund == "selektor-fehlt" and "--environment" not in args:
                    data["hostScope"]["omittedHostSelectors"] = []
            return data
        monkeypatch.setattr(w, "orca", orca)
    if bestand:
        ordner = w.basis_dir / "2700"
        ordner.mkdir(parents=True)
        (ordner / "Auftrag.md").write_text("# Voller Auftrag\n", encoding="utf-8")
        w.ziele = [(ordner, "ticket/2700-test")]
        w.kind_eltern = None
    assert ot.main(["auf", "2700"], naht=w) == 0
    out = capsys.readouterr().out
    # #5444 V-3a-2: kein Starter bei unbelegten Eltern, auch bei fester Sichtgrenze.
    assert "WARNUNG:" in out and "Eltern-Ticket #3330" in out
    assert "python scripts/orca_ticket.py einhaengen 2700" in out
    assert not sets_5327(w) and w.kind_eltern is None
    if not bestand:
        assert "--no-parent" in orca_calls(w, "worktree", "create")[0]
    assert ("Eintrag unveraendert" if bestand else "ohne Eltern-Eintrag") in out
    if grund == "selektor-fehlt":
        assert "feste Sichtgrenze" in out and len(parent_aufrufe_5165(w)) == 1
    else:
        assert len(parent_aufrufe_5165(w)) == 2
        assert "Handgriff:" not in out and "fremder Eltern-Verweis" not in out


def test_5327_9_fern_github_eltern_statt_starter(welt_5327):
    # Fehler vor Bau: fern_starten verwechselt Starter #872 mit GitHub-Eltern #3330.
    w = welt_5327
    e = eltern_5165(w)
    assert ot.main(["auf", "2700", "--rechner", "hans-mini"], naht=w) == 0
    s = sets_5327(w)[0]
    assert s[s.index("--parent-worktree") + 1] == "id:" + e["id"]
    create = orca_calls(w, "terminal", "create")[0]
    assert "'--starter-ticket' '872'" in create[create.index("--command") + 1]


@pytest.mark.parametrize("starter_fehlt", [False, True])
def test_5327_10_eltern_auf_zielrechner_platzhalter(welt_5327, starter_fehlt):
    w = welt_5327
    w.github_parent = {"number": 3330}
    e = w.eintrag(3330, "hans-mini")
    if starter_fehlt:
        w.starter_agenten = []
    assert ot.main(["auf", "2700", "--rechner", "hans-mini"], naht=w) == 0
    s = sets_5327(w)[0]
    assert s[s.index("--environment") + 1] == "hans-mini"
    assert "--parent-environment" not in s
    assert w.shows[("hans-mini", ot.norm(w.remote_klon + ".worktrees/2700"))]["parentWorktreeId"] == e["id"]


@pytest.mark.parametrize("verweis", ["lineage", "parent", "fremdes-repo-klon"])
def test_5327_11_fern_fremde_lineage_bleibt(welt_5327, capsys, verweis):
    w = welt_5327
    eltern_5165(w)
    lineage = {"parent": {"workspaceKey": "worktree:fremd::alt"}} if verweis == "lineage" else None
    pid = "fremd::alt" if verweis == "parent" else "fremd::" + w.remote_klon if verweis == "fremdes-repo-klon" else None
    e = w.eintrag(2700, "hans-mini", parent=pid, lineage=lineage)
    assert ot.main(["auf", "2700", "--rechner", "hans-mini"], naht=w) == 0
    assert not sets_5327(w)
    assert w.shows[("hans-mini", ot.norm(e["path"]))]["crossStoreLineage"] == lineage
    assert w.shows[("hans-mini", ot.norm(e["path"]))]["parentWorktreeId"] == pid
    assert "nicht ueberschrieben" in capsys.readouterr().out


@pytest.mark.parametrize("modus", ["lokal", "worker", "fern", "worker-erreichbar"])
def test_5327_12_erreichbar_und_ohne_start(welt_5327, monkeypatch, capsys, modus):
    w = welt_5327
    kinder_5327(w, 5188)
    w.eintrag(5188)
    ordner = w.basis_dir / "2700"
    ordner.mkdir(parents=True)
    (ordner / "Auftrag.md").write_text("# Auftrag\n", encoding="utf-8")
    w.ziele = [(ordner, "ticket/2700-test")]
    worker = modus.startswith("worker")
    if modus == "fern":
        w.fern_erreichbar = True
    if modus in ("lokal", "worker-erreichbar"):
        w.laufende = [{"orcaSessionId": "schon-da", "state": "working"}]
    if worker:
        original = w.git
        monkeypatch.setattr(w, "git", lambda *a, **k: SimpleNamespace(stdout=str(w.caller))
                            if a == ("rev-parse", "--show-toplevel") else original(*a, **k))
    args = ["auf", "2700"]
    if worker:
        args += ["--ohne-start", "--starter", "orca_session_id:mini"]
    if modus == "fern":
        args += ["--rechner", "hans-mini"]
    assert ot.main(args, naht=w) == (1 if modus == "worker-erreichbar" else 0)
    assert bool(sets_5327(w)) == (not worker)
    assert len([c for c in w.calls if c[-1] in ("subIssues", "subIssues,url")]) == int(not worker)
    assert not orca_calls(w, "agent", "launch")
    if modus == "worker-erreichbar":
        zeile = next(z for z in capsys.readouterr().out.splitlines() if z.startswith("KS_AUF_ERREICHBAR "))
        beleg = json.loads(zeile[len("KS_AUF_ERREICHBAR "):])
        assert ot.norm(beleg["ordner"]) == ot.norm(ordner)
        assert "schon-da" in beleg["sitzungen"]
        assert not [c for c in w.log if c[0] in ("auftrag", "starter", "marke", "starter-ticket")]


@pytest.mark.parametrize("doppelt", [False, True])
def test_5327_13_fern_ordner_am_zweig(welt_5327, capsys, doppelt):
    # Fehler: der razer-Pfad mit zusaetzlichem Repo-Verzeichnis wird nicht gefunden.
    w = welt_5327
    w.github_parent = {"number": 3330}
    e = w.eintrag(3330, "razer")
    alt = e["path"]
    e.update(path=w.remote_klon + ".worktrees/Bau_System/3330")
    e["id"] = "repo-razer::" + e["path"]
    w.shows[("razer", ot.norm(e["path"]))] = dict(e, parentWorktreeId=None)
    del w.shows[("razer", ot.norm(alt))]
    if doppelt:
        w.eintrag(3330, "razer")
    assert ot.main(["auf", "2700"], naht=w) == 0
    if doppelt:
        # #5444 V-3a-2: Mehrdeutigkeit bleibt ohne Eltern nach genau einem Retry.
        assert "--no-parent" in orca_calls(w, "worktree", "create")[0]
        assert w.kind_eltern is None and not sets_5327(w)
        assert "mehrere Eltern-Ordner" in capsys.readouterr().out
    else:
        assert "--no-parent" in orca_calls(w, "worktree", "create")[0]
        assert sets_5327(w)[0][sets_5327(w)[0].index("--parent-worktree") + 1] == "id:" + e["id"]


@pytest.mark.parametrize("bestand", [False, True])
@pytest.mark.parametrize("fern", [False, True])
def test_5327_14_ein_treffer_und_offline_mit_hinweis(welt_5327, capsys, bestand, fern):
    # Fachliche Aenderung laut Audit Runde 2: ein ausgeschalteter Zweitrechner blockiert
    # den einzigen belegten Treffer nicht; die bisherige Erwartung wird deshalb ersetzt.
    w = welt_5327
    w.github_parent = {"number": 3330}
    eltern = w.eintrag(3330, "hans-mini")
    w.hosts["razer"] = []
    w.host_fehler["razer"] = "offline"
    if bestand:
        p = w.basis_dir / "2700"
        p.mkdir(parents=True)
        (p / "Auftrag.md").write_text("# Auftrag\n", encoding="utf-8")
        w.ziele = [(p, "ticket/2700-test")]
        w.kind_eltern = None
    args = ["auf", "2700"] + (["--rechner", "hans-mini"] if fern else [])
    assert ot.main(args, naht=w) == 0
    out = capsys.readouterr().out
    assert "nicht einsehbar (razer:" in out
    assert "HINWEIS" in out
    s = sets_5327(w)[0]
    assert s[s.index("--parent-worktree") + 1] == "id:" + eltern["id"]
    if not bestand and not fern:
        assert "--no-parent" in orca_calls(w, "worktree", "create")[0]


@pytest.mark.parametrize("fern", [False, True])
@pytest.mark.parametrize("erreichbar", [False, True])
def test_5327_15_start_sichtbar_vor_kinder_lesung(welt_5327, monkeypatch, capsys, fern, erreichbar):
    # Fehler: Erfolgstext wartet auf die langsame Unter-Ticket-/Host-Lesung.
    w = welt_5327
    w.board_fehler = not fern
    if erreichbar:
        if fern:
            w.fern_erreichbar = True
        else:
            w.laufende = [{"orcaSessionId": "schon-da", "state": "working"}]
    original = w.gh
    gesehen = []
    def gh(*args):
        if args[:2] == ("issue", "view") and "subIssues" in args[-1]:
            out = capsys.readouterr().out
            gesehen.append(out)
            assert ("ist erreichbar" if erreichbar else "Sitzung:") in out if fern else (
                ("ist erreichbar" if erreichbar else "Sitzung gestartet") in out)
            if not fern and not erreichbar:
                assert "WARNUNG" in out and "Board offline" in out
            if fern and not erreichbar:
                assert "Folgeauftrag:" in out
        return original(*args)
    monkeypatch.setattr(w, "gh", gh)
    assert ot.main(["auf", "2700"] + (["--rechner", "hans-mini"] if fern else []), naht=w) == 0
    nachher = capsys.readouterr().out
    assert len(gesehen) == 1
    assert "Ticket-Ordner:" not in nachher and "Sitzung gestartet" not in nachher


def test_5327_16_fremdes_github_repo_ignoriert(welt_5327, capsys):
    # Fehler: Nummern fremder Repos werden als eigene Kinder eingehaengt.
    w = welt_5327
    kinder_5327(w, 5188, 5189)
    w.sub_issues["nodes"][0]["url"] = "https://github.com/fremd/repo/issues/5188"
    w.eintrag(5188)
    w.eintrag(5189)
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert len(sets_5327(w)) == 1
    assert "5189" in str(sets_5327(w)[0]) and "5188" not in capsys.readouterr().out


def test_5327_17_gh_fehler_handgriff_ohne_geratenen_pfad(welt_5327, capsys):
    # Fehler: Fern-Handgriff behauptet einen Pfad und laesst parent-environment weg.
    w = welt_5327
    w.parent_fehler = "gh kaputt"
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=w) == 0
    out = capsys.readouterr().out
    handgriff = next(z for z in out.splitlines() if "gh kaputt" in z)
    assert "path:C:/ks/Bau_System.worktrees/2700" not in handgriff
    # #5444 V-3a-2: fertiger Selbstheil-Befehl statt geratener Orca-Selektoren.
    assert "Eltern-Ticket nicht lesbar: gh kaputt" in handgriff
    assert "python scripts/orca_ticket.py einhaengen 2700" in handgriff
    assert not sets_5327(w) and len(parent_aufrufe_5165(w)) == 2


@pytest.mark.parametrize("art", ["selbst", "lokal", "quer", "vorfahr"])
def test_5327_18_keinen_kreis_erzeugen(welt_5327, monkeypatch, capsys, art):
    # Fehler: der gestartete Ordner wird unter einen eigenen Vorfahren gehaengt.
    w = welt_5327
    kinder_5327(w, 2700 if art == "selbst" else 5188)
    if art != "selbst":
        kind = w.eintrag(5188, "hans-mini" if art == "quer" else None)
        if art == "quer":
            w.kind_lineage = {"parent": {"workspaceKey": "worktree:" + kind["id"]}}
        elif art == "vorfahr":
            mitte = w.eintrag(5189, parent=kind["id"])
            w.kind_eltern = mitte["id"]
        else:
            w.kind_eltern = kind["id"]
        soll_pid, soll_lineage = w.kind_eltern, w.kind_lineage
        original = w.orca
        def orca(*args, **kw):
            data = original(*args, **kw)
            if args[:2] == ("worktree", "show") and args[args.index("--worktree") + 1] in (
                    "path:" + str(w.basis_dir / "2700"), "id:r::" + str(w.basis_dir / "2700")):
                data["worktree"].update(parentWorktreeId=soll_pid, crossStoreLineage=soll_lineage)
            return data
        monkeypatch.setattr(w, "orca", orca)
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert not sets_5327(w)
    assert "Kreis" in capsys.readouterr().out


@pytest.mark.parametrize("fern", [False, True])
def test_5327_19_ks_bau_repo_fuer_lokale_suche(welt_5327, monkeypatch, fern):
    # Fehler: die Fern-Koordination sucht im Papier-Repo statt im gewaehlten ks-bau-Repo.
    w = welt_5327
    monkeypatch.setenv("KS_TICKET_WEG", "ks-bau")
    import ticket_sitzung as ts
    klon = w.basis_dir / "ks-bau" / "_haupt"
    monkeypatch.setattr(ts, "ks_bau_klon", lambda: klon)
    monkeypatch.setattr(w, "repo_id", lambda pfad=None, **kw: "repo-bau" if pfad == klon else "repo-1")
    eltern = w.eintrag(3330)
    eltern["repoId"] = "repo-bau"
    w.github_parent = {"number": 3330}
    kinder_5327(w, 5188)
    kind = w.eintrag(5188)
    kind["repoId"] = "repo-bau"
    # Beide Faelle koordinieren fern, einmal nach Neuanlage, einmal bereits erreichbar.
    # Der Koordinator legt selbst kein Papier an; die Terminal-Prozessgrenze ist gefaekt.
    w.fern_erreichbar = not fern
    # B′7.5a: die ks-bau-Fern-Sperre von B'7.3 (b) ist gefallen; `auf --rechner` laeuft jetzt selbst
    # (Exit 0) und benutzt denselben Koordinator-Weg wie der direkte Aufruf unten — die Repo-Wahl bleibt die Zusicherung.
    assert ot.main(["auf", "2700", "--rechner", "hans-mini"], naht=w) == 0
    # #5444 V-3a-2: lokaler_klon war unbenutzt; Eltern-/Kind-Belege bleiben geprueft.
    ot.fern_starten(w, SimpleNamespace(nr="2700", rechner="hans-mini", rolle=None),
                   os.environ[ot.SESSION_VAR], "ticket")
    if fern:
        assert any(s[s.index("--parent-worktree") + 1] == "id:" + eltern["id"] for s in sets_5327(w))
    assert any("--environment" not in s and "5188" in str(s) for s in sets_5327(w))


@pytest.mark.parametrize("art", ["sub-null", "nodes-null", "selektor"])
def test_5327_20_leere_antwort_und_unlesbarer_selektor(welt_5327, monkeypatch, capsys, art):
    # Fehler: gueltige leere API-Antwort warnt, ein kaputtes shlex-Zitat bricht auf ab.
    w = welt_5327
    if art == "sub-null":
        w.sub_issues = None
    elif art == "nodes-null":
        w.sub_issues = {"nodes": None, "totalCount": 0}
    else:
        w.github_parent = {"number": 3330}
        w.hosts["razer"] = []
        original = w.orca
        def orca(*args, **kw):
            data = original(*args, **kw)
            if args[:2] == ("worktree", "list") and "--environment" not in args:
                data["hostScope"]["omittedHostSelectors"][0]["selector"] = '--environment "razer'
            return data
        monkeypatch.setattr(w, "orca", orca)
    assert ot.main(["auf", "2700"], naht=w) == 0
    out = capsys.readouterr().out
    if art == "selektor":
        # #5444 V-3a-2: kaputter Selektor ist unklar, niemals Starter.
        assert "nicht einsehbar (razer:" in out and "ohne Eltern-Eintrag" in out
        assert "--no-parent" in orca_calls(w, "worktree", "create")[0]
        assert "python scripts/orca_ticket.py einhaengen 2700" in out
    else:
        assert "WARNUNG" not in out and "Kinder" not in out


@pytest.mark.parametrize("fall", ["suche", "repo-gleich", "repo-anders", "platzhalter", "verschachtelt"])
def test_5327_21_ticket_ordner_und_repo_grenze(welt_5327, monkeypatch, capsys, fall):
    # Fehler: Papier im Klon-Repo zaehlt als Ticket, ks-bau-Ticket nicht; gleichrechnerige
    # Repo-Grenzen werden uebergangen und der Klon-Platzhalter aus der Kind-Repo-Id geraten.
    w = welt_5327
    w.github_parent = {"number": 3330}
    eltern = w.eintrag(3330, "hans-mini")
    papier = w.eintrag(3330, "hans-mini")
    papier.update(path=w.remote_klon + ".fremd/kalter-stern/3330")
    papier["id"] = "repo-hans-mini::" + papier["path"]
    eltern["repoId"] = "ks-bau"
    eltern["id"] = "ks-bau::" + eltern["path"]
    if fall == "verschachtelt":
        eltern["path"] = w.remote_klon + ".worktrees/Bau_System/3330"
        eltern["id"] = "ks-bau::" + eltern["path"]
    w.shows[("hans-mini", ot.norm(eltern["path"]))] = dict(eltern, parentWorktreeId=None)
    if fall in ("suche", "verschachtelt"):
        argv = ["auf", "2700"]
    else:
        kind = w.eintrag(2700, "hans-mini")
        if fall != "repo-anders":
            kind["repoId"] = "ks-bau"
            kind["id"] = "ks-bau::" + kind["path"]
        w.shows[("hans-mini", ot.norm(kind["path"]))] = dict(
            kind, parentWorktreeId="repo-hans-mini::" + w.remote_klon if fall == "platzhalter" else None)
        argv = ["auf", "2700", "--rechner", "hans-mini"]
    assert ot.main(argv, naht=w) == 0
    out = capsys.readouterr().out
    # #5444 V-3a-2: auch verschiedene Repos auf demselben Rechner sind erlaubt.
    assert len(sets_5327(w)) == 1 and "nicht eingehaengt" not in out
    s = sets_5327(w)[0]
    assert s[s.index("--parent-worktree") + 1] == "id:" + eltern["id"]
    if fall in ("suche", "verschachtelt"):
        assert s[s.index("--parent-environment") + 1] == "hans-mini"
    else:
        assert "--parent-environment" not in s


@pytest.mark.parametrize("bestand", [False, True])
@pytest.mark.parametrize("lage", ["ein-offline", "kein-klon", "kein-offline", "zwei-offline"])
def test_5327_22_erreichbarer_treffer_trotz_ausgeschaltetem_rechner(welt_5327, monkeypatch, capsys, bestand, lage):
    # Fehler: der uebliche ausgeschaltete razer verhindert einen belegten hans-mini-Eltern.
    w = welt_5327
    w.github_parent = {"number": 3330}
    if lage != "kein-offline":
        eltern = w.eintrag(3330, "hans-mini")
    if lage == "kein-klon":
        w.hosts["razer"] = []  # Lesbare Liste ohne Klon bedeutet kein Treffer.
    else:
        w.hosts["razer"] = []
        w.host_fehler["razer"] = "remote_runtime_unavailable"
    if lage == "zwei-offline":
        w.eintrag(3330, "hans-mini")
    if bestand:
        p = w.basis_dir / "2700"
        p.mkdir(parents=True)
        (p / "Auftrag.md").write_text("# Auftrag\n", encoding="utf-8")
        w.ziele = [(p, "ticket/2700-test")]
        w.kind_eltern = None
    assert ot.main(["auf", "2700"], naht=w) == 0
    out = capsys.readouterr().out
    if lage in ("ein-offline", "kein-klon"):
        assert sets_5327(w)[0][sets_5327(w)[0].index("--parent-worktree") + 1] == "id:" + eltern["id"]
        if lage == "ein-offline":
            assert "HINWEIS" in out and "nicht einsehbar (razer:" in out
        else:
            assert "nicht einsehbar" not in out
    else:
        # #5444 V-3a-2: kein belegter Treffer bzw. mehrere Treffer bleiben ohne Ersatz.
        assert not sets_5327(w) and w.kind_eltern is None
        assert "WARNUNG:" in out and "Eltern-Ticket #3330" in out
        assert "python scripts/orca_ticket.py einhaengen 2700" in out
        if not bestand:
            assert "--no-parent" in orca_calls(w, "worktree", "create")[0]


@pytest.mark.parametrize("weg,kette", [(w, k) for w in ("neu", "nachsetzen", "fern", "kinder")
                                      for k in ("kreis", "fehlt", "quer-offline")] + [("folge", "kreis")])
def test_5327_23_jeder_set_kennt_die_vorfahren(welt_5327, monkeypatch, capsys, weg, kette):
    # Fehler: nach auf 1 aus Ordner 2 darf auf 2 aus Ordner 1 keinen Kreis herstellen;
    # auch eine unbekannte Vorfahren-Kette ist kein Beleg fuer Kreisfreiheit.
    w = welt_5327
    if weg == "folge":
        # Zwei echte main-Laeufe: 2701 startet 2700, danach versucht 2700 den Start von 2701.
        p = w.basis_dir / "2701"
        p.mkdir(parents=True)
        (p / "Auftrag.md").write_text("# Auftrag\n", encoding="utf-8")
        w.ziele = [(p, "ticket/2701-test")]
        w.shows[(None, ot.norm(p))] = {"id": "r::" + str(p), "path": str(p),
                                        "repoId": "repo-1", "parentWorktreeId": None}
        w.github_parent = {"number": 2701}
        assert ot.main(["auf", "2700"], naht=w) == 0
        assert w.shows[(None, ot.norm(w.basis_dir / "2700"))]["parentWorktreeId"] == "r::" + str(p)
        w.issue["number"] = "2701"
        w.github_parent = {"number": 2700}
        capsys.readouterr()
        assert ot.main(["auf", "2701"], naht=w) == 0
        assert not sets_5327(w)
        assert "Kreis" in capsys.readouterr().out
        assert w.shows[(None, ot.norm(p))]["parentWorktreeId"] is None
        return
    eltern_host = "hans-mini" if weg == "neu" else None
    eltern = w.eintrag(3330, eltern_host)
    kind_host = "hans-mini" if weg == "fern" else None
    kind_id = ("repo-hans-mini::" + w.remote_klon + ".worktrees/2700" if kind_host
               else "r::" + str(w.basis_dir / "2700"))
    if kette == "kreis":
        if eltern_host != kind_host:
            pid, lineage = None, {"parent": {"workspaceKey": "worktree:" + kind_id}}
        else:
            pid, lineage = kind_id, None
    elif kette == "fehlt":
        pid, lineage = "weg::X:/nicht-da", None
    else:
        pid, lineage = None, {"parent": {"workspaceKey": "worktree:repo-razer::C:/ks/Bau_System.worktrees/7"}}
        w.hosts["razer"] = []
        w.host_fehler["razer"] = "remote_runtime_unavailable"
    w.shows[(eltern_host, ot.norm(eltern["path"]))].update(parentWorktreeId=pid, crossStoreLineage=lineage)
    if weg == "kinder":
        # Der gestartete Planer 2700 haengt schon unter 5188; Nachhaengen waere ein Kreis.
        kinder_5327(w, 5188)
        k = w.eintrag(5188)
        soll_pid = k["id"] if kette == "kreis" else pid
        soll_lineage = lineage
    else:
        w.github_parent = {"number": 3330}
    if weg == "nachsetzen":
        p = w.basis_dir / "2700"
        p.mkdir(parents=True)
        (p / "Auftrag.md").write_text("# Auftrag\n", encoding="utf-8")
        w.ziele = [(p, "ticket/2700-test")]
        w.kind_eltern = None
    original = w.orca
    def orca(*args, **kw):
        if args[:2] == ("worktree", "show"):
            p = args[args.index("--worktree") + 1][5:]
            if ot.norm(p) == ot.norm("X:/nicht-da") or selektor_id_fehlt(args):
                raise ot.OrcaAusfall("Vorfahr fehlt")
            data = original(*args)
            if weg == "kinder" and (ot.norm(p) == ot.norm(w.basis_dir / "2700") or
                                    args[args.index("--worktree") + 1] == "id:r::" + str(w.basis_dir / "2700")):
                data["worktree"].update(parentWorktreeId=soll_pid, crossStoreLineage=soll_lineage)
            return data
        return original(*args, **kw)
    def selektor_id_fehlt(args):
        return args[args.index("--worktree") + 1] == "id:weg::X:/nicht-da"
    monkeypatch.setattr(w, "orca", orca)
    assert ot.main(["auf", "2700"] + (["--rechner", "hans-mini"] if weg == "fern" else []), naht=w) == 0
    if weg in ("neu", "fern"):
        # Fachliche Aenderung Audit Runde 3: Neuanlagen sind kinderlos; diese kuenstliche
        # Vorfahren-Kante kann real noch nicht bestehen. Nur Bestand braucht die Suche.
        assert len(sets_5327(w)) == 1
        s = sets_5327(w)[0]
        assert s[s.index("--parent-worktree") + 1] == "id:" + eltern["id"]
        assert "Vorfahren-Kette unbekannt" not in capsys.readouterr().out
        return
    assert not sets_5327(w)
    out = capsys.readouterr().out
    assert "Kreis" in out if kette == "kreis" else "Vorfahren-Kette unbekannt" in out
    assert "WARNUNG" in out or "Kreis" in out


@pytest.mark.parametrize("grund", ["gh", "offline", "doppelt", "erreichbar", "repo-fehler"])
def test_5327_24_fern_bestand_nur_belegtes_ziel(welt_5327, monkeypatch, capsys, grund):
    # Fehler: ein vorhandener Fern-Ordner bekommt bei unbestimmtem Ziel den Starter;
    # bereits erreichbare Sitzungen warnen ueber eine gar nicht versuchte Einhaengung.
    w = welt_5327
    kind = w.eintrag(2700, "hans-mini")
    w.github_parent = {"number": 3330}
    if grund in ("gh", "erreichbar"):
        w.parent_fehler = "gh kaputt"
        w.fern_erreichbar = grund == "erreichbar"
    elif grund == "doppelt":
        w.eintrag(3330, "hans-mini")
        w.eintrag(3330, "razer")
    elif grund == "offline":
        w.hosts["razer"] = []
        w.host_fehler["razer"] = "remote_runtime_unavailable"
    else:
        import ticket_sitzung as ts
        monkeypatch.setenv("KS_TICKET_WEG", "ks-bau")
        monkeypatch.setattr(ts, "ks_bau_klon", lambda: w.basis_dir / "ks-bau" / "_haupt")
        def repo_id(*a, **kw):
            assert not kw.get("anlegen"), "Fern-Start darf lokal kein Repo anlegen"
            raise ot.Abbruch("lokale Repo-Id nicht lesbar")
        monkeypatch.setattr(w, "repo_id", repo_id)
    # B′7.5a (`repo-fehler`): die ks-bau-Fern-Sperre von B'7.3 (b) ist gefallen; der Fern-Start laeuft wie bei den
    # uebrigen Gruenden selbst (Exit 0) und zeigt die #5327-Fehlerbehandlung am echten Lauf:
    # Warnung „Lokale Repo-Id nicht lesbar“, kein Set, keine zweite Anlage.
    assert ot.main(["auf", "2700", "--rechner", "hans-mini"], naht=w) == 0
    out = capsys.readouterr().out
    assert not sets_5327(w)
    assert w.shows[("hans-mini", ot.norm(kind["path"]))].get("parentWorktreeId") is None
    if grund == "erreichbar":
        assert "nicht eingehaengt" not in out and "Eltern =" not in out
        assert "gh kaputt" not in out and "ist erreichbar" in out
    else:
        # #5444 V-3a-2: neue einheitliche Warnung; fehlende Repo-Id ist kein Suchargument.
        assert "Eintrag unveraendert" in out and "WARNUNG:" in out
        assert "python scripts/orca_ticket.py einhaengen 2700" in out
        assert orca_calls(w, "agent", "launch")


@pytest.fixture
def welt_5443(welt_5327, monkeypatch, tmp_path):
    """5443 braucht echte oertliche Ordner; die 5327-Welt bleibt unveraendert."""
    w = welt_5327
    assert w.basis_dir.is_relative_to(tmp_path)
    ordner_anlegen_5327 = w.eintrag

    def mit_ordner(nr, host=None, *, repo=None, zweig="standard", **kw):
        e = ordner_anlegen_5327(nr, host, **kw)
        if repo is not None:
            e.update(repoId=repo, id=repo + "::" + e["path"])
        if zweig != "standard":
            e["branch"] = zweig
        w.shows[(host, ot.norm(e["path"]))].update(e)
        if host is None:
            Path(e["path"]).mkdir(parents=True, exist_ok=True)
        return e

    monkeypatch.setattr(w, "eintrag", mit_ordner)
    return w


# #5443 V-3a-1: main bleibt echt, nur GitHub-/Orca-Systemgrenzen sind gefaelscht.
# Schema: kind_einhaengen()/kinder_nachhaengen(), bestehende welt_5327 und
# Orca-Hilfe zu worktree set, Beleg am Ticket #5264.
@pytest.mark.parametrize("kind_host,eltern_host", [
    (None, None), (None, "hans-mini"), ("hans-mini", None)])
# Repo-Vorgabe entfaellt bewusst: belegte Ticket-Ordner entscheiden, nicht der Startweg.
def test_5443_1_haengt_kind_ein(welt_5327, welt_5443, capsys, kind_host, eltern_host):
    # Fehler: Befehl fehlt oder setzt falsches Ziel. Naechster: test_5327_6_kind_findet_ferne_eltern
    # faehrt auf (Anlage), nicht den Handaufruf fuer einen vorhandenen Ordner.
    w = welt_5327
    w.github_parent = {"number": 3330}
    kind = w.eintrag(2700, kind_host)
    eltern = w.eintrag(3330, eltern_host)
    assert ot.main(["einhaengen", "2700"], naht=w) == 0
    # Reihenfolge und Listen-Anzahl sind interne Umsetzung, kein Verhaltensvertrag.
    assert len(parent_aufrufe_5165(w)) == 1
    assert len(sets_5327(w)) == 1
    s = sets_5327(w)[0]
    assert s[s.index("--worktree") + 1] == "path:" + kind["path"]
    assert s[s.index("--parent-worktree") + 1] == "id:" + eltern["id"]
    if kind_host is not None:
        assert s[s.index("--environment") + 1] == kind_host
    else:
        assert "--environment" not in s
    if kind_host != eltern_host:
        assert s[s.index("--parent-environment") + 1] == (eltern_host or "local")
        assert w.shows[(kind_host, ot.norm(kind["path"]))]["crossStoreLineage"]["parent"]["workspaceKey"] == "worktree:" + eltern["id"]
    else:
        assert "--parent-environment" not in s
        assert w.shows[(kind_host, ot.norm(kind["path"]))]["parentWorktreeId"] == eltern["id"]
    out = capsys.readouterr()
    assert len(out.out.splitlines()) == 1 and "2700" in out.out and "3330" in out.out
    assert "eingehaengt" in out.out and not out.err


@pytest.mark.parametrize("verweis", ["parent", "lineage"])
def test_5443_2_schon_richtig_ohne_set(welt_5327, welt_5443, capsys, verweis):
    # Fehler: zweites Set/Exit ungleich 0. Naechster: test_5327_4_richtig_oder_keine_kinder
    # prueft die Kinder-Bilanz beim Start, nicht Exit/Ergebnis des Handaufrufs.
    w = welt_5327
    w.github_parent = {"number": 3330}
    eltern = w.eintrag(3330)
    w.eintrag(2700, parent=eltern["id"] if verweis == "parent" else None,
              lineage={"parent": {"workspaceKey": "worktree:" + eltern["id"]}} if verweis == "lineage" else None)
    assert ot.main(["einhaengen", "2700"], naht=w) == 0
    assert not sets_5327(w)
    out = capsys.readouterr()
    assert len(out.out.splitlines()) == 1 and "schon richtig" in out.out
    assert "2700" in out.out and "3330" in out.out and not out.err


@pytest.mark.parametrize("verweis", ["parent", "lineage"])
def test_5443_3_fremder_eintrag_bleibt(welt_5327, welt_5443, capsys, verweis):
    # Fehler: fremder Eintrag ueberschrieben/Exit 0. Naechster: test_5327_3_fremde_verweise_bleiben
    # laesst auf erfolgreich; der Handaufruf muss dagegen Exit 1 melden.
    w = welt_5327
    w.github_parent = {"number": 3330}
    w.eintrag(3330)
    kind = w.eintrag(2700, parent="fremd::eins" if verweis == "parent" else None,
                     lineage={"parent": {"workspaceKey": "worktree:fremd::eins"}} if verweis == "lineage" else None)
    key = (None, ot.norm(kind["path"]))
    vorher = dict(w.shows[key])
    assert ot.main(["einhaengen", "2700"], naht=w) == 1
    assert not sets_5327(w) and w.shows[key] == vorher
    out = capsys.readouterr()
    assert not out.out and out.err.startswith("ABBRUCH: ")
    assert "fremd" in out.err and "nicht ueberschrieben" in out.err


@pytest.mark.parametrize("fall", [
    "kein-eltern-ticket", "eltern-fehlt", "github", "lokal-unlesbar", "fern-unlesbar",
    "mehrere-eltern", "kind-fehlt", "mehrere-kinder", "kreis", "set",
    "sichtgrenze", "einziger-treffer", "lokaler-vorrang", "kind-fehlt-offline"])
def test_5443_4_laute_ausgaenge_ohne_set(welt_5327, welt_5443, monkeypatch, capsys, fall):
    # Fehler: stiller/erfolgreicher Fehlerausgang oder Set trotz unbelegtem Ziel.
    # Repo-Ablehnung entfaellt bewusst: gemischte Ticket-Repos sind in Orca erlaubt.
    # Naechster: test_5327_8_unbestimmte_eltern_warnen faehrt auf mit Starter-Ersatz;
    # hier sind Exit 1, stderr und gerade KEIN Starter-Text gefordert.
    w = welt_5327
    w.github_parent = {"number": 3330}
    kind = None if fall in ("kind-fehlt", "kind-fehlt-offline") else w.eintrag(2700)
    if fall not in ("eltern-fehlt", "mehrere-eltern", "fern-unlesbar", "sichtgrenze", "einziger-treffer"):
        eltern = w.eintrag(3330)
    if fall == "kein-eltern-ticket":
        w.github_parent = None
    elif fall == "github":
        w.parent_fehler = "gh Testfehler"
    elif fall == "lokal-unlesbar":
        w.orca_liste_gekuerzt = True
        w.eintrag(2700, "hans-mini")  # Fern-Treffer darf lokalen Lesefehler nicht heilen.
    elif fall in ("fern-unlesbar", "einziger-treffer", "kind-fehlt-offline"):
        w.hosts["razer"] = []
        w.host_fehler["razer"] = "offline"
        if fall == "einziger-treffer":
            eltern = w.eintrag(3330, "hans-mini")
    elif fall == "mehrere-eltern":
        a, b = w.eintrag(3330, "hans-mini"), w.eintrag(3330, "razer")
    elif fall == "mehrere-kinder":
        a, b = kind, w.eintrag(2700, "hans-mini")
    elif fall == "kreis":
        w.shows[(None, ot.norm(eltern["path"]))]["parentWorktreeId"] = kind["id"]
    elif fall == "set":
        w.set_fehler_pfade.add((None, ot.norm(kind["path"])))
    elif fall == "sichtgrenze":
        w.hosts["razer"] = []
        original = w.orca
        def orca(*args, **kw):
            data = original(*args, **kw)
            if args[:2] == ("worktree", "list") and "--environment" not in args:
                data["hostScope"]["omittedHostSelectors"] = []
            return data
        monkeypatch.setattr(w, "orca", orca)
    elif fall == "lokaler-vorrang":
        w.eintrag(3330, "hans-mini")
    erfolg = fall in ("einziger-treffer", "lokaler-vorrang")
    assert ot.main(["einhaengen", "2700"], naht=w) == (0 if erfolg else 1)
    out = capsys.readouterr()
    assert len(sets_5327(w)) == (1 if erfolg or fall == "set" else 0)
    if erfolg:
        assert "2700" in out.out and "3330" in out.out
        s = sets_5327(w)[0]
        assert s[s.index("--parent-worktree") + 1] == "id:" + eltern["id"]
        if fall == "einziger-treffer":
            assert "HINWEIS" in out.err and "razer" in out.err
            assert "Quelle:" in out.err and "Konsequenz:" in out.err
        return
    assert not out.out and out.err.startswith("ABBRUCH: ")
    assert "Starter bleibt Eltern" not in out.err and "startende Sitzung" not in out.err
    texte = {"kein-eltern-ticket": "kein Eltern-Ticket", "eltern-fehlt": "3330",
             "github": "Eltern-Ticket nicht lesbar: gh Testfehler", "lokal-unlesbar": "local",
             "fern-unlesbar": "razer", "mehrere-eltern": "mehrere Eltern-Ordner",
             "kind-fehlt": "Kind-Ordner", "mehrere-kinder": "mehrere Kind-Ordner",
             "kreis": "Kreis", "set": "Set kaputt",
             "sichtgrenze": "razer", "kind-fehlt-offline": "razer"}
    assert texte[fall] in out.err
    if fall in ("eltern-fehlt", "sichtgrenze"):
        assert "3330" in out.err and "beim Start" in out.err and "nachgehaengt" in out.err
    if fall in ("mehrere-eltern", "mehrere-kinder"):
        assert a["id"] in out.err and b["id"] in out.err and "hans-mini" in out.err
        assert ("razer" if fall == "mehrere-eltern" else "local") in out.err


@pytest.mark.parametrize("fehler", ["github", "orca"])
def test_5443_5_zweiter_aufruf_nach_lesefehler(welt_5327, welt_5443, capsys, fehler):
    # Fehler: negativer Lese-Snapshot wirkt nach. Naechster: test_5165_13_wiederanlauf_gh_ausfall_bewahrt_verweis
    # prueft auf, nicht zwei main-Handaufrufe mit neuer Suche/frischer Eltern-Abfrage.
    w = welt_5327
    w.github_parent = {"number": 3330}
    kind, eltern = w.eintrag(2700), w.eintrag(3330)
    w.parent_fehler = "einmal kaputt" if fehler == "github" else None
    w.orca_liste_gekuerzt = fehler == "orca"
    assert ot.main(["einhaengen", "2700"], naht=w) == 1
    assert not sets_5327(w) and capsys.readouterr().err.startswith("ABBRUCH: ")
    w.parent_fehler, w.orca_liste_gekuerzt = None, False
    assert ot.main(["einhaengen", "2700"], naht=w) == 0
    assert len(parent_aufrufe_5165(w)) == 2 and len(sets_5327(w)) == 1
    assert w.shows[(None, ot.norm(kind["path"]))]["parentWorktreeId"] == eltern["id"]


def test_5443_6_keine_nebenwirkung(welt_5327, welt_5443, monkeypatch):
    # Fehler: Handaufruf benutzt Start-/Marken-/Board-/Auftragsweg. Naechster:
    # test_5327_12_erreichbar_und_ohne_start prueft Startvarianten, keinen reinen Handaufruf.
    w = welt_5327
    w.github_parent = {"number": 3330}
    w.eintrag(2700)
    w.eintrag(3330)
    dateien = []
    for nr in (2700, 3330):
        p = w.basis_dir / str(nr) / "Auftrag.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("Unveraenderter Auftrag " + str(nr), encoding="utf-8")
        dateien.append((p, p.read_bytes(), p.stat().st_mtime_ns))
    vorher = sorted(str(p) for p in w.basis_dir.rglob("*"))
    def verboten(*args, **kw):
        pytest.fail("Verbotene Nebenwirkung/Rollenpruefung im Handaufruf")
    for name in ("marke_setzen", "board", "auftrag_schreiben", "rolle_setzen", "rolle", "sitzungen_im"):
        monkeypatch.setattr(w, name, verboten)
    assert ot.main(["einhaengen", "2700"], naht=w) == 0
    assert sorted(str(p) for p in w.basis_dir.rglob("*")) == vorher
    for p, inhalt, zeit in dateien:
        assert p.read_bytes() == inhalt and p.stat().st_mtime_ns == zeit
    assert all(c[1:3] in (("worktree", "list"), ("worktree", "show"), ("worktree", "set"))
               for c in w.log if c[0] == "orca")
    assert all(c[0] == "orca" for c in w.log)
    assert w.calls == [("gh", "issue", "view", "2700", "--json", "number,parent")]
    assert len(sets_5327(w)) == 1


@pytest.mark.parametrize("nr", ["0", "-1", "text"])
def test_5443_7_ungueltige_nummer(welt_5327, welt_5443, capsys, nr):
    # Fehler: ungueltige Nummer laeuft los. Naechster: test_auf_argumentfehler_ohne_wirkung
    # prueft auf, nicht die positive Kind-Nummer des neuen Handaufrufs.
    w = welt_5327
    with pytest.raises(SystemExit) as exc:
        ot.main(["einhaengen", nr], naht=w)
    assert exc.value.code == 2
    assert not w.log and not w.calls and not sets_5327(w)
    assert "positive" in capsys.readouterr().err


@pytest.mark.parametrize("fall", ["offline", "mehrere"])
def test_5443_8_eltern_unklar_nennt_nummern(welt_5327, welt_5443, capsys, fall):
    # Fehler: eltern()-Abbruch verliert Kind, Eltern und Nicht-Setzen.
    # Naechster 5443_4 prueft den Grund, aber nicht diese drei Zusicherungen.
    w = welt_5327
    w.github_parent = {"number": 3330}
    w.eintrag(2700)
    if fall == "offline":
        w.hosts["razer"] = []
        w.host_fehler["razer"] = "offline"
        gruende = ["razer", "offline"]
    else:
        a, b = w.eintrag(3330, "hans-mini"), w.eintrag(3330, "razer")
        gruende = ["mehrere Eltern-Ordner", "hans-mini", "razer", a["id"], b["id"]]
    assert ot.main(["einhaengen", "2700"], naht=w) == 1
    out = capsys.readouterr()
    assert not out.out and out.err.startswith("ABBRUCH: ")
    assert all(text in out.err for text in ["2700", "3330", "nichts gesetzt", *gruende])
    assert not sets_5327(w)


@pytest.mark.parametrize("weg", [None, "alt", "ks-bau"])
@pytest.mark.parametrize("repo", ["repo-1", "repo-ks-bau", "beliebiges-ticket-repo"])
def test_5443_9_kind_in_beliebigem_ticket_repo(welt_5443, monkeypatch, capsys, weg, repo):
    # Fehler: Startweg lehnt gueltigen Kind-Ordner eines anderen Repos ab.
    # Naechster 5443_1 prueft Rechnerpaare, nicht Repo-Unabhaengigkeit und Vorgaben.
    w = welt_5443
    if weg is None:
        monkeypatch.delenv("KS_TICKET_WEG", raising=False)
    else:
        monkeypatch.setenv("KS_TICKET_WEG", weg)
    def keine_repo_abfrage(*args, **kw):
        pytest.fail("Belegte oertliche Ordner brauchen keine Repo-Abfrage")
    monkeypatch.setattr(w, "repo_id", keine_repo_abfrage)
    w.github_parent = {"number": 3330}
    kind = w.eintrag(2700, repo=repo)
    eltern = w.eintrag(3330, repo=repo)
    assert ot.main(["einhaengen", "2700"], naht=w) == 0
    out = capsys.readouterr()
    assert "eingehaengt" in out.out and not out.err
    assert len(sets_5327(w)) == 1
    assert w.shows[(None, ot.norm(kind["path"]))]["parentWorktreeId"] == eltern["id"]


@pytest.mark.parametrize("grenze", ["offline", "sichtgrenze"])
@pytest.mark.parametrize("eltern_host", [None, "hans-mini"])
def test_5443_10_hinweis_bei_unvollstaendiger_kind_suche(welt_5327, welt_5443, monkeypatch, capsys, grenze, eltern_host):
    # Fehler: lokaler Eltern-Vorrang verschweigt Luecken der Kind-Suche.
    # Naechster 5443_4[einziger-treffer] prueft nur die Warnung ferner Eltern.
    w = welt_5327
    w.github_parent = {"number": 3330}
    kind, eltern = w.eintrag(2700), w.eintrag(3330, eltern_host)
    w.hosts["razer"] = []
    if grenze == "offline":
        w.host_fehler["razer"] = "offline"
    else:
        original = w.orca
        def orca(*args, **kw):
            data = original(*args, **kw)
            if args[:2] == ("worktree", "list") and "--environment" not in args:
                data["hostScope"]["omittedHostSelectors"] = [
                    s for s in data["hostScope"]["omittedHostSelectors"] if s["hostId"] != "razer"]
            return data
        monkeypatch.setattr(w, "orca", orca)
    assert ot.main(["einhaengen", "2700"], naht=w) == 0
    out = capsys.readouterr()
    assert "eingehaengt" in out.out
    assert all(text in out.err for text in ["HINWEIS", "Quelle:", "Konsequenz:", "Kind", "2700", "nicht pruefbar"])
    assert out.err.count("razer") == 1  # Dieselbe Quelle nicht fuer Kind und Eltern doppeln.
    assert ("offline" if grenze == "offline" else "kein Umgebungs-Selektor") in out.err
    assert len(sets_5327(w)) == 1
    wt = w.shows[(None, ot.norm(kind["path"]))]
    if eltern_host is None:
        assert wt["parentWorktreeId"] == eltern["id"]
    else:
        assert wt["crossStoreLineage"]["parent"]["workspaceKey"] == "worktree:" + eltern["id"]


def test_5443_11_klon_platzhalter_wird_ersetzt(welt_5327, welt_5443, capsys):
    # Absicherung: vorhandener Fern-Klon-Verweis darf das Hand-Einhaengen nicht sperren.
    # Naechster 5443_1 startet mit leerem Verweis, prueft keinen Klon-Platzhalter.
    w = welt_5327
    w.github_parent = {"number": 3330}
    kind = w.eintrag(2700, "hans-mini", parent="repo-hans-mini::" + w.remote_klon)
    eltern = w.eintrag(3330, "hans-mini")
    assert ot.main(["einhaengen", "2700"], naht=w) == 0
    out = capsys.readouterr()
    assert "eingehaengt" in out.out and not out.err
    assert len(sets_5327(w)) == 1
    assert w.shows[("hans-mini", ot.norm(kind["path"]))]["parentWorktreeId"] == eltern["id"]


@pytest.mark.parametrize("kind_repo,eltern_repo", [("repo-1", "repo-ks-bau"), ("repo-ks-bau", "repo-1")])
@pytest.mark.parametrize("ferner_namensvetter", [False, True])
def test_5443_12_eltern_in_anderem_ticket_repo(welt_5443, capsys, kind_repo, eltern_repo, ferner_namensvetter):
    # Fehler: gemischtes Repo-Paar wird abgelehnt oder oertliche Eltern fern ersetzt.
    # Naechster 5443_9 hat gleiche Repos; nur hier greift auch die bisherige Set-Repo-Sperre.
    w = welt_5443
    w.github_parent = {"number": 3330}
    kind = w.eintrag(2700, repo=kind_repo)
    eltern = w.eintrag(3330, repo=eltern_repo)
    if ferner_namensvetter:
        w.eintrag(3330, "hans-mini")
    assert ot.main(["einhaengen", "2700"], naht=w) == 0
    out = capsys.readouterr()
    assert "eingehaengt" in out.out and not out.err
    assert len(sets_5327(w)) == 1
    s = sets_5327(w)[0]
    assert s[s.index("--parent-worktree") + 1] == "id:" + eltern["id"]
    assert "--parent-environment" not in s
    assert w.shows[(None, ot.norm(kind["path"]))]["parentWorktreeId"] == eltern["id"]


@pytest.mark.parametrize("tote_nummer", [2700, 3330])
@pytest.mark.parametrize("ferner_namensvetter", [False, True])
def test_5443_13_toter_oertlicher_eintrag(welt_5443, capsys, tote_nummer, ferner_namensvetter):
    # Fehler: Listeneintrag ohne Plattenordner zaehlt als Kind/Eltern oder wird fern ersetzt.
    # Naechster 5443_4 prueft fehlende Listeneintraege, keine toten Eintraege.
    w = welt_5443
    w.github_parent = {"number": 3330}
    eintraege = {nr: w.eintrag(nr) for nr in (2700, 3330)}
    pfad = Path(eintraege[tote_nummer]["path"])
    pfad.rmdir()  # Eigener leerer Wegwerf-Ordner unter tmp_path.
    if ferner_namensvetter:
        w.eintrag(tote_nummer, "hans-mini")
    assert ot.main(["einhaengen", "2700"], naht=w) == 1
    out = capsys.readouterr()
    assert not out.out
    assert all(t in out.err for t in (str(tote_nummer), str(pfad), "nichts gesetzt"))
    assert not sets_5327(w)


@pytest.mark.parametrize("nummer", [2700, 3330])
@pytest.mark.parametrize("ferner_namensvetter", [False, True])
@pytest.mark.parametrize("fehler", ["fremder-zweig", "andere-nummer", "zweig-fehlt", "anderer-host"])
def test_5443_14_kein_ticket_ordner(welt_5443, capsys, nummer, ferner_namensvetter, fehler):
    # Fehler: beliebiger oertlicher Eintrag gilt als Ticket oder wird fern uebergangen.
    # Naechster 5443_13 prueft nur die Existenz auf Platte, nicht Zweig/Host-Beleg.
    w = welt_5443
    w.github_parent = {"number": 3330}
    ordner = {nr: w.eintrag(nr) for nr in (2700, 3330)}
    ziel = ordner[nummer]
    if fehler == "anderer-host":
        ziel["hostId"] = "fremder-host"
        grund = "hostId"
    else:
        ziel["branch"] = {"fremder-zweig": "refs/heads/main", "andere-nummer": "ticket/99-test",
                          "zweig-fehlt": None}[fehler]
        grund = "Zweig"
    if ferner_namensvetter:
        w.eintrag(nummer, "hans-mini")
    assert ot.main(["einhaengen", "2700"], naht=w) == 1
    out = capsys.readouterr()
    assert not out.out and out.err.startswith("ABBRUCH: ")
    assert all(t in out.err for t in (str(nummer), ziel["path"], grund, "nichts gesetzt"))
    assert not sets_5327(w)


@pytest.mark.parametrize("nummer", [2700, 3330])
@pytest.mark.parametrize("ferner_namensvetter", [False, True])
def test_5443_15_ordner_ohne_orca_eintrag(welt_5443, capsys, nummer, ferner_namensvetter):
    # Fehler: vorhandener Plattenordner ohne Orca-Beleg wird durch Fern-Treffer ersetzt.
    # Naechster 5443_13 prueft die Gegenrichtung: Orca-Eintrag ohne Plattenordner.
    w = welt_5443
    w.github_parent = {"number": 3330}
    w.eintrag(3330 if nummer == 2700 else 2700)
    pfad = w.basis_dir / str(nummer)
    pfad.mkdir()
    if ferner_namensvetter:
        w.eintrag(nummer, "hans-mini")
    assert ot.main(["einhaengen", "2700"], naht=w) == 1
    out = capsys.readouterr()
    assert not out.out and out.err.startswith("ABBRUCH: ")
    assert all(t in out.err for t in (str(nummer), str(pfad), "steht ohne Orca-Eintrag", "nichts gesetzt"))
    assert not sets_5327(w)


def _5442_fern_rollen_antwort(w, monkeypatch):
    # V-1: alte Fern-Attrappen haben keinen Python-Klon. Nur die neue reine
    # Transport-Antwort ergaenzen; Rollenwahl/Prompt und alle anderen Fernwege bleiben echt.
    original = ot.fern_lauf
    w.fern_rolle = "ticket"
    def fern(naht, umgebung, nr, funktionen, aufruf, ort, **kw):
        if aufruf.startswith("json.dumps([Naht().rolle(z.pfad)"):
            return json.dumps([w.fern_rolle])
        if aufruf.startswith("json.dumps(fern_bestand_vor_ort("):
            # Dieselbe reine Fern-Lesung liefert jetzt auch den Auftrag-Text; kein Python-Klon in dieser Attrappe.
            return json.dumps([w.fern_rolle, ""])
        return original(naht, umgebung, nr, funktionen, aufruf, ort, **kw)
    monkeypatch.setattr(ot, "fern_lauf", fern)


# V-1: nur die gh-Grenze ist ersetzt; Start/Neustart samt Auftrag-Schreibung bleiben echt.
def _5442_github(w, monkeypatch, *, body="", parent=None, labels=()):
    store = {"2700": {"body": body, "parent": parent, "state": "OPEN",
                       "labels": [{"name": name} for name in labels]},
             "872": {"body": "", "parent": None, "state": "OPEN", "labels": [{"name": "rolle:planer"}]},
             "5136": {"body": "", "parent": None, "state": "OPEN", "labels": [{"name": "rolle:planer"}]}}
    original = w.gh
    monkeypatch.setattr(w, "bau_repo", lambda: "Hans-Henschel/kalter-stern", raising=False)
    calls = []
    def gh(*args, **kw):
        # #5444 V-3a-2: Rollenpruefung liest denselben GitHub-Bestand wie der Label-Abgleich.
        if args[:2] == ("issue", "list") and "--label" in args and "rolle:planer" in args:
            calls.append(args)
            return json.dumps([{"number": int(n)} for n, d in store.items()
                               if isinstance(d, dict) and any(x["name"] == "rolle:planer" for x in d["labels"])])
        if args[:2] == ("issue", "view") and args[-1] in (
                "body,parent,labels,state", "body", "state", "labels", "number,parent,labels"):
            calls.append(args)
            daten = store[str(args[2])]
            if isinstance(daten, Exception):
                raise daten
            return json.dumps({k: int(args[2]) if k == "number" else daten[k]
                               for k in args[-1].split(",")})
        if args[:2] == ("issue", "edit") and any(k in args for k in ("--body", "--body-file")):
            calls.append(args)
            store[str(args[2])]["body"] = (Path(args[args.index("--body-file") + 1]).read_text(encoding="utf-8")
                                            if "--body-file" in args else args[args.index("--body") + 1])
            return ""
        if args[:2] == ("label", "create") or (args[:2] == ("issue", "edit") and
                                                       any(k in args for k in ("--add-label", "--remove-label"))):
            calls.append(args)
            if "--add-label" in args:
                store[str(args[2])]["labels"] = [{"name": "rolle:planer"}]
            if "--remove-label" in args:
                store[str(args[2])]["labels"] = []
            return ""
        return original(*args, **kw)
    monkeypatch.setattr(w, "gh", gh)
    return store, calls


@pytest.mark.parametrize("rolle,label,fehler", [
    ("planer", False, None), ("planer", True, None),
    ("manager", True, None), ("ticket", True, None),
    ("manager", False, None), (None, True, None),
    ("planer", False, "create"), ("planer", False, "add"),
    ("ticket", True, "remove"), ("manager", True, "lesen"),
    ("planer", False, "rolle"),
])
def test_5442_label_bei_erreichbarer_fern_sitzung(welt_5327, monkeypatch, capsys, rolle, label, fehler):
    # Fehler: erreichbarer Worker schreibt die Rolle, laesst aber das Planer-Label liegen.
    # Bestand: #5593 test_worker_setzt_nur_rollenabschnitt prueft keine GitHub-Marke.
    from scripts.ticket_sitzung import _rolle_block
    from scripts import ticket_sitzung as ts
    w = welt_5327
    ordner = w.basis_dir / "2700"
    ordner.mkdir(parents=True)
    w.auftrag_schreiben(ordner, w.issue, "ticket")
    datei = ordner / "Auftrag.md"
    with datei.open("a", encoding="utf-8") as f:
        f.write("\nStarter: orca_session_id:bleibt\nStarter-Ticket: #123\nMeldeweg: worker\n")
    vorher = datei.read_bytes()
    w.ziele = [(ordner, "ticket/2700-test")]
    w.laufende = [{"orcaSessionId": "schon-da", "state": "working"}]
    original_git = w.git
    monkeypatch.setattr(w, "git", lambda *a, **k: SimpleNamespace(stdout=str(w.caller))
                        if a == ("rev-parse", "--show-toplevel") else original_git(*a, **k))
    store, calls = _5442_github(w, monkeypatch, labels=("rolle:planer",) if label else ())
    original_gh = w.gh
    versucht = []
    def gh(*args, **kw):
        versucht.append(args)
        if ((fehler == "create" and args[:2] == ("label", "create"))
                or (fehler == "add" and "--add-label" in args)
                or (fehler == "remove" and "--remove-label" in args)
                or (fehler == "lesen" and args[:2] == ("issue", "view"))):
            raise ot.Abbruch("Label-Grenze kaputt")
        return original_gh(*args, **kw)
    monkeypatch.setattr(w, "gh", gh)
    if fehler == "rolle":
        def rolle_kaputt(*args):
            raise ot.Abbruch("Rolle kaputt")
        monkeypatch.setattr(w, "rolle_setzen", rolle_kaputt)
    w.log.clear()
    args = ["auf", "2700", "--ohne-start", "--starter", "orca_session_id:neu"]
    if rolle is not None:
        args += ["--rolle", rolle]
    assert ot.main(args, naht=w) == 1
    ausgabe = capsys.readouterr()
    beleg = json.loads(next(z.removeprefix("KS_AUF_ERREICHBAR ") for z in ausgabe.out.splitlines()
                           if z.startswith("KS_AUF_ERREICHBAR ")))
    assert ot.norm(beleg["ordner"]) == ot.norm(ordner)
    assert "schon-da" in beleg["sitzungen"]
    if rolle is None or fehler == "rolle":
        assert datei.read_bytes() == vorher
        # #5444 V-3a-2: explizite Planer-Pruefung liegt auch vor gescheiterter Rollen-Schreibung.
        assert versucht == ([("issue", "view", "2700", "--json", "number,parent,labels"),
                            ("issue", "list", "--state", "all", "--label", "rolle:planer",
                             "--limit", str(ts.LAGE_TICKET_LIMIT), "--json", "number"),
                            ("issue", "view", "872", "--json", "number,parent,labels"),
                            ("issue", "view", "5136", "--json", "number,parent,labels")]
                           if rolle == "planer" else [])
        if rolle is None:
            assert set(beleg) == {"ordner", "sitzungen"}
        else:
            assert beleg["rolle"] is None and beleg["rolle_fehler"] == "Rolle kaputt"
    else:
        alt = _rolle_block("ticket", "2700").replace("\n", os.linesep).encode("utf-8")
        neu = _rolle_block(rolle, "2700").replace("\n", os.linesep).encode("utf-8")
        assert alt in vorher
        assert datei.read_bytes() == vorher.replace(alt, neu, 1)
        assert beleg["rolle"] == rolle and "rolle_fehler" not in beleg
        if fehler:
            assert "WARNUNG" in ausgabe.out + ausgabe.err
            assert "Planer-Label" in ausgabe.out + ausgabe.err
            assert "Label-Grenze kaputt" in ausgabe.out + ausgabe.err
        else:
            assert bool(store["2700"]["labels"]) == (rolle == "planer")
            # #5444 V-3a-2: vorhandenes Label braucht weder Anlage noch erneutes Setzen.
            assert sum(a[:2] == ("label", "create") for a in calls) == int(rolle == "planer" and not label)
            assert sum("--add-label" in a for a in calls) == int(rolle == "planer" and not label)
            assert sum("--remove-label" in a for a in calls) == int(label and rolle != "planer")
        # #5444 V-3a-2: drei Ticket-Lesungen der expliziten Pruefung plus Label-Lesung.
        assert sum(a[:2] == ("issue", "view") for a in versucht) == (4 if rolle == "planer" else 1)
    assert sum(a[:2] == ("issue", "list") for a in versucht) == int(rolle == "planer")
    assert store["2700"]["body"] == ""
    assert not any("--body" in a or "--body-file" in a for a in calls)
    assert not [c for c in w.log if c[0] in ("auftrag", "starter", "starter-ticket", "marke", "board")]
    assert not orca_calls(w, "agent", "launch")
    assert not orca_calls(w, "chat", "rename")
    assert not sets_5327(w)
    assert not [c for c in w.calls if c[-1] in ("subIssues", "subIssues,url")]


@pytest.mark.parametrize("rolle", ["planer", "ticket"])
def test_5442_label_bei_erreichbarer_oertlicher_sitzung(tmp_path, monkeypatch, capsys, rolle):
    # Fehler: der lokale vor_launch-Zweig setzt die Rolle, aber nicht die Ticket-Marke.
    # Nachbar: test_5442_label_bei_erreichbarer_fern_sitzung faehrt nur den Worker-Zweig.
    from scripts.ticket_sitzung import _rolle_block
    w = FakeB2Auf(tmp_path, monkeypatch)
    monkeypatch.setenv("KS_TICKET_WEG", "ks-bau")
    ordner = tmp_path / "anderswo" / "2700"
    ordner.mkdir(parents=True)
    w.ziele.append((ordner, w.zweig))
    w.herkunft[ordner] = "https://github.com/Hans-Henschel/ks-bau.git"
    monkeypatch.setattr(w, "auftrag_offen", lambda p, nr: w.legacy._auftrag_offen(Path(p), nr))
    alt_rolle = "ticket" if rolle == "planer" else "planer"
    w.auftrag_schreiben(ordner, w.issue, alt_rolle)
    datei = ordner / "Auftrag.md"
    vorher = datei.read_bytes()
    assert not w.auftrag_offen(ordner, "2700")
    store, calls = _5442_github(w, monkeypatch,
                               labels=("rolle:planer",) if rolle == "ticket" else ())
    w.laufende = [{"orcaSessionId": "schon-da", "state": "working"}]
    original = ot.sitzung_vorbereiten
    vorbereitet = []

    def vorbereiten(naht, **kw):
        assert kw["vor_launch"] is not None
        assert not kw.get("worker", False)
        ergebnis = original(naht, **kw)
        vorbereitet.append(ergebnis)
        return ergebnis

    monkeypatch.setattr(ot, "sitzung_vorbereiten", vorbereiten)
    w.log.clear()
    assert ot.main(["auf", "2700", "--rolle", rolle], naht=w) == 0
    ausgabe = capsys.readouterr()
    assert "WARNUNG M5" in ausgabe.err
    assert "Rolle gesetzt, Auftrag.md blieb sonst unverändert" in ausgabe.out
    assert "Sitzung schon-da ist erreichbar (working); nichts gestartet" in ausgabe.out
    assert len(vorbereitet) == 1 and vorbereitet[0][2] is False
    assert ("rolle", "2700", rolle) in w.log
    alt = _rolle_block(alt_rolle, "2700").replace("\n", os.linesep).encode("utf-8")
    neu = _rolle_block(rolle, "2700").replace("\n", os.linesep).encode("utf-8")
    assert alt in vorher
    assert datei.read_bytes() == vorher.replace(alt, neu, 1)
    assert nachzug.planer_lesen(nachzug._steuertext(datei.read_text(encoding="utf-8"))) == (None, None)
    assert store["2700"]["labels"] == ([{"name": "rolle:planer"}] if rolle == "planer" else [])
    assert sum("--add-label" in a for a in calls) == int(rolle == "planer")
    assert sum("--remove-label" in a for a in calls) == int(rolle == "ticket")
    assert store["2700"]["body"] == ""
    assert not any("--body" in a or "--body-file" in a for a in calls)
    assert not [c for c in w.log if c[0] in ("auftrag", "starter", "starter-ticket", "marke", "board", "anlage")]
    assert not orca_calls(w, "agent", "launch")
    assert not orca_calls(w, "chat", "rename")
    assert not w.unterlaeufe


def _5442_manager(w):
    (w.caller / "Auftrag.md").write_text("## Rolle\nManager: Test\n", encoding="utf-8")


def _5442_lokal(w):
    return nachzug.planer_lesen(nachzug._steuertext((w.basis_dir / "2700" / "Auftrag.md").read_text(encoding="utf-8")))


@pytest.mark.parametrize("vorhanden", [False, True])
def test_5442_auf_durch_planer_setzt_zeile(auf_welt, monkeypatch, capsys, vorhanden):
    w = auf_welt
    body = "Ziel unveraendert" + ("\nPlaner: #5136\n" if vorhanden else "")
    store, calls = _5442_github(w, monkeypatch, body=body)
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert store["2700"]["body"] == (body if vorhanden else "Ziel unveraendert\nPlaner: #872\n")
    assert _5442_lokal(w) == ("5136" if vorhanden else "872", None)
    if vorhanden:
        assert "startender Planer #872 wechselt ihn nicht" in capsys.readouterr().out


def test_5442_auf_durch_manager_nimmt_naechsten_planer_vorfahren(auf_welt, monkeypatch):
    w = auf_welt
    _5442_manager(w)
    store, _ = _5442_github(w, monkeypatch, parent={"number": 3330})
    store["3330"] = {"body": "", "parent": {"number": 5136}, "labels": [], "state": "OPEN"}
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert _5442_lokal(w) == ("5136", None)


@pytest.mark.parametrize("fall", ["kein-fund", "kreis", "ungueltig", "geschlossen", "lesefehler", "offener-codeblock"])
def test_5442_auf_ohne_fund_laut(auf_welt, monkeypatch, capsys, fall):
    w = auf_welt
    _5442_manager(w)
    store, calls = _5442_github(w, monkeypatch, parent={"number": 3330})
    store["3330"] = {"body": "", "parent": None, "labels": [], "state": "OPEN"}
    if fall == "kreis":
        store["3330"]["parent"] = {"number": 2700}
    if fall == "ungueltig":
        store["3330"]["body"] = "Planer: #Quatsch"  # Prosa ohne # ist seit Runde 5 keine Steuerzeile.
    if fall in ("geschlossen", "offener-codeblock"):
        store["3330"]["body"] = "Planer: #5136"
        if fall == "geschlossen":
            store["5136"]["state"] = "CLOSED"
        else:
            store["2700"]["body"] = "```python\nText"
    if fall == "lesefehler":
        store["3330"] = ot.Abbruch("GitHub nicht lesbar")
    assert ot.main(["auf", "2700"], naht=w) == 0
    out = capsys.readouterr().out
    assert "WARNUNG" in out and "Planer" in out
    assert _5442_lokal(w) == (None, None)
    assert not any(a[:2] == ("issue", "edit") for a in calls)


def test_5442_neustart_durch_manager_erhaelt_planer(neustart_welt, monkeypatch):
    w = neustart_welt
    _5442_manager(w)
    _5442_github(w, monkeypatch, body="Planer: #5136")
    assert ot.main(["neustart", w.nr], naht=w) == 0
    assert _5442_lokal(w) == ("5136", None)


@pytest.mark.parametrize("lesefehler", [False, True])
def test_5442_selbst_neustart_und_neue_auftragsdatei_erhalten_planer(selbst_welt, monkeypatch, lesefehler):
    w = selbst_welt
    datei = w.ordner / "Auftrag.md"
    datei.write_text(datei.read_text(encoding="utf-8") + "\nPlaner: #5136\n", encoding="utf-8")
    store, _ = _5442_github(w, monkeypatch, body="Planer: #5136")
    if lesefehler:
        store["2700"] = ot.Abbruch("GitHub kaputt")
    monkeypatch.setattr(w, "auftrag_offen", lambda *a: True)
    w.folge = [("done", "stabil")] * 6
    assert selbst_lauf(w) == 0
    assert _5442_lokal(w) == ("5136", None)
    ot.Naht.werkstueck_eintragen(w, w.ordner, w.issue, "x", "x", textblock="## Werkstück\nx\n")
    ot.Naht.werkstueck_eintragen(w, w.ordner, w.issue, "x", "y", textblock="## Werkstück\ny\n")
    assert _5442_lokal(w) == ("5136", None)


@pytest.mark.parametrize("neustart,zielrolle", [(False, "ticket"), (True, "ticket"),
                                                   (True, "manager"), (True, "planer")])
def test_5442_fernstart_und_fernneustart_planer(fern_neustart_5329, welt_5327, monkeypatch, neustart, zielrolle):
    caller, target, fern, _ = fern_neustart_5329
    if not neustart:
        caller = welt_5327
    body = "Planer: #5136" if neustart and zielrolle == "ticket" else ""
    store, calls = _5442_github(caller, monkeypatch, body=body,
                              labels=("rolle:planer",) if zielrolle == "planer" else ())
    if zielrolle != "ticket":
        target.rolle_setzen(target.ordner, "2700", zielrolle)
    # Beide Rechner sehen dasselbe GitHub, aber nicht die Rolle/Dateien des anderen.
    original = target.gh
    def gh(*args, **kw):
        if args[:2] in (("issue", "view"), ("issue", "edit"), ("label", "create")) and (
                args[-1] in ("body,parent,labels,state", "body", "state") or "--body" in args or "--body-file" in args or "--add-label" in args):
            return caller.gh(*args, **kw)
        return original(*args, **kw)
    monkeypatch.setattr(target, "gh", gh)
    if neustart:
        _5442_manager(caller)
    monkeypatch.chdir(caller.caller)
    assert ot.main(["neustart" if neustart else "auf", "2700", "--rechner", "Hans02" if neustart else "hans-mini"], naht=caller) == 0
    if not neustart:
        # Transport-Naht von auf liefert den Fernbeleg; den realen Worker separat im Zielordner fahren.
        target.chat_agenten = []
        monkeypatch.chdir(target.caller)
        assert ot.main(["auf", "2700", "--ohne-start", "--starter", "orca_session_id:sess-mini-1",
                        "--starter-ticket", "872"], naht=target) == 0
    erwartet = ("5136" if neustart else "872") if zielrolle == "ticket" else None
    assert nachzug.planer_lesen(store["2700"]["body"]) == (erwartet, None)
    assert _5442_lokal(target) == (erwartet, None)
    if zielrolle != "ticket":
        assert nachzug._rolle(target.ordner) == zielrolle
    assert calls


@pytest.mark.parametrize("rolle", ["planer", "manager", "ticket"])
def test_5442_rolle_planer_label_ohne_zeile(neustart_welt, monkeypatch, rolle):
    w = neustart_welt
    _5442_manager(w)
    store, calls = _5442_github(w, monkeypatch, labels=("rolle:planer",))
    w.rolle_setzen(w.ordner, w.nr, "planer")
    args = ["neustart", w.nr] + (["--rolle", rolle] if rolle != "planer" else [])
    assert ot.main(args, naht=w) == 0
    assert nachzug._rolle(w.ordner) == rolle
    assert _5442_lokal(w) == (None, None)
    assert bool(store["2700"]["labels"]) == (rolle == "planer")
    # #5444 V-3a-2: geerbter Planer mit vorhandenem Label braucht keine erneute Setzung/Pruefung.
    assert not any("--add-label" in a or a[:2] == ("label", "create") for a in calls)
    if rolle == "planer":
        assert not any(a[:2] == ("issue", "list") or a[-1] == "number,parent,labels" for a in calls)


def test_5442_selbst_melden_an_planer(selbst_welt):
    w = selbst_welt
    datei = w.ordner / "Auftrag.md"
    datei.write_text(datei.read_text(encoding="utf-8") + "\nPlaner: #5136\n", encoding="utf-8")
    daten = _selbst_mit_meldeweg(w, "worker")
    ot.selbst_melden(w, w.merker, daten["zeichen"], "fehler", "Orca kaputt")
    kommentare = [a for a in w.log if a[0] == "kommentar"]
    assert [k[3] for k in kommentare] == [w.nr, "5136"]
    assert not orca_calls(w, "orchestration", "send")


@pytest.mark.parametrize("body", ["## Ziel\nText\n\n## Wartet auf Hans\n", "```\n## Daten\n```\n## Ziel\nx", "## Ziel\n```offen\nx"])
def test_5442_zeile_steht_vor_erster_ueberschrift(auf_welt, monkeypatch, body):
    # Fehler: Planer im letzten Abschnitt wird zum Wartegrund; Daten-Fences sind keine Ueberschriften.
    w = auf_welt
    store, _ = _5442_github(w, monkeypatch, body=body)
    assert ot.main(["auf", "2700"], naht=w) == 0
    neu = store["2700"]["body"]
    assert "Planer: #872\n\n## Ziel" in neu
    assert neu.replace("Planer: #872\n\n", "", 1) == body


@pytest.mark.parametrize("inzwischen", ["", "Planer: #5136\n"])
def test_5442_issue_text_frisch_vor_dem_schreiben(auf_welt, monkeypatch, inzwischen):
    # Fehler: Aenderung waehrend der Zustandslesung wird mit dem alten Body ueberschrieben.
    w = auf_welt
    store, calls = _5442_github(w, monkeypatch, body="## Ziel\nalt")
    original = w.gh
    geaendert = False
    def gh(*args, **kw):
        nonlocal geaendert
        if args[:2] == ("issue", "view") and args[-1] == "state" and not geaendert:
            store["2700"]["body"] = inzwischen + "## Ziel\nfremde Aenderung"
            geaendert = True
        return original(*args, **kw)
    monkeypatch.setattr(w, "gh", gh)
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert "fremde Aenderung" in store["2700"]["body"]
    assert _5442_lokal(w) == ("5136" if inzwischen else "872", None)
    assert all("--body-file" in a for a in calls if a[:2] == ("issue", "edit") and "--add-label" not in a)


@pytest.mark.parametrize("rolle", ["ticket", "planer", "manager"])
@pytest.mark.parametrize("zeile", ["Planer: #defekt", "Planer: #5136\nPlaner: #872", "Planer: #5136"])
def test_5442_selbst_melden_defekte_zeile_und_delegator(selbst_welt, rolle, zeile):
    w = selbst_welt
    w.rolle_setzen(w.ordner, w.nr, rolle)
    datei = w.ordner / "Auftrag.md"
    datei.write_text(datei.read_text(encoding="utf-8") + "\n" + zeile + "\n", encoding="utf-8")
    daten = _selbst_mit_meldeweg(w, "worker")
    ot.selbst_melden(w, w.merker, daten["zeichen"], "fehler", "Orca kaputt")
    kommentare = [a for a in w.log if a[0] == "kommentar"]
    defekt = rolle == "ticket" and zeile != "Planer: #5136"
    assert [k[3] for k in kommentare] == ([w.nr] if defekt else [w.nr, "5136" if rolle == "ticket" else "872"])
    assert not orca_calls(w, "orchestration", "send")
    if defekt:
        assert "Planer-Zeile nicht lesbar" in kommentare[0][-1]
        assert "Planer-Zeile nicht lesbar" in ot.selbst_snapshot(w.merker)["meldefehler"]


@pytest.mark.parametrize("oertlich_defekt", [False, True])
@pytest.mark.parametrize("fehler", ["ungueltig", "mehrfach", "geschlossen", "netz"])
def test_5442_belegter_fehler_entfernt_oertliche_zeile(
        neustart_welt, monkeypatch, capsys, fehler, oertlich_defekt):
    w = neustart_welt
    datei = w.ordner / "Auftrag.md"
    body = {"ungueltig": "Planer: #defekt", "mehrfach": "Planer: #5136\nPlaner: #872"}.get(fehler, "Planer: #5136")
    # Runde 7 / V7: Eine defekte Issue-Quelle widerlegt keinen offenen oertlichen
    # Beleg. Beide Faelle pruefen: eigener defekter Beleg weg, gueltiger bleibt.
    lokal = body if oertlich_defekt else "Planer: #5136"
    datei.write_text(datei.read_text(encoding="utf-8") + "\n" + lokal + "\n", encoding="utf-8")
    store, _ = _5442_github(w, monkeypatch, body=body)
    if fehler == "geschlossen":
        # Runde 5: ein startender offener Planer ersetzt die Zeile; hier den Fehlerweg ohne ihn pruefen.
        _5442_manager(w)
        store["5136"]["state"] = "CLOSED"
    if fehler == "netz":
        store["2700"] = ot.Abbruch("Netz unlesbar")
    assert ot.main(["neustart", w.nr], naht=w) == 0
    entfernt = fehler == "geschlossen" or (oertlich_defekt and fehler != "netz")
    assert _5442_lokal(w) == (None if entfernt else "5136", None)
    assert "WARNUNG" in capsys.readouterr().out


def test_5442_oertliche_zeile_gilt_bei_fehlender_issue_zeile(neustart_welt, monkeypatch, capsys):
    w = neustart_welt
    datei = w.ordner / "Auftrag.md"
    datei.write_text(datei.read_text(encoding="utf-8") + "\nPlaner: #5136\n", encoding="utf-8")
    store, _ = _5442_github(w, monkeypatch)
    assert ot.main(["neustart", w.nr], naht=w) == 0
    assert nachzug.planer_lesen(store["2700"]["body"]) == ("5136", None)
    assert _5442_lokal(w) == ("5136", None)
    assert "startender Planer #872 wechselt ihn nicht" in capsys.readouterr().out


def test_5442_fern_aufrufer_aendert_kein_label(fern_neustart_5329, monkeypatch):
    w, target, fern, _ = fern_neustart_5329
    store, calls = _5442_github(w, monkeypatch, labels=("rolle:planer",))
    # Abgewiesener Fernlauf: nur die vorbereitende Aufrufer-Seite erreicht GitHub.
    def abgelehnt(*a, **kw):
        raise ot.Abbruch("Fern-Neustart abgelehnt")
    monkeypatch.setattr(ot, "fern_lauf", abgelehnt)
    assert ot.main(["neustart", "2700", "--rechner", "Hans02", "--rolle", "ticket"], naht=w) != 0
    assert store["2700"]["labels"] == [{"name": "rolle:planer"}]
    assert not any(a[:2] == ("label", "create") or "--remove-label" in a or "--add-label" in a for a in calls)


def test_5442_eltern_in_anderem_repo_laut(auf_welt, monkeypatch, capsys):
    w = auf_welt
    _5442_manager(w)
    store, _ = _5442_github(w, monkeypatch, parent={"number": 5136, "url": "https://github.com/Fremd/Repo/issues/5136"})
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert _5442_lokal(w) == (None, None)
    assert "anderes Repo" in capsys.readouterr().out
    assert nachzug.planer_lesen(store["2700"]["body"]) == (None, None)


def test_5442_unlesbare_auftragsdatei_wird_neu_geschrieben(auf_welt, monkeypatch):
    w = auf_welt
    ordner = w.basis_dir / "2700"
    ordner.mkdir(parents=True, exist_ok=True)
    (ordner / "Auftrag.md").write_bytes(b"\xff\xfe")
    w.ziele = [(ordner, "ticket/2700-test")]
    _5442_github(w, monkeypatch, body="Planer: #5136")
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert _5442_lokal(w) == ("5136", None)


def test_5442_elternlos_ohne_planer_laut(auf_welt, monkeypatch, capsys):
    w = auf_welt
    _5442_manager(w)
    _5442_github(w, monkeypatch)
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert _5442_lokal(w) == (None, None)
    assert "Planer nicht gefunden" in capsys.readouterr().out


@pytest.mark.parametrize("issue_defekt", [False, True])
@pytest.mark.parametrize("entfernen", [False, True])
@pytest.mark.parametrize("fence", ["```", "~~~"])
def test_5442_codeblock_in_auftrag_bleibt(
        neustart_welt, monkeypatch, entfernen, fence, issue_defekt):
    # Fehler: der Schreiber loescht Datenzeilen, die der gemeinsame Leser ausschliesst.
    w = neustart_welt
    _5442_manager(w)  # Kein neuer Starter-Beleg nach Entfernen der defekten Zeile.
    datei = w.ordner / "Auftrag.md"
    beispiel = f"{fence}\nPlaner: #123\n{fence}\n"
    # Runde 7 / V7: Nur die selbst defekte oertliche Zeile entfernen; ein Fehler
    # im Issue darf weder den gueltigen Beleg noch das Codeblock-Beispiel loeschen.
    lokal = "Planer: #defekt\n" if entfernen else "Planer: #5136\n"
    datei.write_text(datei.read_text(encoding="utf-8") + "\n" + beispiel + lokal, encoding="utf-8")
    _5442_github(w, monkeypatch, body="Planer: #defekt" if issue_defekt else "")
    assert ot.main(["neustart", w.nr], naht=w) == 0
    assert beispiel in datei.read_text(encoding="utf-8")
    assert _5442_lokal(w) == (None if entfernen else "5136", None)


def test_5442_label_ohne_rollenangabe_laut(neustart_welt, monkeypatch, capsys):
    # Fehler: Label/Ordner-Konflikt erzeugt still eine eigene Zustaendigkeit.
    w = neustart_welt
    w.rolle_setzen(w.ordner, w.nr, "ticket")
    store, calls = _5442_github(w, monkeypatch, labels=("rolle:planer",))
    assert ot.main(["neustart", w.nr], naht=w) == 0
    out = capsys.readouterr()
    assert "WARNUNG" in out.out + out.err
    assert f"neustart {w.nr} --rolle planer" in out.out + out.err
    assert nachzug._rolle(w.ordner) == "ticket"
    assert _5442_lokal(w) == (None, None)
    assert nachzug.planer_lesen(store[w.nr]["body"]) == (None, None)
    assert store[w.nr]["labels"] == [{"name": "rolle:planer"}]
    assert not any("--remove-label" in a or "--add-label" in a for a in calls)


@pytest.mark.parametrize("quelle", ["gueltig", "ungueltig", "mehrfach", "netz", "geschlossen"])
def test_5442_selbst_melden_liest_issue_bei_fehlender_zeile(selbst_welt, monkeypatch, quelle):
    # Fehler: Selbstmeldung faellt ohne lokale Zeile auf Starter zurueck, Stop-Hook nicht.
    w = selbst_welt
    body = {"ungueltig": "Planer: #defekt", "mehrfach": "Planer: #5136\nPlaner: #872"}.get(quelle, "Planer: #5136")
    store, _ = _5442_github(w, monkeypatch, body=body)
    if quelle == "netz":
        store[w.nr] = ot.Abbruch("GitHub nicht lesbar")
    if quelle == "geschlossen":
        store["5136"]["state"] = "CLOSED"
    daten = _selbst_mit_meldeweg(w, "worker")
    ot.selbst_melden(w, w.merker, daten["zeichen"], "fehler", "Orca kaputt")
    kommentare = [a for a in w.log if a[0] == "kommentar"]
    assert [a[3] for a in kommentare] == ([w.nr, "5136"] if quelle == "gueltig" else [w.nr])
    assert not orca_calls(w, "orchestration", "send")
    if quelle != "gueltig":
        assert "Planer" in ot.selbst_snapshot(w.merker)["meldefehler"]
        assert "kein Weckruf" in kommentare[0][-1]


@pytest.mark.parametrize("fehler", ["meldeweg", "datei"])
def test_5442_selbst_melden_andere_lesefehler_wecken_starter(selbst_welt, monkeypatch, fehler):
    # Fehler: pauschales Fehler-Flag unterdrueckt den bisherigen Orca-Weg.
    w = selbst_welt
    _5442_github(w, monkeypatch, body="")
    daten = _selbst_mit_meldeweg(w, "unbekannt" if fehler == "meldeweg" else None)
    if fehler == "datei":
        original = Path.read_text
        def lesen(pfad, *a, **kw):
            if pfad == w.ordner / "Auftrag.md":
                raise PermissionError("Auftrag.md gesperrt")
            return original(pfad, *a, **kw)
        monkeypatch.setattr(Path, "read_text", lesen)
    ot.selbst_melden(w, w.merker, daten["zeichen"], "fehler", "Orca kaputt")
    sendungen = orca_calls(w, "orchestration", "send")
    assert len(sendungen) == 1
    assert sendungen[0][sendungen[0].index("--to") + 1] == "orca_session_id:ursprung"
    assert "Meldeweg nicht lesbar" in ot.selbst_snapshot(w.merker)["meldefehler"]


def test_5442_abgeschnittene_auftragsdatei_ohne_rollensatz(neustart_welt, monkeypatch):
    # Fehler: Rollensatz wird beim Neuschreiben als Zuständigkeitszeile angehaengt.
    w = neustart_welt
    datei = w.ordner / "Auftrag.md"
    datei.write_text("## Rolle\nPlaner: Du führst diese Sitzung.\n", encoding="utf-8")
    monkeypatch.setattr(w, "auftrag_offen", lambda *a: True)
    _5442_github(w, monkeypatch, labels=("rolle:planer",))
    assert ot.main(["neustart", w.nr], naht=w) == 0
    assert nachzug._rolle(w.ordner) == "planer"
    assert _5442_lokal(w) == (None, None)


def test_5442_vorfahre_label_vor_defekter_zeile(auf_welt, monkeypatch):
    # Fehler: Rollenlabel wird wegen einer irrelevanten defekten Altzeile verworfen.
    w = auf_welt
    _5442_manager(w)
    store, _ = _5442_github(w, monkeypatch, parent={"number": 5136})
    store["5136"]["body"] = "Planer: defekt"
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert _5442_lokal(w) == ("5136", None)


@pytest.mark.parametrize("weg", ["auf", "neustart", "fern-auf", "fern-neustart"])
@pytest.mark.parametrize("starter_rolle", ["manager", None])
def test_5442_starter_rolle_und_nummer_aus_einem_ordner(request, monkeypatch, capsys, weg, starter_rolle):
    # Fehler: Nummer aus Selektor, Rolle aus anderem cwd ergibt einen erfundenen Planer.
    if weg == "fern-neustart":
        w, _, _, _ = request.getfixturevalue("fern_neustart_5329")
    else:
        w = request.getfixturevalue("welt_5327" if weg == "fern-auf" else
                                    "auf_welt" if weg == "auf" else "neustart_welt")
    _5442_manager(w)
    if starter_rolle is None:
        (w.caller / "Auftrag.md").unlink()  # eigene tmp_path-Datei: Rolle absichtlich nicht lesbar
    cwd = w.caller.parent / "991"
    cwd.mkdir()
    (cwd / "Auftrag.md").write_text("## Rolle\nPlaner: Test\n", encoding="utf-8")
    monkeypatch.chdir(cwd)
    store, _ = _5442_github(w, monkeypatch, parent={"number": 5136})
    args = ["neustart" if "neustart" in weg else "auf", "2700"]
    if weg.startswith("fern-"):
        args += ["--rechner", "Hans02" if "neustart" in weg else "hans-mini"]
        def abgelehnt(*a, **kw):
            raise ot.Abbruch("Fernlauf nach Zuordnung abgelehnt; nichts geaendert")
        monkeypatch.setattr(ot, "fern_lauf", abgelehnt)
        monkeypatch.setattr(ot, "fern_rolle_lesen", lambda *a: "ticket")
        # Die vorbereitende Fern-Lesung liefert jetzt Rolle und leeren Steuertext zusammen.
        monkeypatch.setattr(ot, "fern_bestand_lesen", lambda *a: ("ticket", ""))
    ot.main(args, naht=w)
    assert nachzug.planer_lesen(store["2700"]["body"]) == ("5136", None)
    out = capsys.readouterr()
    assert "HINWEIS: Planer #5136 an #2700 eingetragen" in out.out + out.err


@pytest.mark.parametrize("zustand", ["fehler", "abgebrochen", "unklar", "ruecknahme_offen"])
@pytest.mark.parametrize("quelle", ["meldeweg", "datei", "planer"])
def test_5442_selbst_melden_text_passt_zum_versand(selbst_welt, monkeypatch, zustand, quelle):
    # Fehler: Kommentar behauptet keinen Weckruf trotz Orca-Versand; Nicht-Fehler lesen GitHub.
    w = selbst_welt
    _, calls = _5442_github(w, monkeypatch, body="Planer: #defekt" if quelle == "planer" else "")
    daten = _selbst_mit_meldeweg(w, "unbekannt" if quelle == "meldeweg" else None)
    if quelle == "datei":
        original = Path.read_text
        def lesen(pfad, *a, **kw):
            if pfad == w.ordner / "Auftrag.md":
                raise PermissionError("Auftrag.md gesperrt")
            return original(pfad, *a, **kw)
        monkeypatch.setattr(Path, "read_text", lesen)
    ot.selbst_melden(w, w.merker, daten["zeichen"], zustand, "Start gescheitert")
    gesperrt = zustand == "fehler" and quelle == "planer"
    sendungen = orca_calls(w, "orchestration", "send")
    assert bool(sendungen) is not gesperrt
    eigen = [a for a in w.log if a[0] == "kommentar" and a[3] == w.nr][0][-1]
    assert ("kein Weckruf" in eigen) is gesperrt
    if zustand != "fehler":
        assert not calls
        assert not ot.selbst_snapshot(w.merker).get("meldefehler")
        assert sendungen[0][sendungen[0].index("--to") + 1] == "orca_session_id:" + daten["alt"]


@pytest.mark.parametrize("quelle", ["fehlt", "issue", "oertlich"])
def test_5442_fern_seite_ordnet_nicht_selbst_zu(neustart_welt, monkeypatch, capsys, quelle):
    # Fehler: Worker erfindet nach Aufrufer-Lesefehler einen Planer aus den Eltern.
    w = neustart_welt
    if quelle == "oertlich":
        datei = w.ordner / "Auftrag.md"
        datei.write_text(datei.read_text(encoding="utf-8") + "\nPlaner: #5136\n", encoding="utf-8")
    store, calls = _5442_github(w, monkeypatch, body="Planer: #5136" if quelle == "issue" else "",
                              parent={"number": 872})
    w.chat_agenten = []
    assert ot.main(["auf", "2700", "--ohne-start", "--starter", "orca_session_id:sess-mini-1",
                    "--starter-ticket", "872"], naht=w) == 0
    assert _5442_lokal(w) == (None if quelle == "fehlt" else "5136", None)
    assert not any(a[:2] == ("issue", "view") and str(a[2]) == "872" for a in calls)
    assert not any(a[:2] == ("issue", "edit") and "--body-file" in a for a in calls)
    assert store["2700"]["body"] == ("Planer: #5136" if quelle == "issue" else "")
    if quelle == "fehlt":
        out = capsys.readouterr()
        assert "WARNUNG" in out.out + out.err
        assert "Aufrufer" in out.out + out.err


@pytest.mark.parametrize("quelle", ["starter", "issue", "oertlich", "frisch", "vorfahr"])
def test_5442_ticket_nie_eigener_planer(neustart_welt, monkeypatch, capsys, quelle):
    # Fehler: jede dieser Quellen konnte das Ticket zu seinem eigenen Meldeziel machen.
    w = neustart_welt
    if quelle == "starter":
        monkeypatch.setattr(ot, "starter_nummer", lambda *a: (w.nr, None))
    if quelle == "oertlich":
        datei = w.ordner / "Auftrag.md"
        datei.write_text(datei.read_text(encoding="utf-8") + f"\nPlaner: #{w.nr}\n", encoding="utf-8")
        assert nachzug.planer_melde_ziel(w.ordner, w.ordner)[1] == "Lesefehler"
    store, calls = _5442_github(w, monkeypatch,
                              body=f"Planer: #{w.nr}" if quelle == "issue" else "", parent={"number": 5136})
    if quelle == "vorfahr":
        _5442_manager(w)
        store["5136"]["labels"] = []
        store["5136"]["body"] = f"Planer: #{w.nr}"
    if quelle == "frisch":
        original = w.gh
        def gh(*args, **kw):
            if args[:2] == ("issue", "view") and args[-1] == "body":
                store[w.nr]["body"] = f"Planer: #{w.nr}"
            return original(*args, **kw)
        monkeypatch.setattr(w, "gh", gh)
    if quelle == "issue":
        def lesen(nummer, feld):
            return {feld: store[str(nummer)][feld]}
        assert nachzug.planer_melde_ziel(w.ordner, w.ordner, lesen=lesen)[1] == "Lesefehler"
    assert ot.main(["neustart", w.nr], naht=w) == 0
    # Widerlegte oertliche Angabe sperrt die naechste Quelle (startender Planer) nicht mehr.
    assert _5442_lokal(w) == ("5136" if quelle == "starter" else "872" if quelle == "oertlich" else None, None)
    if quelle != "starter":
        out = capsys.readouterr()
        assert "WARNUNG" in out.out + out.err
    assert not any(a[:2] == ("issue", "view") and str(a[2]) == w.nr and a[-1] == "state" for a in calls)


@pytest.mark.parametrize("weg", ["auf", "neustart", "fern-auf", "fern-neustart"])
def test_5442_startprompt_nutzt_wirksame_rolle(request, monkeypatch, weg):
    # Fehler: Planer-Ordner bekommt beim Start ohne --rolle die Ticket-Leseanweisung.
    if weg == "fern-neustart":
        caller, w, _, gestartet = request.getfixturevalue("fern_neustart_5329")
    elif weg == "fern-auf":
        w = caller = request.getfixturevalue("welt_5327")
        w.nr = "2700"
        w.eintrag(2700, "hans-mini")
        w.fern_rolle = "planer"
    else:
        w = request.getfixturevalue("neustart_welt")
        caller = w
    if weg != "fern-auf":
        w.rolle_setzen(w.ordner, w.nr, "planer")
    _5442_github(w, monkeypatch, labels=("rolle:planer",))
    if weg == "auf":
        w.chat_agenten = []
    args = ["neustart" if "neustart" in weg else "auf", w.nr]
    if weg.startswith("fern-"):
        args += ["--rechner", "Hans02" if weg == "fern-neustart" else "hans-mini"]
    assert ot.main(args, naht=caller) == 0
    launches = gestartet if weg == "fern-neustart" else orca_calls(w, "agent", "launch")
    assert len(launches) == 1
    prompt = launches[0][launches[0].index("--prompt") + 1]
    assert ".opencode/agent/ks-steuer.md" in prompt
    assert ".opencode/agent/ks-ticket.md" not in prompt
    if weg != "fern-auf":
        assert nachzug._rolle(w.ordner) == "planer"


@pytest.mark.parametrize("quelle", ["ungueltig", "mehrfach", "eigen", "geschlossen", "lesefehler"])
@pytest.mark.parametrize("starter", ["planer", "manager"])
def test_5442_widerlegte_quelle_naechste_gilt(neustart_welt, monkeypatch, capsys, quelle, starter):
    # Bestand: test_5442_belegter_fehler_entfernt_oertliche_zeile; neu: naechste Quelle wird genutzt.
    w = neustart_welt
    if starter == "manager":
        _5442_manager(w)
    zeile = {"ungueltig": "Planer: #abc", "mehrfach": "Planer: #1\nPlaner: #2",
             "eigen": "Planer: #2700", "geschlossen": "Planer: #3330",
             "lesefehler": "Planer: #3330"}[quelle]
    datei = w.ordner / "Auftrag.md"
    datei.write_text(datei.read_text(encoding="utf-8") + "\n" + zeile + "\n", encoding="utf-8")
    store, _ = _5442_github(w, monkeypatch, parent={"number": 5136})
    store["3330"] = (ot.Abbruch("Netz unlesbar") if quelle == "lesefehler" else
                     {"state": "CLOSED"})
    assert ot.main(["neustart", w.nr], naht=w) == 0
    if quelle == "lesefehler":
        assert "Planer: #3330" in datei.read_text(encoding="utf-8")
        assert nachzug.planer_lesen(store[w.nr]["body"]) == (None, None)
    else:
        erwartet = "872" if starter == "planer" else "5136"
        assert _5442_lokal(w) == (erwartet, None)
        assert nachzug.planer_lesen(store[w.nr]["body"]) == (erwartet, None)
    out = capsys.readouterr()
    assert "WARNUNG" in out.out + out.err


@pytest.mark.parametrize("starter", ["planer", "manager"])
def test_5442_geschlossener_planer_wird_durch_startenden_ersetzt(neustart_welt, monkeypatch, capsys, starter):
    # Bestand: test_5442_neustart_durch_manager_erhaelt_planer; neu: geschlossene Issue-Zustaendigkeit ersetzen.
    w = neustart_welt
    if starter == "manager":
        _5442_manager(w)
    body = "Fremder Text\nPlaner: #5136  \n\n## Ziel\nInhalt bleibt\n"
    store, _ = _5442_github(w, monkeypatch, body=body)
    store["5136"]["state"] = "CLOSED"
    assert ot.main(["neustart", w.nr], naht=w) == 0
    out = capsys.readouterr().out
    if starter == "planer":
        assert store[w.nr]["body"] == body.replace("Planer: #5136  ", "Planer: #872")
        assert _5442_lokal(w) == ("872", None)
        assert "5136" in out and "872" in out and "HINWEIS" in out
    else:
        assert store[w.nr]["body"] == body
        assert "WARNUNG" in out and "Ticket-Text" in out and "Planer:" in out


@pytest.mark.parametrize("rolle", [None, "veraltet"])
@pytest.mark.parametrize("weg", ["auf", "neustart", "fern-neustart"])
def test_5442_unbekannte_rolle_ordnet_nicht_zu(request, monkeypatch, capsys, rolle, weg):
    # Bestand: test_5442_startprompt_nutzt_wirksame_rolle; neu: unlesbare Rolle ist keine Ticket-Rolle.
    if weg == "fern-neustart":
        caller, w, _, gestartet = request.getfixturevalue("fern_neustart_5329")
    else:
        caller = w = request.getfixturevalue("neustart_welt")
    original = w.rolle
    monkeypatch.setattr(w, "rolle", lambda p: rolle if Path(p) == w.ordner else original(p))
    store, _ = _5442_github(w, monkeypatch)
    if weg == "auf":
        w.chat_agenten = []
    args = ["neustart" if weg == "fern-neustart" else weg, w.nr]
    if weg == "fern-neustart":
        args += ["--rechner", "Hans02"]
    assert ot.main(args, naht=caller) == 0
    assert nachzug.planer_lesen(store[w.nr]["body"]) == (None, None)
    launches = gestartet if weg == "fern-neustart" else orca_calls(w, "agent", "launch")
    assert len(launches) == 1
    prompt = launches[0][launches[0].index("--prompt") + 1]
    assert ".opencode/agent/ks-ticket.md" in prompt
    out = capsys.readouterr()
    assert "WARNUNG" in out.out + out.err


@pytest.mark.parametrize("weg", ["auf", "neustart"])
def test_5442_fernstart_trotz_unlesbarer_rolle(request, monkeypatch, capsys, weg):
    # Bestand: test_5442_fernstart_und_fernneustart_planer; neu: Rollenlesefehler nach Vorbereitung.
    if weg == "auf":
        w = request.getfixturevalue("welt_5327")
        w.nr = "2700"
        w.eintrag(2700, "hans-mini")
        _5442_github(w, monkeypatch, body="Planer: #5136")
        launches = None
        rechner = "hans-mini"
    else:
        w, _, _, launches = request.getfixturevalue("fern_neustart_5329")
        _5442_github(w, monkeypatch, body="Planer: #5136")
        original = ot.fern_lauf
        def fern(*a, **kw):
            text = original(*a, **kw)
            if kw.get("befehl") == "neustart" and "neustart_ausfuehren(" in a[4]:
                daten = json.loads(text)
                daten.pop("rolle", None)  # alter Klon
                return json.dumps(daten)
            return text
        monkeypatch.setattr(ot, "fern_lauf", fern)
        rechner = "Hans02"
        w.nr = "2700"
    def kaputt(*a):
        raise ot.Abbruch("Rolle am Fernrechner nicht lesbar")
    monkeypatch.setattr(ot, "fern_rolle_lesen", kaputt)
    assert ot.main([weg, w.nr, "--rechner", rechner], naht=w) == 0
    if launches is None:
        launches = orca_calls(w, "agent", "launch")
    assert len(launches) == 1
    assert ".opencode/agent/ks-ticket.md" in launches[0][launches[0].index("--prompt") + 1]
    out = capsys.readouterr()
    assert "WARNUNG" in out.out + out.err


def test_5442_auftrag_ziel_ohne_planer_zeile(auf_welt, monkeypatch):
    # Bestand: test_naht_auftrag_schreiben_echte_legacy_form; neu: echte Ziel-Schreibung ohne Steuerzeile.
    w = auf_welt
    body = "Planer:\t#5136  \n\n## Ziel\nDas eigentliche Ziel\n\n```\nPlaner: #77\n```\n"
    _5442_github(w, monkeypatch, body=body)
    w.issue["body"] = body
    assert ot.main(["auf", "2700"], naht=w) == 0
    text = (w.basis_dir / "2700" / "Auftrag.md").read_text(encoding="utf-8")
    ziel = text.split("## Ziel\n", 1)[1].split("\n## ", 1)[0]
    assert ziel.startswith("Das eigentliche Ziel\n")
    assert "```\nPlaner: #77\n```" in ziel
    assert "Planer:\t#5136" not in ziel


@pytest.mark.parametrize("fehler", [None, "frischlesen", "schreiben", "gegenlesen"])
@pytest.mark.parametrize("starter", ["manager", "planer"])
def test_5442_offene_oertliche_zeile_ueberlebt_geschlossenen_issue_planer(
        neustart_welt, monkeypatch, capsys, fehler, starter):
    # Nur die eigene Widerlegung darf die oertliche Zeile entfernen, kein spaeterer Fehler.
    w = neustart_welt
    if starter == "manager":
        _5442_manager(w)
    datei = w.ordner / "Auftrag.md"
    datei.write_text(datei.read_text(encoding="utf-8") + "\nPlaner: #5137\n", encoding="utf-8")
    store, calls = _5442_github(w, monkeypatch, body="Planer: #5136\n")
    store["5136"]["state"] = "CLOSED"
    store["5137"] = {"state": "OPEN"}
    original = w.gh
    lesungen = 0
    def gh(*args, **kw):
        nonlocal lesungen
        if args[:2] == ("issue", "view") and args[2] == w.nr and args[-1] == "body":
            lesungen += 1
            if (fehler == "frischlesen" and lesungen == 1) or (fehler == "gegenlesen" and lesungen == 2):
                raise ot.Abbruch("Nachweis-Lesung kaputt")
        if fehler == "schreiben" and "--body-file" in args:
            raise ot.Abbruch("Issue-Schreibung kaputt")
        return original(*args, **kw)
    monkeypatch.setattr(w, "gh", gh)
    assert ot.main(["neustart", w.nr], naht=w) == 0
    assert _5442_lokal(w) == ("5137", None)
    assert nachzug.planer_lesen(store[w.nr]["body"]) == (
        "5136" if fehler in ("frischlesen", "schreiben") else "5137", None)
    out = capsys.readouterr()
    if fehler:
        assert "WARNUNG" in out.out + out.err
    else:
        assert "5136" in out.out and "5137" in out.out
    assert not any(a[:2] == ("issue", "view") and a[2] == "872" for a in calls)


@pytest.mark.parametrize("issue", ["fehlt", "geschlossen"])
@pytest.mark.parametrize("weg", ["auf", "neustart"])
@pytest.mark.parametrize("lesefehler", [False, True])
def test_5442_fern_oertliche_zeile_vor_starter(
        fern_neustart_5329, monkeypatch, capsys, issue, weg, lesefehler):
    # Echter Versand der Lesefunktion an einen Klon ohne deren neue API.
    caller, target, fern, gestartet = fern_neustart_5329
    # Alter Klon kennt keinen der neuen Namen; der Leser muss wirklich mitgeschickt werden.
    monkeypatch.delattr(sys.modules["orca_ticket"], "fern_bestand_vor_ort", raising=False)
    monkeypatch.delattr(sys.modules["orca_ticket"], "fern_bestand_lesen", raising=False)
    datei = target.ordner / "Auftrag.md"
    datei.write_text(datei.read_text(encoding="utf-8") + "\nPlaner: #5137\n", encoding="utf-8")
    store, calls = _5442_github(caller, monkeypatch,
                                body="Planer: #5136\n" if issue == "geschlossen" else "")
    store["5136"]["state"] = "CLOSED"
    store["5137"] = {"state": "OPEN"}
    # Die Aufrufer-Seite muss schon vor Vorbereitung/Launch richtig schreiben.
    original = ot.fern_lauf
    gesehen = []
    def fern_lauf(*args, **kw):
        if "fern_neustart_vor_ort(" in args[4]:
            gesehen.append(nachzug.planer_lesen(store["2700"]["body"]))
            raise ot.Abbruch("Probe endet vor Fern-Schreibung")
        if lesefehler:
            raise ot.Abbruch("Fern-Bestand unlesbar")
        return original(*args, **kw)
    monkeypatch.setattr(ot, "fern_lauf", fern_lauf)
    # Fern-auf nutzt hier nur die echte Quellen-Vorbereitung; danach stoppt die Terminal-Naht.
    if weg == "auf":
        original_orca = caller.orca
        def orca(*args, **kw):
            if args[:2] == ("terminal", "create") and "KS_AUF_ENDE" in str(args):
                gesehen.append(nachzug.planer_lesen(store["2700"]["body"]))
                raise ot.Abbruch("Probe endet vor Fern-Schreibung")
            return original_orca(*args, **kw)
        monkeypatch.setattr(caller, "orca", orca)
    args = [weg, "2700", "--rechner", "Hans02"]
    assert ot.main(args, naht=caller) == 1
    erwartet = ("5136" if issue == "geschlossen" else None) if lesefehler else "5137"
    assert gesehen == [(erwartet, None)]
    assert not gestartet
    assert "Planer: #5137" in datei.read_text(encoding="utf-8")
    if lesefehler:
        out = capsys.readouterr()
        assert "Fern-Bestand unlesbar" in out.out + out.err
        assert not any("--body-file" in a for a in calls)
    else:
        assert sum(a[:2] == ("terminal", "create") for a in fern.calls) == 1
        # V7: Ergebnis statt des Namens/Quelltexts der transportierten Implementierung.
        assert nachzug.planer_lesen(store["2700"]["body"]) == ("5137", None)


@pytest.mark.parametrize("quelle", ["label", "zeile"])
def test_5442_geschlossener_vorfahre_wird_uebersprungen(auf_welt, monkeypatch, capsys, quelle):
    w = auf_welt
    _5442_manager(w)
    store, _ = _5442_github(w, monkeypatch, parent={"number": 3330})
    store["3330"] = {"state": "CLOSED" if quelle == "label" else "OPEN",
                     "labels": [{"name": "rolle:planer"}] if quelle == "label" else [],
                     "body": "" if quelle == "label" else "Planer: #5137\n",
                     "parent": {"number": 5136}}
    store["5137"] = {"state": "CLOSED"}
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert _5442_lokal(w) == ("5136", None)
    assert nachzug.planer_lesen(store["2700"]["body"]) == ("5136", None)
    out = capsys.readouterr()
    assert "WARNUNG" in out.out + out.err and "geschlossen" in out.out + out.err


@pytest.mark.parametrize("leser", ["bestand", "rolle"])
@pytest.mark.parametrize("ancestor", [1, 128])
def test_5442_fern_bestand_auf_aelterem_klon(fern_neustart_5329, monkeypatch, leser, ancestor):
    # Fehler: reine Bestandslesung scheitert am Vorfahr-Tor fuer schreibende Laeufe.
    caller, target, fern, gestartet = fern_neustart_5329
    fern.ancestor = ancestor
    monkeypatch.delattr(sys.modules["orca_ticket"], "fern_bestand_vor_ort", raising=False)
    datei = target.ordner / "Auftrag.md"
    datei.write_text(datei.read_text(encoding="utf-8") + "\nPlaner: #5137\n", encoding="utf-8")
    vorher = datei.read_bytes()
    if leser == "bestand":
        rolle, text = ot.fern_bestand_lesen(caller, "2700", "Hans02")
        assert rolle == "ticket"
        assert nachzug.planer_lesen(text) == ("5137", None)
    else:
        assert ot.fern_rolle_lesen(caller, "2700", "Hans02") == "ticket"
    assert datei.read_bytes() == vorher
    assert not gestartet
    assert not [a for a in fern.target_git if a[:2] == ["merge-base", "--is-ancestor"]]


@pytest.mark.parametrize("quelle", ["fehlt", "issue", "oertlich"])
def test_5442_selbst_neustart_ohne_beleg_ordnet_nicht_zu(selbst_welt, monkeypatch, quelle):
    # Fehler: Selbst-Neustart erfindet die unbekannte Starter-Zustaendigkeit aus Vorfahren.
    w = selbst_welt
    if quelle == "oertlich":
        datei = w.ordner / "Auftrag.md"
        datei.write_text(datei.read_text(encoding="utf-8") + "\nPlaner: #5136\n", encoding="utf-8")
    store, calls = _5442_github(w, monkeypatch, body="Planer: #5136" if quelle == "issue" else "",
                                parent={"number": 872})
    w.folge = [("done", "stabil")] * 6
    assert selbst_lauf(w) == 0
    erwartet = None if quelle == "fehlt" else "5136"
    assert _5442_lokal(w) == (erwartet, None)
    assert nachzug.planer_lesen(store[w.nr]["body"]) == (erwartet, None)
    assert not any(a[:2] == ("issue", "view") and a[2] == "872" for a in calls)
    if quelle == "fehlt":
        # Selbst-Lauf legt seinen Bericht im Merker ab, nicht auf stdout.
        bericht = ot.selbst_snapshot(w.merker)["grund"]
        assert "WARNUNG" in bericht and "Planer" in bericht
        assert nachzug._starter_ticket(w.ordner) == "872"


@pytest.mark.parametrize("quelle", ["netz", "ungueltig", "geschlossen"])
@pytest.mark.parametrize("kommentar_fehler", [False, True])
def test_5442_selbst_melden_ohne_github_weckt_ueber_orca(
        selbst_welt, monkeypatch, quelle, kommentar_fehler):
    # Fehler: Netzausfall verschluckt Kommentar UND den bisherigen Orca-Weckruf.
    w = selbst_welt
    store, _ = _5442_github(w, monkeypatch, body="Planer: #defekt" if quelle == "ungueltig" else "Planer: #5136")
    if quelle == "netz":
        store[w.nr] = ot.Abbruch("GitHub Netz ausgefallen")
    if quelle == "geschlossen":
        store["5136"]["state"] = "CLOSED"
    daten = _selbst_mit_meldeweg(w, "worker")
    original = w.gh
    def gh(*args, **kw):
        if kommentar_fehler and args[:2] == ("issue", "comment"):
            raise ot.Abbruch("GitHub Kommentar ausgefallen")
        return original(*args, **kw)
    monkeypatch.setattr(w, "gh", gh)
    ot.selbst_melden(w, w.merker, daten["zeichen"], "fehler", "Start gescheitert")
    sendungen = orca_calls(w, "orchestration", "send")
    assert bool(sendungen) == (quelle == "netz" and kommentar_fehler)
    if sendungen:
        assert len(sendungen) == 1
        assert sendungen[0][sendungen[0].index("--to") + 1] == "orca_session_id:ursprung"
        text = sendungen[0][sendungen[0].index("--body") + 1]
        assert "GitHub Netz ausgefallen" in text and "Start gescheitert" in text
    assert "Planer" in ot.selbst_snapshot(w.merker)["meldefehler"]


@pytest.mark.parametrize("schreibfehler", [False, True])
def test_5442_planer_zeile_ueberlebt_schreibfehler(selbst_welt, monkeypatch, schreibfehler):
    # Fehler: finally rettet Starter/Alt-Chat, aber nicht die alte Planer-Zeile.
    w = selbst_welt
    datei = w.ordner / "Auftrag.md"
    datei.write_text(datei.read_text(encoding="utf-8") + "\nPlaner: #5136\n", encoding="utf-8")
    _5442_github(w, monkeypatch, body="Planer: #5136")
    monkeypatch.setattr(w, "auftrag_offen", lambda *a: True)
    original = w.auftrag_schreiben
    def schreiben(*args):
        original(*args)
        if schreibfehler:
            raise ot.Abbruch("Schreibabbruch nach Auftrag")
    monkeypatch.setattr(w, "auftrag_schreiben", schreiben)
    w.folge = [("done", "stabil")] * 6
    assert selbst_lauf(w) == int(schreibfehler)
    assert _5442_lokal(w) == ("5136", None)
    zeilen, _ = nachzug._planer_steuerzeilen(nachzug._steuertext(datei.read_text(encoding="utf-8")))
    assert len(zeilen) == 1


@pytest.mark.parametrize("issue", ["ungueltig", "geschlossen"])
def test_5442_warnung_nach_entfernter_oertlicher_zeile(neustart_welt, monkeypatch, capsys, issue):
    # Audit Runde 2: Catch-all behauptet Erhaltung nach belegter Entfernung.
    w = neustart_welt
    _5442_manager(w)
    datei = w.ordner / "Auftrag.md"
    datei.write_text(datei.read_text(encoding="utf-8") + "\nPlaner: #defekt\n", encoding="utf-8")
    store, _ = _5442_github(w, monkeypatch, body="Planer: #defekt" if issue == "ungueltig" else "Planer: #5136")
    store["5136"]["state"] = "CLOSED"
    assert ot.main(["neustart", w.nr], naht=w) == 0
    assert _5442_lokal(w) == (None, None)
    out = capsys.readouterr()
    assert "entfernt" in out.out + out.err
    assert "örtliche Zeile bleibt erhalten" not in out.out + out.err


@pytest.mark.parametrize("anker", [False, True])
@pytest.mark.parametrize("fence", ["```", "~~~~", "   ```python"])
def test_5442_starter_beispiel_im_codeblock(neustart_welt, monkeypatch, fence, anker):
    # Bestand: test_5442_codeblock_in_auftrag_bleibt schuetzt Planer-Beispiele,
    # nicht den Starter-Anker. Fehler: neue Steuerzeile wird im Beispiel versteckt.
    w = neustart_welt
    datei = w.ordner / "Auftrag.md"
    ende = "~~~~" if fence.startswith("~") else "```"
    beispiel = f"{fence}\nStarter: orca_session_id:demo\n{ende}\n"
    text = datei.read_text(encoding="utf-8")
    kopf, trenn, steuer = text.rpartition("## Erster Schritt\n")
    assert trenn
    if anker:
        steuer += "\nStarter: orca_session_id:echt\n"
    datei.write_text(kopf + trenn + beispiel + steuer, encoding="utf-8")
    _5442_github(w, monkeypatch, body="Planer: #5136\n")
    assert ot.planer_zuordnen(w, w.nr, ordner=w.ordner, rolle="ticket") == []
    assert beispiel in datei.read_text(encoding="utf-8")
    assert _5442_lokal(w) == ("5136", None)
    # Der echte Hook-Leser muss jetzt ohne Netz dasselbe Ziel finden.
    def kein_netz(*args, **kwargs):
        pytest.fail("oertliche Planer-Zeile darf keine GitHub-Lesung ausloesen")
    monkeypatch.setattr(nachzug.subprocess, "run", kein_netz)
    ziel, quelle, grund = nachzug._melde_ziel(w.ordner, w.ordner)
    assert ziel == "5136" and grund is None


@pytest.mark.parametrize("fence", ["```python", "~~~~"])
@pytest.mark.parametrize("anker", [False, True])
def test_5442_oertlicher_offener_codeblock_laut(neustart_welt, monkeypatch, fence, anker):
    # Nachbar: test_5442_starter_beispiel_im_codeblock schliesst alle Fences.
    # Fehler: ohne echten Starter-Anker wird die Planer-Zeile unsichtbar angehaengt.
    w = neustart_welt
    datei = w.ordner / "Auftrag.md"
    kopf, trenn, _ = datei.read_text(encoding="utf-8").rpartition("## Erster Schritt\n")
    assert trenn
    steuer = ("Starter: orca_session_id:echt\n" if anker else "")
    steuer += f"{fence}\nStarter: orca_session_id:beispiel\nBeispiel bleibt offen\n"
    datei.write_text(kopf + trenn + steuer, encoding="utf-8")
    vorher = datei.read_bytes()
    _5442_github(w, monkeypatch, body="Planer: #5136\n")
    warnungen = ot.planer_zuordnen(w, w.nr, ordner=w.ordner, rolle="ticket")
    if anker:
        assert warnungen == []
        assert _5442_lokal(w) == ("5136", None)
        assert steuer in datei.read_text(encoding="utf-8")
    else:
        assert warnungen, "offener Codeblock ohne sicheren Anker muss laut bleiben"
        assert datei.read_bytes() == vorher, "kein Schreiben in einen offenen Codeblock"
        assert _5442_lokal(w) == (None, None)


@pytest.mark.parametrize("steuerteil", [None, "Starter: demo\nPlaner: #5137\n", ""])
def test_5442_fern_bestand_liefert_nur_steuertext(fern_neustart_5329, monkeypatch, steuerteil):
    # Bestand: test_5442_fern_bestand_auf_aelterem_klon prueft Lesbarkeit,
    # nicht die Antwortgroesse oder eine fehlende Steuertext-Ueberschrift.
    caller, target, fern, gestartet = fern_neustart_5329
    monkeypatch.delattr(sys.modules["orca_ticket"], "fern_bestand_vor_ort", raising=False)
    datei = target.ordner / "Auftrag.md"
    # Langer Zieltext, Sonderzeichen und eine fruehere gleichnamige Ueberschrift
    # duerfen nicht in die Fern-Antwort gelangen; ohne letzte Marke fehlt der Beleg.
    from scripts.ticket_sitzung import _rolle_block
    kopf = _rolle_block("ticket", "2700") + "\n## Ziel\n" + ('Text "\\ ä\n' * 20000)
    if steuerteil is not None:
        kopf += "## Erster Schritt\nPlaner: #99\n## Erster Schritt\n" + steuerteil
    else:
        kopf += "Planer: #99\n"
    datei.write_text(kopf, encoding="utf-8")
    vorher = datei.read_bytes()
    original = ot.fern_lauf
    antworten = []
    def lesen(*args, **kwargs):
        roh = original(*args, **kwargs)
        antworten.append(json.loads(roh))
        return roh
    monkeypatch.setattr(ot, "fern_lauf", lesen)
    rolle, text = ot.fern_bestand_lesen(caller, "2700", "Hans02")
    erwartet = "" if steuerteil is None else steuerteil
    assert antworten == [["ticket", erwartet]]
    assert rolle == "ticket" and text == erwartet
    assert nachzug.planer_lesen(text) == ("5137" if steuerteil else None, None)
    assert datei.read_bytes() == vorher
    assert not gestartet


# SYS-VERZWEIGUNG-01 V-3b. RED erwartet: Schliessen gelingt, stdout-Hinweis fehlt.
# Beruehrt: main, lesende Funktion, GitHub-Fake, SCRIPTS/11c_8-Doku.
# Abhaengigkeiten: bestehende Ende-Wege; Fern-Ziel/lage/Hook-Verdrahtung: leer.
@pytest.fixture
def abschluss_5445(welt, monkeypatch):
    def aufbauen(w=None, zustand=None):
        w = welt if w is None else w
        repo = w.bau_repo()
        def verweis(nr, state="OPEN"):
            return {"id": f"I_{nr}", "number": nr, "state": state, "title": "Test",
                    "url": f"https://github.com/{repo}/issues/{nr}"}
        def ticket(nr, parent, kinder=(), state="OPEN", planer=False):
            return {"number": nr, "state": state,
                    "parent": None if parent is None else verweis(parent),
                    "labels": [{"name": "rolle:planer"}] if planer else [],
                    "subIssues": {"nodes": [verweis(k) for k in kinder], "totalCount": len(kinder)}}
        daten = {100: ticket(100, None, [200], planer=True),
                 200: ticket(200, 100, [2118]), 2118: ticket(2118, 200)}
        gelesen, fehler = [], {}
        original = w.gh
        def gh(*args):
            if args[:2] == ("issue", "view") and args[-1] == "number,state,parent,labels,subIssues":
                nr = int(args[2])
                gelesen.append(nr)
                if nr in fehler:
                    raise ot.Abbruch(fehler[nr])
                antwort = dict(daten[nr])
                if nr == 2118:
                    antwort["state"] = w.state if zustand is None else zustand()
                return json.dumps(antwort)
            return original(*args)
        monkeypatch.setattr(w, "gh", gh)
        return SimpleNamespace(w=w, daten=daten, gelesen=gelesen, fehler=fehler,
                               ticket=ticket, verweis=verweis)
    return aufbauen


@pytest.mark.parametrize("fall", ["mit-ordner", "ohne-ordner", "verworfen", "vorher-zu"])
def test_5445_1_letztes_kind_gibt_hinweis(abschluss_5445, capsys, monkeypatch, fall):
    # Naechster: test_3202_ende_rechner_raeumt_nur_am_razer_und_schliesst;
    # nur hier: exakter Initiative-Hinweis, stdout, genau einmal, auch Alt-CLOSED.
    a = abschluss_5445()
    if fall == "ohne-ordner":
        a.w.ziele, a.w.entry = [], False
    if fall == "vorher-zu":
        a.w.state = "CLOSED"
    args = ["--hans-wort", "schliessen"]
    if fall == "verworfen":
        args.append("--verworfen")
        a.w.ancestor = 1
        git = a.w.git
        def gesicherter_zweig(*argv, **kw):
            # Git-Systemgrenze: ungelandeter Zweig ist bereits remote gesichert.
            if argv[0] == "rev-parse" and argv[1] in (a.w.zweig, "FETCH_HEAD"):
                return SimpleNamespace(stdout="b" * 40, returncode=0)
            if argv[:2] == ("ls-remote", "origin"):
                return SimpleNamespace(stdout="b" * 40 + "\trefs/heads/" + a.w.zweig, returncode=0)
            if argv[:2] == ("merge-base", "--is-ancestor") and argv[-1] == "b" * 40:
                return SimpleNamespace(stdout="", returncode=0)
            if argv[:2] == ("rev-list", "--count"):
                return SimpleNamespace(stdout="1", returncode=0)
            return git(*argv, **kw)
        monkeypatch.setattr(a.w, "git", gesicherter_zweig)
        gh, kommentare = a.w.gh, []
        def verwerfen_github(*argv):
            # GitHub-Systemgrenze speichert/liest den echten Sicherungsvermerk.
            if argv[:2] == ("issue", "comment"):
                kommentare.append({"body": argv[argv.index("--body") + 1]})
            if argv[:2] == ("issue", "view") and argv[-1] == "comments":
                return json.dumps({"comments": kommentare})
            if argv[:2] == ("issue", "view") and argv[-1] == "state,stateReason":
                return json.dumps({"state": a.w.state, "stateReason": "NOT_PLANNED"})
            return gh(*argv)
        monkeypatch.setattr(a.w, "gh", verwerfen_github)
        orca = a.w.orca
        def gesichert_raeumen(*argv):
            if argv == ("worktree", "rm", "--worktree", "id:repo-id::" + str(a.w.target)):
                a.w.effects.append(("orca", *argv))
                a.w.target.rmdir()  # nur eigener leerer tmp_path-Ordner
                a.w.entry = False
                return {}
            return orca(*argv)
        monkeypatch.setattr(a.w, "orca", gesichert_raeumen)
    assert run(a.w, *args) == 0
    aus = capsys.readouterr()
    assert aus.out.splitlines().count("Alles unter #200 ist zu: Ziel prüfen, dann Hans das Schließen anbieten.") == 1
    assert "Alles unter" not in aus.err and "Abschluss-Hinweis nicht möglich" not in aus.err
    assert a.w.state == "CLOSED" and a.gelesen == [2118, 200, 100]
    assert not any(e[:3] == ("gh", "issue", "close") and e[3] != "2118" for e in a.w.effects)


def test_5445_2_enkel_zuletzt(abschluss_5445, capsys):
    # Naechster: test_5442_geschlossener_vorfahre_wird_uebersprungen;
    # nur hier: Abschluss-Hinweis ueber geschlossenen Zwischenknoten, nicht Planer-Zuordnung.
    a = abschluss_5445()
    a.daten[2118]["parent"] = a.verweis(300, "CLOSED")
    a.daten[300] = a.ticket(300, 200, [2118], state="CLOSED")
    a.daten[200] = a.ticket(200, 100, [300])
    assert run(a.w, "--hans-wort", "schliessen") == 0
    aus = capsys.readouterr()
    assert aus.out.splitlines().count("Alles unter #200 ist zu: Ziel prüfen, dann Hans das Schließen anbieten.") == 1
    assert "Alles unter #300" not in aus.out and "Abschluss-Hinweis" not in aus.err
    assert a.gelesen == [2118, 300, 200, 100]


@pytest.mark.parametrize("fall", ["geschwister", "offener-enkel", "planer-kind", "innere-initiative",
                                 "ohne-planer", "ohne-eltern", "initiative-zu", "wieder-offen"])
def test_5445_3_kein_hinweis(abschluss_5445, capsys, fall):
    # Naechster: test_sammel_frisch_wieder_offen_bleibt_stehen;
    # nur hier: Wiedereroeffnung/offene Nachfahren sperren die neue Einzel-Ausgabe.
    a = abschluss_5445(zustand=(lambda: "OPEN") if fall == "wieder-offen" else None)
    if fall in ("geschwister", "offener-enkel", "innere-initiative"):
        a.daten[200] = a.ticket(200, 100, [2118, 300])
        a.daten[300] = a.ticket(300, 200, [400] if fall != "geschwister" else [],
                                 state="CLOSED" if fall == "offener-enkel" else "OPEN")
        a.daten[400] = a.ticket(400, 300)
    if fall == "innere-initiative":
        a.daten[200] = a.ticket(200, 100, [300])
        a.daten[300] = a.ticket(300, 200, [2118])
        a.daten[2118]["parent"] = a.verweis(300)
    if fall == "planer-kind":
        a.daten[2118]["parent"] = a.verweis(100)
        a.daten[100] = a.ticket(100, None, [2118], planer=True)
    if fall == "ohne-planer":
        a.daten[100]["labels"] = []
    if fall == "ohne-eltern":
        a.daten[2118]["parent"] = None
    if fall == "initiative-zu":
        a.daten[200]["state"] = "CLOSED"
    assert run(a.w, "--hans-wort", "schliessen") == 0
    aus = capsys.readouterr()
    assert "Alles unter" not in aus.out and "Abschluss-Hinweis" not in aus.err
    assert len(a.gelesen) == len(set(a.gelesen))
    if fall in ("geschwister", "innere-initiative"):
        assert 400 not in a.gelesen


@pytest.mark.parametrize("fall", ["gh-kette", "gh-baum", "unvollstaendig", "kreis", "fremde-eltern",
                                 "fremdes-kind", "feld-fehlt", "baum-kreis", "falsche-eltern",
                                 "null-kind", "kind-feld-fehlt", "falsche-nummer", "kind-fehlt-in-liste"])
def test_5445_4_unvollstaendige_lesung_laut(abschluss_5445, capsys, fall):
    # Naechster: test_3202_ende_rechner_unsicher_bricht_ohne_aenderung_ab;
    # nur hier: Lesefehler NACH gelungenem Schliessen darf Exit 0 nicht kippen.
    a = abschluss_5445()
    if fall == "gh-kette":
        a.fehler[200] = "Kette nicht lesbar"
    if fall in ("gh-baum", "baum-kreis", "falsche-eltern"):
        a.daten[200] = a.ticket(200, 100, [2118, 300])
        a.daten[300] = a.ticket(300, 999 if fall == "falsche-eltern" else 200,
                              [200] if fall == "baum-kreis" else [], state="CLOSED")
        if fall == "gh-baum":
            a.fehler[300] = "Teilbaum nicht lesbar"
    if fall == "unvollstaendig":
        a.daten[200]["subIssues"]["totalCount"] = 2
    if fall == "kreis":
        a.daten[200]["parent"] = a.verweis(2118)
    if fall == "fremde-eltern":
        a.daten[2118]["parent"]["url"] = "https://github.com/anders/repo/issues/200"
    if fall == "fremdes-kind":
        a.daten[200]["subIssues"]["nodes"][0]["url"] = "https://github.com/anders/repo/issues/2118"
    if fall == "feld-fehlt":
        del a.daten[200]["labels"]
    if fall == "null-kind":
        a.daten[200]["subIssues"]["nodes"] = [None]
    if fall == "kind-feld-fehlt":
        del a.daten[200]["subIssues"]["nodes"][0]["url"]
    if fall == "falsche-nummer":
        a.daten[200]["number"] = 999
    if fall == "kind-fehlt-in-liste":
        a.daten[200] = a.ticket(200, 100, [300])
        a.daten[300] = a.ticket(300, 200, state="CLOSED")
    assert run(a.w, "--hans-wort", "schliessen") == 0
    aus = capsys.readouterr()
    assert "Alles unter" not in aus.out
    warnungen = [z for z in aus.err.splitlines() if z.startswith("WARNUNG: Abschluss-Hinweis nicht möglich: ")]
    assert len(warnungen) == 1 and len(warnungen[0]) > len("WARNUNG: Abschluss-Hinweis nicht möglich: ")
    assert a.w.state == "CLOSED" and not a.w.target.exists()
    assert len(a.gelesen) == len(set(a.gelesen))


@pytest.mark.parametrize("modus", ["ok", "offline"])
def test_5445_5_fern_auf_der_aufrufer_seite(fern_ende_3202, abschluss_5445, capsys, modus):
    # Naechster: test_3202_ende_rechner_raeumt_nur_am_razer_und_schliesst;
    # nur hier: Eltern-Lesungen nach Fern-Rueckkehr, kein Hinweis/Lesen am Ziel.
    f = fern_ende_3202
    f.konfigurieren(modus=modus)
    def geschlossen():
        s = f.lesen()
        assert s["state"] == "CLOSED" and "vor_ort" not in s
        return s["state"]
    a = abschluss_5445(f.welt, zustand=geschlossen)
    assert run(f.welt, "--rechner", "razer", "--hans-wort", "schliessen") == (0 if modus == "ok" else 1)
    aus = capsys.readouterr()
    if modus == "ok":
        assert aus.out.splitlines().count("Alles unter #200 ist zu: Ziel prüfen, dann Hans das Schließen anbieten.") == 1
        assert a.gelesen == [2118, 200, 100]
    else:
        assert "Alles unter" not in aus.out and a.gelesen == []
    assert "abschluss_hinweis" not in f.lesen().get("command", "")


@pytest.mark.parametrize("fall", ["manager", "pruefen", "alle-pruefen", "sammel"])
def test_5445_6_nur_planer_nur_einzel_ende(abschluss_5445, capsys, fall):
    # Naechster: test_b8_alle_pruefen_ohne_fetch_oder_wirkung;
    # nur hier: keine neue Kettenlesung bei Manager/Pruefung/Sammel-Wirkung.
    a = abschluss_5445()
    if fall == "manager":
        (a.w.caller / "Auftrag.md").write_text("## Rolle\nManager: Test\n", encoding="utf-8")
    if fall in ("alle-pruefen", "sammel"):
        args = ["--alle-pruefen"]
        if fall == "sammel":
            a.w.state = "CLOSED"
            args += ["--sammel-wort", "raeumen", "--tickets", "2118"]
        rc = ot.main(["ende", *args], naht=a.w)
    else:
        rc = run(a.w, *(["--pruefen"] if fall == "pruefen" else ["--hans-wort", "schliessen"]))
    assert rc == 0 and a.gelesen == []
    aus = capsys.readouterr()
    assert "Alles unter" not in aus.out and "Abschluss-Hinweis" not in aus.err


# Runde 3: notwendigkeit muss. Dateien: dieses Testmodul, orca_ticket.py,
# 11c_8_orca_ticket.md. Abhaengig: main/abschluss_hinweis, Fake-GitHub-Grenze;
# Aenderungen an SCRIPTS.md, Beispiele, Ende-Wirkungen, lage und Hooks: leer.
@pytest.mark.parametrize("fall", ["planer", "geschlossenes-ticket-ausserhalb",
                                 "vorfahr-ausserhalb", "initiative-offenes-kind",
                                 "initiative-alles-zu", "initiative-nur-totalCount"])
def test_5445_7_gekuerzte_liste_nur_wo_sie_zaehlt(abschluss_5445, capsys, fall):
    # RED: unnoetiges vollstaendig() an Planer/Kette sperrt Hinweis bzw. warnt
    # trotz belegtem offenen Kind. Naechster: test_5445_4_unvollstaendige_lesung_laut;
    # dieser verlangt nur eine Warnung bei wirklich unvollstaendigem Teilbaum.
    a = abschluss_5445()
    if fall == "planer":
        a.daten[100]["subIssues"]["totalCount"] = 101
    elif fall == "geschlossenes-ticket-ausserhalb":
        a.daten[2118]["parent"] = a.verweis(100)
        a.daten[2118]["subIssues"]["totalCount"] = 101
    elif fall == "vorfahr-ausserhalb":
        a.daten[100]["labels"] = []
        a.daten[100]["subIssues"]["totalCount"] = 101
    else:
        a.daten[200]["subIssues"]["totalCount"] = 101
        if fall == "initiative-offenes-kind":
            a.daten[200]["subIssues"]["nodes"].append(a.verweis(300))
            a.daten[300] = a.ticket(300, 200)
        elif fall == "initiative-nur-totalCount":
            a.daten[200]["subIssues"]["nodes"] = []
    assert run(a.w, "--hans-wort", "schliessen") == 0
    aus = capsys.readouterr()
    hinweis = "Alles unter #200 ist zu: Ziel prüfen, dann Hans das Schließen anbieten."
    assert aus.out.splitlines().count(hinweis) == (1 if fall == "planer" else 0)
    warnungen = [z for z in aus.err.splitlines()
                 if z.startswith("WARNUNG: Abschluss-Hinweis nicht möglich: ")]
    if fall in ("initiative-alles-zu", "initiative-nur-totalCount"):
        assert len(warnungen) == 1 and "subIssues unvollstaendig" in warnungen[0]
    else:
        assert warnungen == []
    assert a.w.state == "CLOSED"
    assert len(a.gelesen) == len(set(a.gelesen))
    if fall == "initiative-offenes-kind":
        assert a.gelesen == [2118, 200, 100, 300]


@pytest.mark.parametrize("tiefe", ["initiative", "zwischenknoten"])
@pytest.mark.parametrize("frisch", ["OPEN", "CLOSED", "offener-enkel"])
def test_5445_8_offenes_kind_zuerst(abschluss_5445, capsys, tiefe, frisch):
    # RED: geschlossen gelistetes Geschwister wird vor OPEN gelistetem gelesen.
    # Naechster: test_5445_3_kein_hinweis prueft offene Reste, nicht Reihenfolge
    # oder einen inzwischen geschlossenen OPEN-Listeneintrag.
    a = abschluss_5445()
    parent = 200 if tiefe == "initiative" else 250
    if parent == 250:
        a.daten[200] = a.ticket(200, 100, [250])
        a.daten[250] = a.ticket(250, 200, state="CLOSED")
        a.daten[2118]["parent"] = a.verweis(250, "CLOSED")
    a.daten[parent]["subIssues"] = {
        "nodes": [a.verweis(2118, "CLOSED"), a.verweis(300, "CLOSED"), a.verweis(400)],
        "totalCount": 3}
    a.daten[300] = a.ticket(300, parent, state="CLOSED")
    a.daten[400] = a.ticket(400, parent, [500] if frisch == "offener-enkel" else [],
                          state="OPEN" if frisch == "OPEN" else "CLOSED")
    a.daten[500] = a.ticket(500, 400)
    assert run(a.w, "--hans-wort", "schliessen") == 0
    aus = capsys.readouterr()
    erwartet = [2118, 200, 100] if parent == 200 else [2118, 250, 200, 100]
    erwartet += [400] + ([300] if frisch == "CLOSED" else [500] if frisch == "offener-enkel" else [])
    assert a.gelesen == erwartet
    hinweis = "Alles unter #200 ist zu: Ziel prüfen, dann Hans das Schließen anbieten."
    assert aus.out.splitlines().count(hinweis) == (1 if frisch == "CLOSED" else 0)
    assert "Abschluss-Hinweis" not in aus.err and a.w.state == "CLOSED"


# #5444 V-3a-2: Start ueber main, nur die GitHub-/Orca-Grenze ist gefaelscht.
# Fehler gegen test_5165_3: fehlender Eltern-Ordner darf keinen Starter-Ersatz
# erzeugen; auch Bestand ohne Eintrag braucht die laute Selbstheil-Meldung.
@pytest.mark.parametrize("bestand", [False, True], ids=["neuanlage", "bestand-ohne-eintrag"])
def test_5444_1_eltern_ordner_fehlt(auf_welt, capsys, bestand):
    w = auf_welt
    w.github_parent = {"number": 3330}
    if bestand:
        ordner = w.basis_dir / "2700"
        ordner.mkdir(parents=True)
        w.ziele.append((ordner, "ticket/2700-neuer-bau-test"))
        w.kind_eltern = None
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert w.kind_eltern is None
    if not bestand:
        create = orca_calls(w, "worktree", "create")
        assert len(create) == 1 and "--no-parent" in create[0]
        assert "--parent-worktree" not in create[0]
    assert not orca_calls(w, "worktree", "set")
    aus = capsys.readouterr()
    text = aus.out + aus.err
    assert "WARNUNG:" in text and "Eltern-Ticket #3330" in text
    assert "python scripts/orca_ticket.py einhaengen 2700" in text
    assert "beim Start des Eltern-Tickets" in text
    assert ("Eintrag unveraendert" if bestand else "ohne Eltern-Eintrag") in text


def _5444_github(w, monkeypatch):
    store, calls = _5442_github(w, monkeypatch)
    store["872"]["labels"] = []
    store.pop("5136")
    original = w.gh

    def gh(*args, **kw):
        if args[:2] == ("issue", "list") and "--label" in args and "rolle:planer" in args:
            calls.append(args)
            return json.dumps([{"number": int(n)} for n, d in store.items()
                               if isinstance(d, dict) and any(x["name"] == "rolle:planer" for x in d["labels"])])
        if args[:2] == ("issue", "view") and args[-1] in ("number,parent,labels", "number,parent"):
            calls.append(args)
            d = store[str(args[2])]
            if isinstance(d, Exception):
                raise d
            return json.dumps({k: int(args[2]) if k == "number" else d[k]
                               for k in args[-1].split(",")})
        return original(*args, **kw)

    monkeypatch.setattr(w, "gh", gh)
    return store, calls


def _5444_parent(n):
    return {"number": n, "state": "OPEN", "title": "Eltern", "id": "I_" + str(n),
            "url": f"https://github.com/Hans-Henschel/kalter-stern/issues/{n}"}


def _5444_ticket(parent=None, planer=False):
    return {"body": "", "parent": None if parent is None else _5444_parent(parent),
            "state": "OPEN", "labels": [{"name": "rolle:planer"}] if planer else []}


# Naechster 5443_5 wiederholt einen Handaufruf, nicht denselben Start.
@pytest.mark.parametrize("fern", [False, True], ids=["oertlich", "rechner"])
@pytest.mark.parametrize("quelle", ["github", "fern-liste"])
@pytest.mark.parametrize("stoerungen", [1, 2])
def test_5444_2_zweite_aufloesung(welt_5443, monkeypatch, capsys, fern, quelle, stoerungen):
    w = welt_5443
    w.github_parent = {"number": 3330}
    eltern = w.eintrag(3330, "hans-mini")
    original_gh, original_orca = w.gh, w.orca
    gelesen = []

    def gh(*args, **kw):
        if args[:2] == ("issue", "view") and args[-1] == "number,parent" and quelle == "github":
            gelesen.append(args)
            if len(gelesen) <= stoerungen:
                raise ot.Abbruch("GitHub einmal nicht lesbar")
        return original_gh(*args, **kw)

    def orca(*args, **kw):
        if args[:2] == ("worktree", "list") and "--environment" in args and args[3] == "hans-mini" and quelle == "fern-liste":
            gelesen.append(args)
            if len(gelesen) <= stoerungen:
                raise ot.OrcaAusfall("Fern-Liste nicht lesbar")
        return original_orca(*args, **kw)

    monkeypatch.setattr(w, "gh", gh)
    monkeypatch.setattr(w, "orca", orca)
    assert ot.main(["auf", "2700", *(["--rechner", "razer"] if fern else [])], naht=w) == 0
    aus = capsys.readouterr()
    text = aus.out + aus.err
    kind = w.shows[("razer" if fern else None, ot.norm(w.remote_klon + ".worktrees/2700" if fern else w.basis_dir / "2700"))]
    if stoerungen == 1:
        assert kind["crossStoreLineage"]["parent"]["workspaceKey"] == "worktree:" + eltern["id"]
        assert "eingehaengt" in text
        assert "ohne Eltern-Eintrag" not in text
    else:
        assert not kind.get("parentWorktreeId") and not kind.get("crossStoreLineage")
        assert "WARNUNG:" in text and "python scripts/orca_ticket.py einhaengen 2700" in text
    # Nachhaengen kann dieselbe Fern-Liste brauchen; es darf die gescheiterte
    # Eltern-Aufloesung nicht ein drittes Mal versuchen.
    assert len(gelesen) == 2


# Naechster 5327_8 erwartete noch den falschen Starter-Ersatz.
@pytest.mark.parametrize("grund", ["fehlt", "unlesbar", "mehrdeutig"])
def test_5444_3_fernstart_ohne_eintrag(welt_5443, capsys, grund):
    w = welt_5443
    w.github_parent = {"number": 3330}
    if grund == "unlesbar":
        w.hosts["hans-mini"] = []
        w.host_fehler["hans-mini"] = "offline"
    if grund == "mehrdeutig":
        w.eintrag(3330, "hans-mini")
        w.eintrag(3330, "razer")
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=w) == 0
    kind = w.shows[("razer", ot.norm(w.remote_klon + ".worktrees/2700"))]
    assert not kind.get("parentWorktreeId") and not kind.get("crossStoreLineage")
    assert not orca_calls(w, "worktree", "set")
    aus = capsys.readouterr()
    assert "Eltern-Ticket #3330" in aus.out + aus.err
    assert "python scripts/orca_ticket.py einhaengen 2700" in aus.out + aus.err
    if grund == "mehrdeutig":
        for host in ("hans-mini", "razer"):
            assert host in aus.out + aus.err
            assert "repo-" + host + "::" in aus.out + aus.err


# Naechster 5165_9 prueft nur den entfallenden GitHub-Abruf, nicht --no-parent.
def test_5444_4_worker_legt_ohne_eltern_an(auf_welt):
    w = auf_welt
    assert ot.main(["auf", "2700", "--ohne-start", "--starter", "orca_session_id:sess-mini-1"], naht=w) == 0
    create = orca_calls(w, "worktree", "create")
    assert len(create) == 1 and "--no-parent" in create[0]
    assert "--parent-worktree" not in create[0] and w.kind_eltern is None
    assert not parent_aufrufe_5165(w)


# Naechster 5165_2 hat weder Fernstart noch --titel --eigenstaendig.
@pytest.mark.parametrize("weg", ["oertlich", "rechner", "titel"])
def test_5444_5_ohne_github_eltern_bleibt_starter(welt_5443, weg):
    w = welt_5443
    args = ["auf", "2700"]
    if weg == "rechner":
        args += ["--rechner", "razer"]
    if weg == "titel":
        args = ["auf", "--titel", "Neuer Bau", "--eigenstaendig"]
    assert ot.main(args, naht=w) == 0
    if weg == "rechner":
        kind = w.shows[("razer", ot.norm(w.remote_klon + ".worktrees/2700"))]
        assert kind["crossStoreLineage"]["parent"]["workspaceKey"] == "worktree:" + w.starter_wt
    else:
        assert w.kind_eltern == w.starter_wt


# Naechster 5327_4 beginnt mit fertigen Kind-Ordnern; nur hier startet erst das Kind.
@pytest.mark.parametrize("anderes_repo", [False, True])
def test_5444_7_eltern_start_haengt_kind_nach(welt_5443, capsys, anderes_repo):
    w = welt_5443
    w.github_parent = {"number": 3330}
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert w.kind_eltern is None
    kind = w.shows[(None, ot.norm(w.basis_dir / "2700"))]
    if anderes_repo:
        kind["repoId"] = "kind-repo"
        kind["id"] = "kind-repo::" + str(w.basis_dir / "2700")
    w.issue = dict(w.issue, number="3330", url="https://github.com/o/r/issues/3330")
    w.github_parent = None
    w.sub_issues = {"nodes": [{"number": 2700, "state": "OPEN", "url": "https://github.com/o/r/issues/2700"}], "totalCount": 1}
    assert ot.main(["auf", "3330"], naht=w) == 0
    assert kind["parentWorktreeId"] == "r::" + str(w.basis_dir / "3330")
    assert len(orca_calls(w, "agent", "launch")) == 2


# Naechster 5443_12 belegt andere Repos nur im Handaufruf, nicht beim Start.
@pytest.mark.parametrize("bestand", [False, True])
def test_5444_8_eltern_in_anderem_repo(welt_5443, capsys, bestand):
    w = welt_5443
    w.github_parent = {"number": 3330}
    eltern = w.eintrag(3330, repo="papier-repo")
    if bestand:
        ordner = w.basis_dir / "2700"
        ordner.mkdir(parents=True)
        w.ziele.append((ordner, "ticket/2700-neuer-bau-test"))
        w.kind_eltern = None
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert w.kind_eltern == eltern["id"]
    aus = capsys.readouterr()
    assert "fremder Eltern-Verweis" not in aus.out + aus.err


# Naechster 5442_auf_schreibt_planer (Suche: rg 'planer' tests/test_orca_ticket.py)
# prueft die Zuordnung, aber nicht die Ablehnung vor jeder Wirkung.
@pytest.mark.parametrize("richtung", ["oben", "unten"])
@pytest.mark.parametrize("weg", ["neu", "bestand", "rechner", "titel", "neustart", "fern-neustart"])
def test_5444_9_planer_unter_planer_abgelehnt(request, monkeypatch, capsys, richtung, weg):
    w = request.getfixturevalue("neustart_welt" if weg == "neustart" else "welt_5443")
    store, calls = _5444_github(w, monkeypatch)
    store["3000"] = _5444_ticket(4000 if richtung == "oben" else 2700)
    store["4000"] = _5444_ticket(None if richtung == "oben" else 3000, planer=True)
    store["2700"]["parent"] = _5444_parent(3000) if richtung == "oben" else None
    args = ["auf", "2700", "--rolle", "planer"]
    if weg == "bestand":
        p = w.basis_dir / "2700"
        p.mkdir(parents=True)
        w.ziele.append((p, "ticket/2700-neuer-bau-test"))
    elif weg == "rechner":
        args += ["--rechner", "razer"]
    elif weg == "titel":
        # Neues Ticket existiert noch nicht: sein kuenftiger Eltern-Knoten zaehlt selbst.
        store["2700"]["labels"] = [{"name": "rolle:planer"}]
        args = ["auf", "--titel", "Neuer Planer", "--eltern", "2700", "--rolle", "planer"]
    elif weg in ("neustart", "fern-neustart"):
        args = ["neustart", "2700", "--rolle", "planer"]
        if weg == "fern-neustart":
            args += ["--rechner", "razer"]
    assert ot.main(args, naht=w) == 1
    aus = capsys.readouterr()
    assert "nichts geaendert" in aus.err and "Planer" in aus.err
    assert "#4000" in aus.err or (weg == "titel" and "#2700" in aus.err)
    assert not [c for c in calls if c[:2] in (("label", "create"), ("issue", "edit"))]
    assert not [c for c in w.log if c[0] != "orca" or c[1:3] in (
        ("worktree", "create"), ("worktree", "set"), ("agent", "launch"), ("terminal", "create"))]


# Naechster 5444_9 ist nur negativ; Geschwister und das Ziel-Label sind keine Vorfahren.
@pytest.mark.parametrize("fall", ["geschwister", "ziel-label", "ticket"])
def test_5444_10_erlaubte_rollen(welt_5443, monkeypatch, fall):
    w = welt_5443
    store, calls = _5444_github(w, monkeypatch)
    store["3000"] = _5444_ticket()
    store["2700"]["parent"] = _5444_parent(3000)
    if fall == "geschwister":
        store["4000"] = _5444_ticket(3000, planer=True)
    if fall == "ziel-label":
        store["2700"]["labels"] = [{"name": "rolle:planer"}]
    if fall == "ticket":
        store["3000"]["labels"] = [{"name": "rolle:planer"}]
    assert ot.main(["auf", "2700", "--rolle", "ticket" if fall == "ticket" else "planer"], naht=w) == 0
    assert len(orca_calls(w, "agent", "launch")) == 1


# Naechster 5445_4 schuetzt den Abschluss-Hinweis, nicht die Planer-Rollensetzung.
@pytest.mark.parametrize("fall", ["gh-fehler", "kreis", "feld-fehlt", "anderes-repo"])
def test_5444_11_rollenpruefung_unlesbar(welt_5443, monkeypatch, capsys, fall):
    w = welt_5443
    store, calls = _5444_github(w, monkeypatch)
    store["2700"]["parent"] = _5444_parent(3000)
    store["3000"] = _5444_ticket()
    if fall == "gh-fehler":
        store["3000"] = ot.Abbruch("GitHub nicht lesbar")
    elif fall == "kreis":
        store["3000"]["parent"] = _5444_parent(2700)
    elif fall == "feld-fehlt":
        del store["3000"]["parent"]
    else:
        store["2700"]["parent"]["url"] = "https://github.com/fremd/repo/issues/3000"
    assert ot.main(["auf", "2700", "--rolle", "planer"], naht=w) == 1
    assert "nichts geaendert" in capsys.readouterr().err
    assert not [c for c in calls if c[:2] in (("label", "create"), ("issue", "edit"))]
    assert not orca_calls(w, "worktree", "create")


# Naechster 5442_label_bei_erreichbarer_fern_sitzung setzt ausdruecklich die Rolle;
# nur hier darf eine geerbte Rolle den Start fortsetzen, ohne das neue Label zu setzen.
def test_5444_12_geerbte_rolle_ohne_label(welt_5443, monkeypatch, capsys):
    w = welt_5443
    store, calls = _5444_github(w, monkeypatch)
    store["2700"]["parent"] = _5444_parent(3000)
    store["3000"] = _5444_ticket(planer=True)
    p = w.basis_dir / "2700"
    p.mkdir(parents=True)
    w.ziele.append((p, "ticket/2700-neuer-bau-test"))
    w.auftrag_schreiben(p, w.issue, "planer")
    w.log.clear()
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert store["2700"]["labels"] == []
    assert not [c for c in calls if c[:2] == ("label", "create") or "--add-label" in c]
    aus = capsys.readouterr()
    assert "Planer-Label nicht gesetzt" in aus.out + aus.err
    assert len(orca_calls(w, "agent", "launch")) == 1


# Betroffene Abhaengigkeiten: orca_ticket.py (ElternWahl, Nachlauf, einhaengen,
# starten/fern_starten, Rollenpruefung); Aufruf-Attrappen in den sieben
# beauftragten Testdateien; Bedienungsnachzug 11c_8. Weitere Abhaengigkeiten: leer.
# RED: Nach kurzer GitHub-Stoerung bleibt parent:null ohne Starter; 5444_5
# liest schon beim ersten Mal erfolgreich, 5444_2 hat immer GitHub-Eltern.
@pytest.mark.parametrize("fern", [False, True], ids=["oertlich", "rechner"])
@pytest.mark.parametrize("fehler", [ot.Abbruch, ValueError, KeyError, OSError])
def test_5444_13_zweiter_versuch_ohne_github_eltern(welt_5443, monkeypatch, capsys, fern, fehler):
    w = welt_5443
    original = w.gh
    lesungen = []

    def gh(*args, **kw):
        if args[:2] == ("issue", "view") and args[-1] == "number,parent":
            lesungen.append(args)
            if len(lesungen) == 1:
                raise ot.Abbruch("erste Eltern-Lesung kaputt")
            if fehler is not ot.Abbruch:
                raise fehler("zweite Eltern-Lesung kaputt")
        return original(*args, **kw)

    monkeypatch.setattr(w, "gh", gh)
    assert ot.main(["auf", "2700", *(["--rechner", "razer"] if fern else [])], naht=w) == 0
    aus = capsys.readouterr()
    text = aus.out + aus.err
    assert len(lesungen) == 2
    if fehler is ot.Abbruch:
        if fern:
            kind = w.shows[("razer", ot.norm(w.remote_klon + ".worktrees/2700"))]
            assert kind["crossStoreLineage"]["parent"]["workspaceKey"] == "worktree:" + w.starter_wt
        else:
            assert w.shows[(None, ot.norm(w.basis_dir / "2700"))]["parentWorktreeId"] == w.starter_wt
        assert "eingehaengt" in text and "ohne Eltern-Eintrag" not in text
        assert len(orca_calls(w, "worktree", "set")) == 1
    else:
        assert "WARNUNG:" in text and "zweite Eltern-Lesung kaputt" in text
        assert "python scripts/orca_ticket.py einhaengen 2700" in text
        assert not orca_calls(w, "worktree", "set")
    assert len(orca_calls(w, "agent", "launch")) == 1


# RED: Abbrueche vor sitzung_starten verlieren die Eltern-Zeile. Naechster
# 5444_1 startet erfolgreich; 4649-Kopf-Tests hatten parent:null.
@pytest.mark.parametrize("fall", ["pfad", "kopf", "papier", "create"])
def test_5444_14_abbruch_nach_anlage_nennt_befehl(tmp_path, monkeypatch, capsys, fall):
    w = FakeB2Auf(tmp_path, monkeypatch) if fall == "papier" else FakeAuf(tmp_path, monkeypatch)
    w.github_parent = {"number": 3330}
    if fall == "papier":
        monkeypatch.setenv("KS_TICKET_WEG", "ks-bau")
        # Die gesicherte Quelle kommt von der Git-Grenze; Papier-Kopf weicht ab.
        original_git, original_gh = w.git, w.gh

        def gh(*args):
            if args[:2] == ("issue", "view") and args[-1] == "labels,comments":
                return json.dumps({"labels": [{"name": "projekt:ks-bau"}], "comments": []})
            return original_gh(*args)

        def git(*args, **kw):
            if Path(kw.get("cwd", ot.ROOT)) == w.haupt:
                if args[:3] == ("ls-remote", "--heads", "origin"):
                    return SimpleNamespace(stdout=f"{'b' * 40}\trefs/heads/{w.zweig}\n", returncode=0)
                if args == ("rev-parse", "origin/" + w.zweig):
                    return SimpleNamespace(stdout="b" * 40, returncode=0)
            if args[:2] == ("worktree", "add"):
                Path(args[4]).mkdir(parents=True)
                return SimpleNamespace(stdout="", returncode=0)
            return original_git(*args, **kw)

        monkeypatch.setattr(w, "git", git)
        monkeypatch.setattr(w, "gh", gh)
    elif fall == "kopf":
        w.remote_zweige["ticket/2700-neuer-bau-test"] = "b" * 40
        w.ist_kopf = "c" * 40
    elif fall == "create":
        w.create_fehler = True
    else:
        original_orca = w.orca

        def orca(*args, **kw):
            daten = original_orca(*args, **kw)
            if args[:2] == ("worktree", "create"):
                return {"worktree": {}}
            if args[:2] == ("worktree", "list") and w.angelegt is not None:
                daten["worktrees"] = w.starter_eintraege
            return daten

        monkeypatch.setattr(w, "orca", orca)
    assert ot.main(["auf", "2700"], naht=w) == 1
    text = capsys.readouterr().err
    assert {"pfad": "Pfad nicht lesbar", "kopf": "Zweig oder Kopf weicht ab",
            "papier": "Papier-Ordner angelegt, Kopf weicht ab", "create": "Orca kaputt"}[fall] in text
    assert text.count("WARNUNG: Kind #2700 ohne Eltern-Eintrag") == 1
    assert "Eltern-Ticket #3330" in text
    assert "python scripts/orca_ticket.py einhaengen 2700" in text
    if fall == "create":
        assert "falls der Ordner steht" in text
    assert not orca_calls(w, "agent", "launch")


# RED: parent:null bekommt eine falsche GitHub-Ursache/toten einhaengen-Befehl.
# Naechster 4029_fern_starter_* prueft nur den fehlenden/unlesbaren Starter,
# nicht den Set-Fehler mit bekanntem Selektor.
@pytest.mark.parametrize("fall", ["unbekannt", "set"])
def test_5444_15_starter_nicht_setzbar(welt_5443, monkeypatch, capsys, fall):
    w = welt_5443
    if fall == "unbekannt":
        w.starter_agenten = []
    else:
        # #5444 V-3a-2: oertlicher Bestand; Fern-Set ist durch 4029_fern_set_scheitert geprueft.
        ordner = w.basis_dir / "2700"
        ordner.mkdir(parents=True)
        w.ziele.append((ordner, "ticket/2700-test"))
        w.kind_eltern = None
        w.kind_set_fehler = True
    assert ot.main(["auf", "2700", *(["--rechner", "razer"] if fall == "unbekannt" else [])], naht=w) == 0
    aus = capsys.readouterr()
    text = aus.out + aus.err
    assert "WARNUNG: Kind #2700 " + ("ohne Eltern-Eintrag" if fall == "unbekannt" else "Eintrag unveraendert") in text
    assert "kein Eltern-Ticket auf GitHub" in text and "Starter" in text
    assert "Eltern-Ticket nicht lesbar" not in text
    assert "python scripts/orca_ticket.py einhaengen 2700" not in text
    assert ("orca worktree set --environment razer --worktree" if fall == "unbekannt"
            else "orca worktree set --worktree") in text
    assert "--parent-worktree " + ("<Starter-Selektor>" if fall == "unbekannt" else "id:" + w.starter_wt) in text
    assert len(orca_calls(w, "worktree", "set")) == (0 if fall == "unbekannt" else 1)
    assert len(orca_calls(w, "agent", "launch")) == 1


# RED: fremde Planer-Kette sperrt alle Ziele. Naechster 5444_11 prueft
# die Vorfahren des Ziels selbst; die bleiben streng.
@pytest.mark.parametrize("fall", ["anderes-repo", "kreis", "lesefehler"])
def test_5444_16_fremde_planer_kette_sperrt_nicht(welt_5443, monkeypatch, capsys, fall):
    w = welt_5443
    store, calls = _5444_github(w, monkeypatch)
    store["4000"] = _5444_ticket(5000, planer=True)
    store["5000"] = _5444_ticket(4000 if fall == "kreis" else None)
    if fall == "anderes-repo":
        store["4000"]["parent"]["url"] = "https://github.com/anderes/repo/issues/5000"
    if fall == "lesefehler":
        store["5000"] = ot.Abbruch("Planer-Kette nicht lesbar")
    assert ot.main(["auf", "2700", "--rolle", "planer"], naht=w) == (1 if fall == "lesefehler" else 0)
    text = capsys.readouterr()
    if fall == "lesefehler":
        assert "nichts geaendert" in text.err and "Planer-Kette nicht lesbar" in text.err
        assert not orca_calls(w, "worktree", "create")
    else:
        assert store["2700"]["labels"] == [{"name": "rolle:planer"}]
        assert len(orca_calls(w, "agent", "launch")) == 1
    gelesen = [c[2] for c in calls if c[:2] == ("issue", "view") and c[-1] == "number,parent,labels"]
    assert len(gelesen) == len(set(gelesen))


# RED: Nachlauf sucht das bekannte Kind erneut und scheitert an Namensvettern
# oder Alt-Pfad. Naechster 5444_2 hat immer genau einen Standard-Kindordner.
@pytest.mark.parametrize("fall", ["namensvetter", "alt-pfad"])
def test_5444_17_bekannter_kind_ordner(welt_5443, monkeypatch, capsys, fall):
    w = welt_5443
    w.github_parent = {"number": 3330}
    eltern = w.eintrag(3330, "hans-mini")
    if fall == "namensvetter":
        fremd = w.eintrag(2700, "hans-mini")
        fremd_vorher = dict(w.shows[("hans-mini", ot.norm(fremd["path"]))])
        args = ["auf", "2700", "--rechner", "razer"]
        host, pfad = "razer", w.remote_klon + ".worktrees/2700"
    else:
        p = w.basis_dir.parent / "alter-ort" / "2700"
        p.mkdir(parents=True)
        w.ziele.append((p, "ticket/2700-neuer-bau-test"))
        w.auftrag_schreiben(p, w.issue, "ticket")
        w.kind_eltern = None
        # Der Alt-Ordner liefert wie ein Standard-Ordner getrennten Orca-Zustand,
        # auch fuer crossStoreLineage (FakeAuf allein bildet nur parentWorktreeId ab).
        w.shows[(None, ot.norm(p))] = w.orca("worktree", "show", "--worktree", "path:" + str(p))["worktree"]
        args, host, pfad = ["auf", "2700"], None, p
    original = w.gh
    lesungen = []

    def gh(*args, **kw):
        if args[:2] == ("issue", "view") and args[-1] == "number,parent":
            lesungen.append(args)
            if len(lesungen) == 1:
                raise ot.Abbruch("erste Lesung kaputt")
        return original(*args, **kw)

    monkeypatch.setattr(w, "gh", gh)
    assert ot.main(args, naht=w) == 0
    aus = capsys.readouterr()
    assert "eingehaengt" in aus.out + aus.err
    assert "ohne Eltern-Eintrag" not in aus.out + aus.err
    assert len(lesungen) == 2 and len(orca_calls(w, "worktree", "set")) == 1
    flags = () if host is None else ("--environment", host)
    gelesen = w.orca("worktree", "show", *flags, "--worktree", "path:" + str(pfad))["worktree"]
    assert gelesen["crossStoreLineage"]["parent"]["workspaceKey"] == "worktree:" + eltern["id"]
    if fall == "namensvetter":
        assert w.shows[("hans-mini", ot.norm(fremd["path"]))] == fremd_vorher


# RED: Fern-Handweg verschweigt den fehlenden Eltern-Eintrag. Naechster
# 3202-Fernfehler prueft Handstart, aber keinen Einhaenge-Befehl danach.
def test_5444_18_fern_ersatz_nennt_einhaengen(welt_5443, monkeypatch, capsys):
    w = welt_5443
    original = w.orca

    def orca(*args, **kw):
        if args[:2] == ("terminal", "create"):
            raise ot.OrcaAusfall("Fern-Terminal kaputt")
        return original(*args, **kw)

    monkeypatch.setattr(w, "orca", orca)
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=w) == 1
    text = capsys.readouterr().err
    assert "Fern-Terminal kaputt" in text and "--ohne-start" in text
    assert "bei Eltern-Ticket auf GitHub" in text
    assert "python scripts/orca_ticket.py einhaengen 2700" in text
    assert text.index("orca agent launch") < text.index("python scripts/orca_ticket.py einhaengen 2700")
    assert not orca_calls(w, "agent", "launch")


# #5444 V-3a-2 Nachbesserung 2, notwendigkeit: muss.
# Beruehrt: dieses Testmodul und scripts/orca_ticket.py; Abhaengigkeiten:
# ordner_eltern -> sitzung_vorbereiten; fern_starten -> eltern_nachlauf ->
# eltern_einhaengen -> kind_einhaengen; kinder_nachhaengen -> finden.
# Weitere Aenderungen (Nachbar-Tests, Doku, Hooks, Plan): leer.
# Normalfall: keine weitere Abfrage. Zweiter Eltern-Versuch: 1 (Bauplan V-3),
# keine Schleife. RED: Bestand parent:null ohne Starter verliert den Set-Handgriff.
# Naechster 4029_w2_starter_nicht_bestimmbar haelt bisher die alte Warnung fest.
def test_5444_19_bestand_ohne_starter(wiederholung_4029, capsys):
    w = wiederholung_4029
    w.starter_agenten = []
    assert ot.main(["auf", "2700"], naht=w) == 0
    aus = capsys.readouterr()
    text = aus.out + aus.err
    assert "WARNUNG: Kind #2700 Eintrag unveraendert" in text
    assert "kein Eltern-Ticket auf GitHub (parent:null belegt)" in text
    assert "Starter nicht eingehaengt" in text
    assert "Handgriff: orca worktree set --worktree" in text
    assert "--parent-worktree <Starter-Selektor> --json" in text
    assert "Eltern-Ticket nicht lesbar" not in text and "Eltern-Ziel nicht bestimmbar" not in text
    assert "python scripts/orca_ticket.py einhaengen" not in text
    assert not orca_calls(w, "worktree", "set")
    assert len(parent_aufrufe_5165(w)) == 1
    assert len(orca_calls(w, "agent", "launch")) == 1


# RED: Nachlauf behandelt den bekannten Ziel-Klon als fremden Verweis.
# Naechster 5444_17 kennt das Kind, hat aber keinen alten Klon-Eintrag.
@pytest.mark.parametrize("eltern", ["oertlich", "parent:null", "starter-schon-richtig"])
def test_5444_20_zweiter_versuch_kennt_klon(welt_5443, monkeypatch, capsys, eltern):
    w = welt_5443
    if eltern == "oertlich":
        w.github_parent = {"number": 3330}
        ziel = w.eintrag(3330)["id"]
    else:
        ziel = w.starter_wt
    kind = w.eintrag(2700, "razer", parent="repo-razer::" + w.remote_klon)
    key = ("razer", ot.norm(kind["path"]))
    if eltern == "starter-schon-richtig":
        w.shows[key].update(parentWorktreeId=None, crossStoreLineage={
            "parent": {"workspaceKey": "worktree:" + ziel}})
    original = w.gh
    lesungen = []

    def gh(*args, **kw):
        if args[:2] == ("issue", "view") and args[-1] == "number,parent":
            lesungen.append(args)
            if len(lesungen) == 1:
                raise ot.Abbruch("erste Eltern-Lesung kaputt")
        return original(*args, **kw)

    monkeypatch.setattr(w, "gh", gh)
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=w) == 0
    aus = capsys.readouterr()
    text = aus.out + aus.err
    assert w.shows[key]["crossStoreLineage"]["parent"]["workspaceKey"] == "worktree:" + ziel
    assert "fremder Eltern-Verweis" not in text and "WARNUNG: Kind #2700" not in text
    assert ("schon richtig" if eltern == "starter-schon-richtig" else "eingehaengt") in text
    assert len(lesungen) == 2
    assert len(orca_calls(w, "worktree", "set")) == (0 if eltern == "starter-schon-richtig" else 1)
    assert len(orca_calls(w, "agent", "launch")) == 1


# RED: belegt auf anderem Rechner ist vor dem Set noch kein Eltern-Eintrag.
# Naechster 5444_14 bricht nur mit fehlendem GitHub-Eltern-Ordner ab.
@pytest.mark.parametrize("fall", ["pfad", "create", "erfolg"])
def test_5444_21_abbruch_vor_fernem_einhaengen(welt_5443, monkeypatch, capsys, fall):
    w = welt_5443
    w.github_parent = {"number": 3330}
    eltern = w.eintrag(3330, "hans-mini")
    if fall == "create":
        w.create_fehler = True
    original = w.orca

    def orca(*args, **kw):
        daten = original(*args, **kw)
        if fall == "pfad":
            if args[:2] == ("worktree", "create"):
                return {"worktree": {}}
            if args[:2] == ("worktree", "list") and "--environment" not in args and w.angelegt is not None:
                daten["worktrees"] = w.starter_eintraege
                # Der Pfad-Nachlese-Snapshot ist vollstaendig, nur das neue Kind fehlt.
                daten["hostScope"] = {"omittedHostIds": []}
        return daten

    monkeypatch.setattr(w, "orca", orca)
    assert ot.main(["auf", "2700"], naht=w) == (0 if fall == "erfolg" else 1)
    aus = capsys.readouterr()
    text = aus.out + aus.err
    if fall == "erfolg":
        kind = w.shows[(None, ot.norm(w.basis_dir / "2700"))]
        assert kind["crossStoreLineage"]["parent"]["workspaceKey"] == "worktree:" + eltern["id"]
        assert "WARNUNG: Kind #2700" not in text
        assert len(orca_calls(w, "worktree", "set")) == 1
    else:
        assert ("Pfad nicht lesbar" if fall == "pfad" else "Orca kaputt") in aus.err
        assert text.count("WARNUNG: Kind #2700 ohne Eltern-Eintrag") == 1
        assert "Eltern-Ticket #3330" in text
        assert "python scripts/orca_ticket.py einhaengen 2700" in text
        assert ("falls der Ordner steht" in text) == (fall == "create")
        assert not orca_calls(w, "worktree", "set")
        assert not orca_calls(w, "agent", "launch")


# RED: ungueltiger oertlicher Rest sperrt ein echtes Fern-Kind; bei CLOSED
# erzeugt er eine unnoetige Warnung. Naechster 5444_7 hat nur gueltige Kinder.
@pytest.mark.parametrize("rest", ["ohne-eintrag", "ohne-pfad", "falscher-zweig"])
@pytest.mark.parametrize("state", ["OPEN", "CLOSED"])
def test_5444_22_ortsrest_sperrt_fernes_kind_nicht(welt_5443, capsys, rest, state):
    w = welt_5443
    kind = w.eintrag(2701, "razer")
    pfad = w.basis_dir / "2701"
    if rest == "ohne-eintrag":
        pfad.mkdir(parents=True)
    else:
        w.eintrag(2701, zweig="refs/heads/main" if rest == "falscher-zweig" else "standard")
        if rest == "ohne-pfad":
            pfad.rmdir()  # eigener leerer Wegwerf-Ordner unter tmp_path
    w.sub_issues = {"nodes": [{"number": 2701, "state": state,
                              "url": "https://github.com/o/r/issues/2701"}], "totalCount": 1}
    assert ot.main(["auf", "2700"], naht=w) == 0
    aus = capsys.readouterr()
    text = aus.out + aus.err
    if state == "OPEN":
        assert w.shows[("razer", ot.norm(kind["path"]))]["crossStoreLineage"]["parent"]["workspaceKey"] == (
            "worktree:r::" + str(w.basis_dir / "2700"))
        assert "Kinder eingehaengt: #2701" in text
        assert "WARNUNG:" in text and str(pfad) in text
        assert {"ohne-eintrag": "ohne Orca-Eintrag", "ohne-pfad": "ohne Ordner auf der Platte",
                "falscher-zweig": "keinen passenden Ticket-Zweig"}[rest] in text
    else:
        assert str(pfad) not in text
        assert "Unter-Ticket nicht eingehaengt" not in text


# Nachbesserung 3, notwendigkeit: muss. Betroffen: scripts/orca_ticket.py,
# dieses Testmodul, docs/tech/SCRIPTS.md, docs/tech/scripts/11c_8_orca_ticket.md.
# Abhaengigkeiten: kind_einhaengen -> sitzung_vorbereiten/eltern_set_fehler,
# fern_starten, eltern_einhaengen -> eltern_nachlauf -> ElternWahl.warnung.
# Weitere Dateien/Hooks/Plan: leer. Keine neue Abfrage oder Grenze.
# RED: 5444_15 prueft den erlaubten Handgriff nach Set-Ausfall, nicht die
# ausdrueckliche Sperre bei unbekannter Vorfahren-Kette (alle drei Wege).
@pytest.mark.parametrize("weg", ["oertlich", "fern", "nachlauf"])
def test_5444_23_kein_handgriff_bei_gesperrtem_set(welt_5443, monkeypatch, capsys, weg):
    w = welt_5443
    fern = weg == "fern"
    if fern:
        kind = w.eintrag(2700, "razer")
    else:
        pfad = w.basis_dir / "2700"
        pfad.mkdir(parents=True)
        w.ziele.append((pfad, "ticket/2700-test"))
        w.kind_eltern = None
    original_orca, original_gh = w.orca, w.gh
    lesungen = []

    def gh(*args, **kw):
        if args[:2] == ("issue", "view") and args[-1] == "number,parent":
            lesungen.append(args)
            if weg == "nachlauf" and len(lesungen) == 1:
                raise ot.Abbruch("erste Eltern-Lesung kaputt")
        return original_gh(*args, **kw)

    def orca(*args, **kw):
        if args[:2] == ("worktree", "show") and "id:" + w.starter_wt in args:
            raise ot.OrcaAusfall("Starter-Vorfahren nicht lesbar")
        return original_orca(*args, **kw)

    monkeypatch.setattr(w, "gh", gh)
    monkeypatch.setattr(w, "orca", orca)
    assert ot.main(["auf", "2700", *(["--rechner", "razer"] if fern else [])], naht=w) == 0
    aus = capsys.readouterr()
    text = aus.out + aus.err
    assert "Vorfahren-Kette unbekannt" in text
    assert "kein Eltern-Ticket auf GitHub (parent:null belegt)" in text
    assert "Handgriff:" not in text and "orca worktree set" not in text
    assert "python scripts/orca_ticket.py einhaengen" not in text
    assert not orca_calls(w, "worktree", "set")
    assert len(lesungen) == (2 if weg == "nachlauf" else 1)
    assert len(orca_calls(w, "agent", "launch")) == 1
    if fern:
        assert w.shows[("razer", ot.norm(kind["path"]))]["parentWorktreeId"] is None
    else:
        assert w.kind_eltern is None


# RED: 5444_2 prueft erfolgreiche zweite Aufloesung, nicht Fremd-/Kreis-Schutz
# nach erfolgreicher Eltern-Lesung. 5327_36 scheitert erst beim Set, nicht davor.
@pytest.mark.parametrize("fall", ["fremd", "kreis", "neuanlage-fremd"])
def test_5444_24_fremder_eintrag_im_zweiten_versuch(welt_5443, monkeypatch, capsys, fall):
    w = welt_5443
    w.github_parent = {"number": 3330}
    neu = fall == "neuanlage-fremd"
    eltern = w.eintrag(3330, "hans-mini" if neu else None)
    fremd = "fremd::X:/bestand"
    if not neu:
        pfad = w.basis_dir / "2700"
        pfad.mkdir(parents=True)
        w.ziele.append((pfad, "ticket/2700-test"))
        w.kind_eltern = fremd if fall == "fremd" else None
        if fall == "kreis":
            w.shows[(None, ot.norm(eltern["path"]))]["parentWorktreeId"] = "r::" + str(pfad)
    original_gh, original_orca = w.gh, w.orca
    lesungen = []

    def gh(*args, **kw):
        if args[:2] == ("issue", "view") and args[-1] == "number,parent":
            lesungen.append(args)
            if not neu and len(lesungen) == 1:
                raise ot.Abbruch("erste Eltern-Lesung kaputt")
        return original_gh(*args, **kw)

    def orca(*args, **kw):
        daten = original_orca(*args, **kw)
        if neu and args[:2] == ("worktree", "create"):
            w.shows[(None, ot.norm(w.basis_dir / "2700"))]["parentWorktreeId"] = fremd
        return daten

    monkeypatch.setattr(w, "gh", gh)
    monkeypatch.setattr(w, "orca", orca)
    assert ot.main(["auf", "2700"], naht=w) == 0
    aus = capsys.readouterr()
    text = aus.out + aus.err
    assert ("Kreis vermieden" if fall == "kreis" else "fremder Eltern-Verweis") in text
    assert "WARNUNG: Kind #2700" not in text
    assert "ohne Eltern-Eintrag" not in text and "noch nicht eingehaengt" not in text
    assert "python scripts/orca_ticket.py einhaengen 2700" not in text
    assert not orca_calls(w, "worktree", "set")
    assert len(lesungen) == (1 if neu else 2)
    assert len(orca_calls(w, "agent", "launch")) == 1
    if neu:
        assert w.shows[(None, ot.norm(w.basis_dir / "2700"))]["parentWorktreeId"] == fremd
    else:
        assert w.kind_eltern == (fremd if fall == "fremd" else None)


# --- #6243 SYS-VERZWEIGUNG-01: Manager steht oben, `## Rolle` im Ticket-Text verdeckt nichts ----------


def _manager_ordner_6243(w):
    """Bestandsordner mit echter Auftragsdatei der Rolle manager."""
    from scripts import ticket_sitzung
    ordner = w.basis_dir / "2700"
    ordner.mkdir(parents=True)
    w.ziele.append((ordner, "ticket/2700-neuer-bau-test"))
    ticket_sitzung._auftrag_schreiben(ordner, w.issue, SimpleNamespace(worktrees_dir=None, rolle="manager"))
    return ordner


def _ohne_eltern_6243(w, ausgabe):
    assert not orca_calls(w, "worktree", "set")
    for anlage in orca_calls(w, "worktree", "create"):
        assert "--no-parent" in anlage and "--parent-worktree" not in anlage
    for verboten in ("Starter nicht eingehaengt", "Kind nicht eingehaengt", "Handgriff: orca worktree set",
                     "Eltern nachgesetzt"):
        assert verboten not in ausgabe.out + ausgabe.err


@pytest.mark.parametrize("fall", ["oertlich", "titel", "wiederholung", "rechner"])
def test_6243_1_manager_steht_oben(welt_5327, capsys, fall):
    # Fehler: ein mit --rolle manager gestartetes Ticket haengt unter der startenden Sitzung.
    w = welt_5327
    w.kind_eltern = None
    args = (["auf", "--titel", "Neuer Manager", "--rolle", "manager"] if fall == "titel"
            else ["auf", "2700", "--rolle", "manager"])
    if fall == "rechner":
        args += ["--rechner", "razer"]
    assert ot.main(args, naht=w) == 0
    if fall == "wiederholung":
        assert ot.main(["auf", "2700"], naht=w) == 0
    _ohne_eltern_6243(w, capsys.readouterr())
    if fall == "rechner":
        befehl = orca_calls(w, "terminal", "create")[0]
        assert "'--rolle' 'manager'" in befehl[befehl.index("--command") + 1]
    else:
        nr = "2701" if fall == "titel" else "2700"
        assert len(orca_calls(w, "worktree", "create")) == 1
        assert "Starter-Ticket: #872\n" in (w.basis_dir / nr / "Auftrag.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("ort", ["local", "razer"])
def test_6243_2_manager_bestand_ohne_rollen_angabe_bleibt_oben(welt_5327, capsys, ort):
    # Fehler: `auf <nr>` ohne --rolle haengt den vorhandenen Manager-Ordner nachtraeglich ein.
    w = welt_5327
    w.kind_eltern = None
    args = ["auf", "2700"]
    if ort == "local":
        _manager_ordner_6243(w)
    else:
        w.fern_rolle = "manager"
        w.eintrag(2700, ort)
        args += ["--rechner", ort]
    assert ot.main(args, naht=w) == 0
    _ohne_eltern_6243(w, capsys.readouterr())


@pytest.mark.parametrize("fall", ["parent", "lineage", "eintrag-unlesbar", "github-unlesbar", "razer",
                                  "razer-laeuft"])
def test_6243_3_manager_mit_eltern_warnt_laut(welt_5327, monkeypatch, capsys, fall):
    # Fehler: Manager steht schon unter Eltern (GitHub oder Orca) und niemand erfaehrt es.
    w = welt_5327
    if fall == "razer-laeuft":
        # Ein Manager-Issue traegt keine Planer-Zeile: erst dann liest der Start den fernen Bestand.
        gh = w.gh
        monkeypatch.setattr(w, "gh", lambda *a: json.dumps(
            {"body": "", "parent": w.github_parent, "labels": [], "state": "OPEN"})
            if a[:2] == ("issue", "view") and a[-1] == "body,parent,labels,state" else gh(*a))
    w.github_parent = {"number": 3330}
    args = ["auf", "2700", "--rolle", "manager"]
    umgebung = ()
    if fall.startswith("razer"):
        ordner = w.eintrag(2700, "razer", parent="repo-razer::X:/starter")["path"]
        args += ["--rechner", "razer"]
        umgebung = ("--environment", "razer")
        w.fern_erreichbar = fall == "razer-laeuft"
        if w.fern_erreichbar:
            del args[2:4]                          # ohne --rolle: Rolle kommt aus dem fernen Bestand
            w.fern_rolle = "manager"
    else:
        ordner = str(_manager_ordner_6243(w))
        w.kind_eltern = None if fall == "lineage" else w.starter_wt
        if fall == "lineage":
            w.kind_lineage = {"parent": {"workspaceKey": "worktree:fremd::X:/oben"}}
        if fall == "eintrag-unlesbar":
            w.kind_eltern, w.kind_lineage = None, "kaputt"
        if fall == "github-unlesbar":
            w.parent_fehler = "gh kaputt"
    assert ot.main(args, naht=w) == 0
    ausgabe = capsys.readouterr()
    text = ausgabe.out + ausgabe.err
    assert "WARNUNG:" in text
    assert f"gh issue edit 2700 --repo {w.bau_repo()} --remove-parent" in text
    if fall == "github-unlesbar":
        assert "gh kaputt" in text and "unlesbar" in text
    else:
        assert "#3330" in text
    assert subprocess.list2cmdline(["orca", "worktree", "set", *umgebung, "--worktree", "path:" + ordner,
                                    "--no-parent"]) in text
    if fall == "eintrag-unlesbar":
        assert "Eltern-Eintrag" in text and "unlesbar" in text
    assert not orca_calls(w, "worktree", "set")
    assert "Starter nicht eingehaengt" not in text


@pytest.mark.parametrize("fall", ["erreichbar", "beleg"])
def test_6243_6_fern_rolle_einmal_gelesen(welt_5327, monkeypatch, capsys, fall):
    # Fehler: die ferne Rolle wird nicht oder ein zweites Mal gelesen und der Manager nicht erkannt.
    w = welt_5327
    w.fern_rolle = "manager"
    erreichbar = fall == "erreichbar"
    w.fern_erreichbar = erreichbar
    _5442_github(w, monkeypatch, body="Planer: #872" if erreichbar else "")
    if erreichbar:
        w.github_parent = {"number": 3330}
    ordner = w.eintrag(2700, "razer", parent="repo-razer::X:/starter" if erreichbar else None)["path"]
    lesungen = []
    original = ot.fern_lauf

    def fern(naht, umgebung, nr, funktionen, aufruf, ort, **kw):
        if aufruf.startswith("json.dumps(fern_bestand_vor_ort("):
            lesungen.append("bestand")
        elif aufruf.startswith("json.dumps([Naht().rolle(z.pfad)"):
            lesungen.append("rolle")
            if not erreichbar:
                raise ot.Abbruch("zweite Rollen-Lesung kaputt")
        return original(naht, umgebung, nr, funktionen, aufruf, ort, **kw)

    monkeypatch.setattr(ot, "fern_lauf", fern)
    assert ot.main(["auf", "2700", "--rechner", "razer"], naht=w) == 0
    ausgabe = capsys.readouterr()
    text = ausgabe.out + ausgabe.err
    assert lesungen == (["rolle"] if erreichbar else ["bestand"])
    assert not orca_calls(w, "worktree", "set")
    starts = orca_calls(w, "agent", "launch")
    if erreichbar:
        assert not starts
        assert "gh issue edit 2700 --repo Hans-Henschel/kalter-stern --remove-parent" in text
        assert subprocess.list2cmdline(["orca", "worktree", "set", "--environment", "razer", "--worktree",
                                        "path:" + ordner, "--no-parent"]) in text
    else:
        assert "Fern-Rolle nicht gelesen" not in text
        assert starts[0][starts[0].index("--prompt") + 1] == ot.sitzungs_prompt(
            "manager", "2700", w.issue["title"], ordner)


@pytest.mark.parametrize("eintrag", [True, False])
def test_6243_7_ferne_neuanlage_mit_klon_eintrag_warnt(welt_5327, monkeypatch, capsys, eintrag):
    # Fehler: ein alter Ziel-Klon legt den neuen Manager-Ordner unter den Klon und niemand erfaehrt es.
    w = welt_5327
    pfad = w.remote_klon + ".worktrees/2700"
    original = w.orca

    def orca(*args, **kw):
        daten = original(*args, **kw)
        if args[:2] == ("terminal", "create") and eintrag:
            w.shows[("razer", ot.norm(pfad))]["parentWorktreeId"] = "repo-razer::" + w.remote_klon
        return daten

    monkeypatch.setattr(w, "orca", orca)
    assert ot.main(["auf", "2700", "--rolle", "manager", "--rechner", "razer"], naht=w) == 0
    ausgabe = capsys.readouterr()
    text = ausgabe.out + ausgabe.err
    handgriff = subprocess.list2cmdline(["orca", "worktree", "set", "--environment", "razer", "--worktree",
                                         "path:" + pfad, "--no-parent"])
    assert (handgriff in text) is eintrag
    assert ("WARNUNG: Manager #2700" in text) is eintrag
    assert not orca_calls(w, "worktree", "set")


def test_6243_4_planer_unter_eltern_aus_anderem_repo_trotz_fernem_zwilling(welt_5327):
    # Absicherung (#867): der oertliche Eltern-Ordner eines anderen Repos gewinnt vor dem fernen Zwilling.
    w = welt_5327
    oertlich = w.eintrag(867)
    oertlich["repoId"] = "anderes-repo"
    w.eintrag(867, "razer")
    assert ot.main(["auf", "--titel", "Neuer Planer", "--eltern", "867", "--rolle", "planer"], naht=w) == 0
    assert create_eltern_5165(w) == "id:" + oertlich["id"]
    assert not orca_calls(w, "worktree", "set")


def test_6243_5_rolle_im_ticket_text(auf_welt, monkeypatch):
    # Fehler: `## Rolle` im Ticket-Text verdeckt die gesetzte Rolle in Auftrag.md.
    from scripts import sitzung_rolle, ticket_sitzung
    w = auf_welt
    w.issue["body"] = "Vorher\r\n\r\n## Rolle\r\nirgendwer\r\n\r\n## Rollen\r\n  ## Rolle\r\n## Rolle"
    assert ot.main(["auf", "2700", "--rolle", "planer"], naht=w) == 0
    text = (w.basis_dir / "2700" / "Auftrag.md").read_text(encoding="utf-8")
    assert sitzung_rolle.rolle_aus_auftragstext(text) == "planer"
    assert "Vorher\n\n### Rolle\nirgendwer\n\n## Rollen\n  ## Rolle\n### Rolle\n\n(Ticket #2700" in text
    # Zweite Sicherung: liest der Leser die Rolle nicht zurueck, wird nichts geschrieben.
    ordner = w.basis_dir / "2702"
    ordner.mkdir()
    monkeypatch.setattr(ticket_sitzung, "_ziel_text", lambda body: "## Rolle\nirgendwer")
    with pytest.raises(SystemExit, match="Rolle"):
        ticket_sitzung._auftrag_schreiben(ordner, w.issue, SimpleNamespace(worktrees_dir=None, rolle="planer"))
    assert not (ordner / "Auftrag.md").exists()


# --- #6418 AB-3: Schliessen ohne Einzelwort ----------------------------------------------------------------
# Die Welt (echte Halte-Tafel, echtes kleines Papier-Repo) kommt aus test_6418_beispiele; Import erst im Test,
# weil jene Datei diese importiert.

def _ab3_welt(tmp_path, monkeypatch):
    import test_6418_beispiele as b
    return b, b.Welt(tmp_path, monkeypatch)


def _ab3_ohne_ordner(welt):
    welt.target.rmdir()
    welt.ziele, welt.entry, welt.branch = [], False, False


def _ab3_ende_ohne_ordner(welt, nr, *mehr):
    return ot.main(["ende", "--ticket", str(nr), *mehr], naht=welt)


def _ab3_nichts_gewirkt(welt, nr):
    return (welt.zustand(nr), welt.schreibungen, welt.effects) == ("OPEN", [], [])


def _ab3_plan(welt, tmp_path, nr, text):
    """Bauplan fuer Ticket `nr` auf main im Ursprung des Papier-Repos."""
    import test_6418_beispiele as b
    ursprung = tmp_path / "papier-origin"
    from papier_pfade import VORHABEN_ROOT
    datei = ursprung / VORHABEN_ROOT / ("erfunden/%d-x/BAUPLAN_X.md" % nr)
    datei.parent.mkdir(parents=True, exist_ok=True)
    datei.write_text(text, encoding="utf-8")
    for args in (("add", "."), ("commit", "-q", "-m", "Plan %d" % nr)):
        p = b._git(ursprung, *args)
        assert p.returncode == 0, p.stderr


@pytest.mark.parametrize("ordner", [True, False], ids=["mit_ordner", "ohne_ordner"])
@pytest.mark.parametrize("ticket_zeile", [False, True], ids=["planer_zeile", "ticket_zeile"])
@pytest.mark.parametrize("fall", ["PLANER", "MIT_KINDERN", "NUR_HAUPTPLAN"])
def test_ab3_initiative_bleibt_offen(tmp_path, monkeypatch, capsys, fall, ticket_zeile, ordner):
    b, welt = _ab3_welt(tmp_path, monkeypatch)
    nr = getattr(b, fall)
    if nr != b.PLANER:
        welt.eintragen(nr, b.PLANER)
    if ticket_zeile:
        welt.kommentar(nr, "Halte-Tafel: abschluss=aus\nWortlaut Hans: „x“\nFundort: Chat")
    if not ordner:
        _ab3_ohne_ordner(welt)
    capsys.readouterr()

    code = welt.ende(nr) if ordner else _ab3_ende_ohne_ordner(welt, nr)

    fehler = capsys.readouterr().err
    assert code == 1 and _ab3_nichts_gewirkt(welt, nr), (code, welt.schreibungen, fehler)
    assert "ist eine Initiative" in fehler


@pytest.mark.parametrize("plan", [
    "# BAUPLAN — Welle\n\n**Stand:** 2027-01-01 · **Hauptplan:** [BAUPLAN_Y](BAUPLAN_Y.md)\n\n## Wellen\n",
    "# BAUPLAN — klein\n\n## Ziel-Karte\n\nentfällt, Stufe klein, weil erfunden\n",
], ids=["wellen_bauplan", "stufe_klein"])
def test_ab3_wellenplan_und_stufe_klein_schliessen(tmp_path, monkeypatch, capsys, plan):
    b, welt = _ab3_welt(tmp_path, monkeypatch)
    _ab3_plan(welt, tmp_path, b.FERTIG, plan)
    welt.eintragen(b.FERTIG, b.PLANER)
    assert welt.ende(b.FERTIG) == 0, capsys.readouterr().err
    assert welt.zustand(b.FERTIG) == "CLOSED"


@pytest.mark.parametrize("fall", ["abruf", "plan_ordner", "eltern_ansicht", "abnahme_seiten"])
def test_ab3_plan_ordner_unlesbar_bleibt_offen(tmp_path, monkeypatch, capsys, fall):
    b, welt = _ab3_welt(tmp_path, monkeypatch)
    welt.eintragen(b.FERTIG, b.PLANER)
    ursprung = tmp_path / "papier-origin"
    if fall == "abruf":
        assert b._git(welt.papier, "remote", "set-url", "origin", str(tmp_path / "weg")).returncode == 0
    elif fall == "plan_ordner":
        assert b._git(ursprung, "rm", "-r", "-q", "docs").returncode == 0
        assert b._git(ursprung, "commit", "-q", "--allow-empty", "-m", "leer").returncode == 0
    else:
        echt = welt.gh_prozess

        def kaputt(args, eingabe=None):
            args_text = " ".join(args)
            if fall == "eltern_ansicht" and "view %d --json number,state,parent" % b.PLANER in args_text:
                return 1, "", "Netz weg"
            if fall == "abnahme_seiten" and "contents?ref=abnahme" in args_text:
                return 1, "", "Netz weg"
            return echt(args, eingabe)

        monkeypatch.setattr(welt, "gh_prozess", kaputt)
        monkeypatch.setattr(ot_abnahme(), "gh_prozess", kaputt)
    capsys.readouterr()
    assert welt.ende(b.FERTIG) == 1
    assert welt.unberuehrt(b.FERTIG), welt.schreibungen
    assert "nicht prüfbar" in capsys.readouterr().err


def ot_abnahme():
    import abnahme_seite
    return abnahme_seite


@pytest.mark.parametrize("weg", ["mit_ordner", "ohne_ordner", "anderer_rechner"])
@pytest.mark.parametrize("eintrag", ["fehlt", "alte_bilanz"])
def test_ab3_ohne_eintrag_abbruch_vor_jeder_wirkung(tmp_path, monkeypatch, capsys, eintrag, weg):
    b, welt = _ab3_welt(tmp_path, monkeypatch)
    assert ot_abnahme().main(["text", str(b.PLANER), "--text", "Kopf"]) == 0
    if eintrag == "alte_bilanz":
        welt.eintragen(b.FERTIG, b.PLANER)
        welt.github.stand(welt.github.tickets[b.FERTIG], "FERTIG: neuere Fassung", kennung=999)
    capsys.readouterr()
    if weg == "anderer_rechner":
        _ab3_ohne_ordner(welt)
        with pytest.raises(ot.Abbruch) as exc:
            ot.fern_beenden_vor_ort(welt, str(b.FERTIG), None, False, "erfunden", ordnerlos_erlaubt=True)
        fehler = str(exc.value)
    else:
        if weg == "ohne_ordner":
            _ab3_ohne_ordner(welt)
        code = welt.ende(b.FERTIG) if weg == "mit_ordner" else _ab3_ende_ohne_ordner(welt, b.FERTIG)
        fehler = capsys.readouterr().err
        assert code == 1
    assert _ab3_nichts_gewirkt(welt, b.FERTIG), welt.schreibungen
    assert "abnahme_seite.py eintragen %d --seite %d" % (b.FERTIG, b.PLANER) in fehler


def test_ab3_aus_am_ticket_selbst_braucht_keinen_eintrag(tmp_path, monkeypatch, capsys):
    b, welt = _ab3_welt(tmp_path, monkeypatch)
    welt.kommentar(b.FERTIG, "Halte-Tafel: abschluss=aus\nWortlaut Hans: „x“\nFundort: Chat")
    assert welt.ende(b.FERTIG) == 0, capsys.readouterr().err
    assert welt.zustand(b.FERTIG) == "CLOSED"


@pytest.mark.parametrize("weg", ["hans_wort", "pruefen", "alle_pruefen", "geschlossen", "verworfen", "wegwerf"])
def test_ab3_andere_wege_unveraendert(tmp_path, monkeypatch, capsys, weg):
    """Ohne Eintrag, bei einer Initiative und unlesbarem Planer: diese Wege rufen die Pruefung nie, lesen weder den
    Planer noch eine Abnahme-Seite und werden vom Lesefehler nicht aufgehalten."""
    b, welt = _ab3_welt(tmp_path, monkeypatch)
    nr = b.NUR_HAUPTPLAN
    echt, planer_lesungen, tafel_lesungen = welt.gh_prozess, [], []

    def kaputt(args, eingabe=None):
        ziel = args[1] if args[0] == "api" else ""
        if re.search(r"/issues/%d(/|$)" % b.PLANER, ziel):
            planer_lesungen.append(ziel)
            return 1, "", "Netz weg"
        if re.search(r"/issues/%d(/|$)" % b.TAFEL, ziel):
            tafel_lesungen.append(ziel)
        if list(args[:2]) == ["issue", "list"]:
            return 0, json.dumps([{"number": nr}]), ""
        return echt(args, eingabe)

    def nie(*_args):
        raise AssertionError("AB-3-Pruefung auf fremdem Weg")

    monkeypatch.setattr(welt, "gh_prozess", kaputt)
    monkeypatch.setattr(ot, "ohne_wort_pruefen", nie)
    welt.zweig = "ticket/%d-test" % nr
    welt.ziele = [(welt.target, welt.zweig)]
    if weg in ("geschlossen", "wegwerf"):
        welt.github.tickets[nr].update(state="CLOSED", closedAt="2027-01-01T12:00:00Z")
    if weg == "wegwerf":
        monkeypatch.setattr(ot, "steuer_auf_hauptordner", contextlib.nullcontext)
        monkeypatch.setattr(ot, "raeum_liste_lesen", lambda pfad=None: [
            {"id": "O1", "mechanik": "orca-worktree-rm", "stellung": "raeumen", "wurzel": str(welt.target.parent)}])
        monkeypatch.setattr(ot, "orca_repo_wurzeln", lambda naht: {})
        monkeypatch.setattr(ot, "werkstuecke_pruefen", lambda naht, befund, *a, **kw: befund)
        assert ot.wegwerf(welt, ausfuehren=True)["kandidaten"] == 1
    elif weg == "verworfen":
        gesehen = []

        def ablegen(*_args, **kw):       # ab hier nur noch Git-Sicherung, die diese Welt nicht abbildet
            gesehen.append(kw["stellung"])
            raise ot.Abbruch("Ende der Probe")

        monkeypatch.setattr(ot, "verworfen_ablegen", ablegen)
        _ab3_ohne_ordner(welt)
        welt.branch, welt.ancestor = True, 1
        assert _ab3_ende_ohne_ordner(welt, nr, "--verworfen", "--hans-wort", "ja") == 1
        assert gesehen == ["an"]
    else:
        argumente = {"hans_wort": ["ende", "--ticket", str(nr), "--hans-wort", "ja"],
                     "pruefen": ["ende", "--ticket", str(nr), "--pruefen"],
                     "alle_pruefen": ["ende", "--alle-pruefen"],
                     "geschlossen": ["ende", "--ticket", str(nr), "--hans-wort", "ja"]}[weg]
        assert ot.main(argumente, naht=welt) == 0, capsys.readouterr().err
        assert welt.zustand(nr) == ("CLOSED" if weg in ("hans_wort", "geschlossen") else "OPEN")
    ausgabe = capsys.readouterr()
    assert tafel_lesungen, ausgabe.err                  # der Weg ist bis zur Stellung gekommen
    assert not planer_lesungen and "Planer" not in ausgabe.err + ausgabe.out
    assert not any("contents" in " ".join(a) for a in welt.github.aufrufe)
    if weg == "geschlossen":
        # Ohne Hans' Wort gilt beim Fortsetzen die Planer-Stufe: ist sie unlesbar, wird nichts geraeumt.
        welt.effects.clear()
        welt.target.mkdir(exist_ok=True)
        welt.entry = welt.branch = True
        assert ot.main(["ende", "--ticket", str(nr)], naht=welt) == 1
        assert planer_lesungen and welt.effects == [] and welt.target.is_dir()
        assert "Nächster Schritt" in capsys.readouterr().err


@pytest.mark.parametrize("ordner", [True, False], ids=["mit_ordner", "ohne_ordner"])
@pytest.mark.parametrize("fall", ["planer_semi_tafel_aus", "planer_aus_tafel_an", "kette_unlesbar"])
def test_ab3_zweiter_lauf_haelt_die_stellung_des_planers(tmp_path, monkeypatch, capsys, fall, ordner):
    """Fortsetzen eines geschlossenen Tickets ohne Hans' Wort: dieselbe Stellung wie beim Schliessen, nie die Tafel."""
    b, welt = _ab3_welt(tmp_path, monkeypatch)
    # Raeum-Gates offen, damit nur die Stellung das Loeschen verhindern kann. Bei `semi` am Planer sind sie zu:
    # so bleibt alles stehen, waehrend die Tafel (`aus`, ohne Gate) raeumen wuerde.
    gates = fall != "planer_semi_tafel_aus"
    monkeypatch.setattr(ot, "kern_raeum_orte_eingebaut", lambda pfad=None: gates)
    monkeypatch.setattr(ot, "o1_raeumen_freigegeben", lambda pfad=None: gates)
    tafel, planer = {"planer_semi_tafel_aus": ("aus", "semi"), "planer_aus_tafel_an": ("an", "aus"),
                     "kette_unlesbar": ("aus", "aus")}[fall]
    for nr, wert in ((b.TAFEL, tafel), (b.PLANER, planer)):
        welt.kommentar(nr, "Halte-Tafel: abschluss=%s\nWortlaut Hans: „x“\nFundort: Chat" % wert)
    welt.github.tickets[b.FERTIG].update(state="CLOSED", closedAt="2027-01-01T12:00:00Z")
    welt.zweig = "ticket/%d-test" % b.FERTIG
    welt.ziele = [(welt.target, welt.zweig)]
    if not ordner:
        _ab3_ohne_ordner(welt)
        welt.branch = True                          # ein Rest-Zweig, den der Lauf entfernen koennte
    if fall == "kette_unlesbar":
        echt = welt.gh_prozess

        def kaputt(args, eingabe=None):
            if args[0] == "api" and re.search(r"/issues/%d(/|$)" % b.PLANER, args[1]):
                return 1, "", "Netz weg"
            return echt(args, eingabe)

        monkeypatch.setattr(welt, "gh_prozess", kaputt)
    capsys.readouterr()

    code = welt.ende(b.FERTIG) if ordner else _ab3_ende_ohne_ordner(welt, b.FERTIG)

    ausgabe = capsys.readouterr()
    if fall == "planer_aus_tafel_an":
        # Seit Runde 6 gibt hier O1 (offene Raeum-Gates) das Raeumen frei, nicht `aus`: geschlossen + Planer `aus` = `an`.
        assert code == 0 and not welt.branch, (code, welt.effects, ausgabe.err)
        return
    # Protokoll-Zeile und Nachzug loeschen nichts.
    geraeumt = [e for e in welt.effects
                if e[0] not in ("protokoll", "marke", "board") and e[:3] != ("gh", "issue", "comment")]
    assert geraeumt == [] and welt.branch and welt.target.is_dir() == ordner, (welt.effects, ausgabe.err)
    if fall == "kette_unlesbar":
        assert code == 1 and "Nächster Schritt" in ausgabe.err
    else:
        assert code == 0 and "Kern-Einbau" in ausgabe.out + ausgabe.err


def test_ab3_an_beim_anderen_planer(tmp_path, monkeypatch, capsys):
    """Nicht eingetragen: bei `an` bricht der bestehende Weg ab, bevor Initiative oder Eintrag geprueft werden."""
    b, welt = _ab3_welt(tmp_path, monkeypatch)
    assert welt.ende(b.FREMD) == 1
    assert welt.unberuehrt(b.FREMD)
    fehler = capsys.readouterr().err
    assert "Hans' Wort" in fehler and "abnahme_seite.py" not in fehler
    assert not any("contents" in " ".join(a) for a in welt.github.aufrufe)
    assert welt.ende(b.FREMD, "--hans-wort", "ja") == 0
    assert welt.zustand(b.FREMD) == "CLOSED"


@pytest.mark.parametrize("fall", ["planer_an_tafel_aus", "planer_aus_tafel_an", "kette_unlesbar"])
def test_ab3_alt_ticket_sieht_den_planer(tmp_path, monkeypatch, capsys, fall):
    """Alt-Ticket aus ks-bau ohne Ordner: der Umschlag `_AltEndeNaht` reicht die Planer-Stufe durch."""
    b, welt = _ab3_welt(tmp_path, monkeypatch)
    tafel, planer = {"planer_an_tafel_aus": ("aus", "an"), "planer_aus_tafel_an": ("an", "aus"),
                     "kette_unlesbar": ("aus", "aus")}[fall]
    for nr, wert in ((b.TAFEL, tafel), (b.PLANER, planer)):
        welt.kommentar(nr, "Halte-Tafel: abschluss=%s\nWortlaut Hans: „x“\nFundort: Chat" % wert)
    welt.eintragen(b.FERTIG, b.PLANER)
    _ab3_ohne_ordner(welt)
    # Systemgrenzen des Alt-Wegs: Herkunft des Papier-Ordners, Weg-Beleg und Code-origin.
    echt_git = welt.git

    def git(*args, **kw):
        if args[:3] == ("remote", "get-url", "origin"):
            return SimpleNamespace(stdout="https://github.com/Hans-Henschel/kalter-stern.git", returncode=0)
        return echt_git(*args, **kw)

    monkeypatch.setattr(welt, "git", git)
    monkeypatch.setattr(ot, "_skript_weg", lambda naht: "ks-bau")
    monkeypatch.setattr(ot, "_ordnerlos_weg_befund", lambda *a, **kw: ("alt", False))
    monkeypatch.setattr(ot, "_code_origin_ohne_klon", lambda *a: "")
    monkeypatch.setattr(ot, "_gemergte_ticket_prs", lambda *a: [])
    monkeypatch.setattr(ot, "code_seite", lambda naht: SimpleNamespace(repo="erfunden/code"))
    huellen, echt_stellung = [], ot.abschluss_stellung

    def gemerkt(naht, nr, zustand):
        huellen.append(type(naht))
        return echt_stellung(naht, nr, zustand)

    monkeypatch.setattr(ot, "abschluss_stellung", gemerkt)
    if fall == "kette_unlesbar":
        echt = welt.gh_prozess

        def kaputt(args, eingabe=None):
            if args[0] == "api" and re.search(r"/issues/%d(/|$)" % b.PLANER, args[1]):
                return 1, "", "Netz weg"
            return echt(args, eingabe)

        monkeypatch.setattr(welt, "gh_prozess", kaputt)
    capsys.readouterr()

    code = _ab3_ende_ohne_ordner(welt, b.FERTIG)

    fehler = capsys.readouterr().err
    assert huellen == [ot._AltEndeNaht], fehler
    if fall == "planer_aus_tafel_an":
        assert code == 0 and welt.zustand(b.FERTIG) == "CLOSED", fehler
        return
    assert code == 1 and _ab3_nichts_gewirkt(welt, b.FERTIG), (welt.schreibungen, fehler)
    assert "Hans' Wort" in fehler and (fall != "kette_unlesbar" or "Netz weg" in fehler)


@pytest.mark.parametrize("fall", ["eingetragen", "ohne_eintrag", "initiative", "planer_an_tafel_aus",
                                  "geschlossen_ohne_o1"])
def test_ab3_umgeleitetes_ende_haelt_den_schliess_entscheid(tmp_path, monkeypatch, capsys, fall):
    """#6466 `ende_naht()`: aus ks-bau auf einen vorhandenen alten Ordner gilt derselbe Schliess-Entscheid."""
    b, welt = _ab3_welt(tmp_path, monkeypatch)
    nr = {"eingetragen": b.FERTIG, "ohne_eintrag": b.FERTIG, "initiative": b.NUR_HAUPTPLAN,
          "planer_an_tafel_aus": b.FREMD, "geschlossen_ohne_o1": b.FERTIG}[fall]
    if fall == "geschlossen_ohne_o1":         # Planer `aus`, Tafel `an`: ohne O1 bleibt der Ordner stehen
        monkeypatch.setattr(ot, "kern_raeum_orte_eingebaut", lambda pfad=None: False)
        monkeypatch.setattr(ot, "o1_raeumen_freigegeben", lambda pfad=None: False)
        welt.github.tickets[nr].update(state="CLOSED", closedAt="2027-01-01T12:00:00Z")
    elif fall == "ohne_eintrag":
        assert ot_abnahme().main(["text", str(b.PLANER), "--text", "Kopf"]) == 0
    else:
        welt.eintragen(nr, b.ANDERER_PLANER if nr == b.FREMD else b.PLANER)
    if fall == "planer_an_tafel_aus":
        welt.kommentar(b.TAFEL, "Halte-Tafel: abschluss=aus\nWortlaut Hans: „x“\nFundort: Chat")
    # Systemgrenzen der Umleitung: Skript aus ks-bau. Git ohne eigenen Ort zeigt dort aufs Papier-Repo; nur das
    # Plan-Lesen laeuft echt, alles andere bleibt die Ordner-Attrappe.
    echt_git = welt.git

    def git(*args, cwd=None, **kw):
        if args[:3] == ("remote", "get-url", "origin"):
            return SimpleNamespace(stdout="https://github.com/Hans-Henschel/kalter-stern.git", returncode=0)
        if args[0] == "for-each-ref":          # Ticket-Zweige im ks-bau-Klon: keine
            return SimpleNamespace(stdout="", stderr="", returncode=0)
        if args[0] in ("fetch", "ls-tree", "show"):
            return echt_git(*args, **({} if cwd is None else {"cwd": cwd}), **kw)
        return Fake.git(welt, *args, cwd=ot.ROOT if cwd is None else cwd, erlaubt=kw.get("erlaubt", (0,)))

    monkeypatch.setattr(welt, "git", git)
    monkeypatch.setattr(ot, "_skript_weg", lambda naht: "ks-bau")
    monkeypatch.setattr(ot, "_gemergte_ticket_prs", lambda *a: [])
    huellen, echt_pruefen = [], ot.pruefen

    def gemerkt(naht, *args, **kw):
        huellen.append(type(naht))
        return echt_pruefen(naht, *args, **kw)

    monkeypatch.setattr(ot, "pruefen", gemerkt)
    capsys.readouterr()

    code = welt.ende(nr)

    fehler = capsys.readouterr().err
    assert huellen and set(huellen) == {ot._AltEndeNaht}, (huellen, fehler)
    if fall == "eingetragen":
        assert code == 0 and welt.zustand(nr) == "CLOSED", fehler
        return
    if fall == "geschlossen_ohne_o1":
        assert code == 0 and welt.target.is_dir() and welt.branch, (code, welt.effects, fehler)
        assert not [e for e in welt.effects if e[0] in ("git", "orca")], welt.effects
        return
    assert code == 1 and welt.unberuehrt(nr), (code, welt.schreibungen, fehler)
    erwartet = {"ohne_eintrag": "abnahme_seite.py eintragen %d" % nr, "initiative": "ist eine Initiative",
                "planer_an_tafel_aus": "Hans' Wort"}[fall]
    assert erwartet in fehler


@pytest.mark.parametrize("ordner", [True, False], ids=["mit_ordner", "ohne_ordner"])
@pytest.mark.parametrize("zustand", ["OPEN", "CLOSED"])
@pytest.mark.parametrize("quelle", ["planer", "ticket", "tafel"])
@pytest.mark.parametrize("freigabe", [True, False], ids=["raeum_orte_frei", "raeum_orte_zu"])
def test_ab3_semi_raeumt_ohne_wort_nur_geschlossene_mit_freigabe(tmp_path, monkeypatch, capsys, quelle, zustand,
                                                                 ordner, freigabe):
    """`semi` ohne Hans' Wort: beim Schliessen wird nie geraeumt; ein geschlossenes Ticket nur unter O1."""
    b, welt = _ab3_welt(tmp_path, monkeypatch)
    monkeypatch.setattr(ot, "kern_raeum_orte_eingebaut", lambda pfad=None: freigabe)
    monkeypatch.setattr(ot, "o1_raeumen_freigegeben", lambda pfad=None: freigabe)
    nr = b.FERTIG
    if quelle == "tafel":
        nr = 7010                          # ohne Planer, damit die Tafel gilt
        welt.ticket(nr, None, bilanz=b.CHAT)
    ziel = {"planer": b.PLANER, "ticket": nr, "tafel": b.TAFEL}[quelle]
    welt.kommentar(ziel, "Halte-Tafel: abschluss=semi\nWortlaut Hans: „x“\nFundort: Chat")
    if zustand == "OPEN":
        welt.eintragen(nr, b.PLANER)
    else:
        welt.github.tickets[nr].update(state="CLOSED", closedAt="2027-01-01T12:00:00Z")
    welt.zweig = "ticket/%d-test" % nr
    welt.ziele = [(welt.target, welt.zweig)]
    orca_reste = []
    if not ordner:
        _ab3_ohne_ordner(welt)
        welt.branch = True                 # gelandeter Rest-Zweig
        rest = {"id": "repo-id::rest", "path": str(welt.target), "branch": "refs/heads/" + welt.zweig}
        monkeypatch.setattr(ot, "orca_eintrag_ohne_ordner", lambda *a: rest)
        monkeypatch.setattr(ot, "verworfen_vorpruefung", lambda *a, **kw: "")
        monkeypatch.setattr(ot, "_orca_rest_raeumen", lambda naht, n, eintrag, *a, **kw: orca_reste.append(eintrag))

    def lauf(*mehr):
        return welt.ende(nr, *mehr) if ordner else _ab3_ende_ohne_ordner(welt, nr, *mehr)

    capsys.readouterr()
    code = lauf()

    ausgabe = capsys.readouterr()
    assert code == 0 and welt.zustand(nr) == "CLOSED", ausgabe.err
    if zustand == "CLOSED" and freigabe:
        if ordner:
            assert not welt.target.is_dir(), (welt.effects, ausgabe.err)
        else:
            assert not welt.branch and len(orca_reste) == 1, (welt.effects, ausgabe.err)
        return
    geraeumt = [e for e in welt.effects
                if e[0] not in ("protokoll", "marke", "board") and e[:3] != ("gh", "issue", "comment")]
    assert geraeumt == [] and orca_reste == [] and welt.branch and welt.target.is_dir() == ordner, welt.effects
    grund = "semi: Loeschen braucht --hans-wort" if zustand == "OPEN" else "Kern-Einbau"
    assert grund in ausgabe.out + ausgabe.err
    if not ordner:                          # Gegenprobe: mit Hans' Wort raeumt derselbe Befehl
        assert lauf("--hans-wort", "ja") == 0, capsys.readouterr().err
        assert not welt.branch and len(orca_reste) == 1


def test_ab3_warnung_am_planer_stoppt_ende_nicht(tmp_path, monkeypatch, capsys):
    b, welt = _ab3_welt(tmp_path, monkeypatch)
    welt.kommentar(b.PLANER, "Halte-Tafel: h4=auss\nWortlaut Hans: „x“\nFundort: Chat")
    welt.eintragen(b.FERTIG, b.PLANER)
    capsys.readouterr()

    code = welt.ende(b.FERTIG)

    fehler = capsys.readouterr().err
    assert code == 0 and welt.zustand(b.FERTIG) == "CLOSED", fehler
    assert "WARNUNG Halte-Tafel: Planer #%d" % b.PLANER in fehler


def test_ab3_geaenderter_abschluss_stand_haelt_an(tmp_path, monkeypatch, capsys):
    """Derselbe Kommentar-Link, anderer Wortlaut: der Eintrag zeigt nicht mehr, was am Ticket steht."""
    b, welt = _ab3_welt(tmp_path, monkeypatch)
    welt.eintragen(b.FERTIG, b.PLANER)
    stand = next(k for k in welt.github.tickets[b.FERTIG]["comments"] if "Erfundene Lampe" in k["body"])
    stand["body"] = stand["body"].replace("Erfundene Lampe", "Erfundene Leuchte")
    capsys.readouterr()

    assert welt.ende(b.FERTIG) == 1
    assert welt.unberuehrt(b.FERTIG), welt.schreibungen
    assert "abnahme_seite.py eintragen %d" % b.FERTIG in capsys.readouterr().err
    welt.eintragen(b.FERTIG, b.PLANER)
    assert welt.ende(b.FERTIG) == 0, capsys.readouterr().err


@pytest.mark.parametrize("freigabe", [True, False], ids=["raeum_orte_frei", "raeum_orte_zu"])
def test_ab3_an_ohne_ordner_raeumt_nur_mit_freigabe(tmp_path, monkeypatch, capsys, freigabe):
    """Geschlossen, `an`, ohne Wort und ohne Ordner: Rest-Zweige fallen nur unter denselben Gates wie im Ordner-Weg."""
    b, welt = _ab3_welt(tmp_path, monkeypatch)
    monkeypatch.setattr(ot, "kern_raeum_orte_eingebaut", lambda pfad=None: freigabe)
    monkeypatch.setattr(ot, "o1_raeumen_freigegeben", lambda pfad=None: freigabe)
    welt.github.tickets[b.FREMD].update(state="CLOSED", closedAt="2027-01-01T12:00:00Z")
    welt.zweig = "ticket/%d-test" % b.FREMD
    _ab3_ohne_ordner(welt)
    welt.branch = True
    capsys.readouterr()

    assert _ab3_ende_ohne_ordner(welt, b.FREMD) == 0, capsys.readouterr().err

    assert welt.branch is not freigabe
    assert ("Kern-Einbau" in capsys.readouterr().out) is not freigabe


def test_ab3_semi_am_anderen_rechner_raeumt_nichts(tmp_path, monkeypatch):
    b, welt = _ab3_welt(tmp_path, monkeypatch)
    welt.kommentar(b.PLANER, "Halte-Tafel: abschluss=semi\nWortlaut Hans: „x“\nFundort: Chat")
    welt.eintragen(b.FERTIG, b.PLANER)
    welt.zweig = "ticket/%d-test" % b.FERTIG
    _ab3_ohne_ordner(welt)
    welt.branch = True

    text = ot.fern_beenden_vor_ort(welt, str(b.FERTIG), None, False, "erfunden", ordnerlos_erlaubt=True)

    assert welt.zustand(b.FERTIG) == "CLOSED" and welt.branch, welt.effects
    assert "semi: Loeschen braucht --hans-wort" in text


@pytest.mark.parametrize("ordner", [True, False], ids=["mit_ordner", "ohne_ordner"])
@pytest.mark.parametrize("zustand,freigabe", [("CLOSED", True), ("CLOSED", False), ("OPEN", False)],
                         ids=["zu_o1_frei", "zu_o1_zu", "offen_o1_zu"])
def test_ab3_geschlossen_unter_planer_aus_braucht_o1(tmp_path, monkeypatch, capsys, zustand, freigabe, ordner):
    """Planer `aus`, Tafel `an`, ohne Hans' Wort: ein schon geschlossenes Ticket wird nur unter O1 geraeumt; der erste
    Lauf auf ein offenes schliesst und raeumt wie gebaut."""
    b, welt = _ab3_welt(tmp_path, monkeypatch)
    monkeypatch.setattr(ot, "kern_raeum_orte_eingebaut", lambda pfad=None: freigabe)
    monkeypatch.setattr(ot, "o1_raeumen_freigegeben", lambda pfad=None: freigabe)
    if zustand == "OPEN":
        welt.eintragen(b.FERTIG, b.PLANER)
    else:
        welt.github.tickets[b.FERTIG].update(state="CLOSED", closedAt="2027-01-01T12:00:00Z")
    welt.zweig = "ticket/%d-test" % b.FERTIG
    welt.ziele = [(welt.target, welt.zweig)]
    if not ordner:
        _ab3_ohne_ordner(welt)
        welt.branch = True                 # gelandeter Rest-Zweig
    capsys.readouterr()

    code = welt.ende(b.FERTIG) if ordner else _ab3_ende_ohne_ordner(welt, b.FERTIG)

    ausgabe = capsys.readouterr()
    assert code == 0 and welt.zustand(b.FERTIG) == "CLOSED", ausgabe.err
    if zustand == "OPEN" or freigabe:
        assert not (welt.target.is_dir() if ordner else welt.branch), (welt.effects, ausgabe.err)
        return
    geraeumt = [e for e in welt.effects
                if e[0] not in ("protokoll", "marke", "board") and e[:3] != ("gh", "issue", "comment")]
    assert geraeumt == [] and (welt.target.is_dir() if ordner else welt.branch), welt.effects
    assert "Kern-Einbau" in ausgabe.out + ausgabe.err


@pytest.mark.parametrize("fall", ["kein_eltern", "anderer_fehler", "andere_404"])
def test_abp2_ende_ohne_eltern_folgt_der_tafel(tmp_path, monkeypatch, capsys, fall):
    """Fehler: die 404 von `/parent` wird im `ende`-Weg zum Abbruch. Echte `Naht`-Bindung (`gh`, `gebunden`,
    `ticket_sitzung._gh`); Attrappe ist nur der gh-Prozess."""
    import welle_merge
    b, welt = _ab3_welt(tmp_path, monkeypatch)
    nr = 7006
    welt.ticket(nr, None, bilanz=b.CHAT)
    welt.kommentar(b.TAFEL, "Halte-Tafel: abschluss=aus\nWortlaut Hans: „x“\nFundort: Chat")
    welt.eintragen(nr, b.PLANER)
    antwort = {
        "kein_eltern": (1, '{"message":"No parent issue found","documentation_url":"https://docs.github.com/rest/'
                           'issues/sub-issues#get-parent-issue","status":"404"}',
                        "gh: No parent issue found (HTTP 404)\n"),
        "anderer_fehler": (1, "", "gh: Server Error (HTTP 502)\n"),
        "andere_404": (1, '{"message":"Not Found","status":"404"}', "gh: Not Found (HTTP 404)\n"),
    }[fall]
    echt, rest, gefragt = welt.gh_prozess, welt._rest, []

    def gh_prozess(args, eingabe=None):
        if args[0] == "api" and args[1].endswith("/issues/%d/parent" % nr):
            gefragt.append(args[1])
            return antwort
        return echt(args, eingabe)

    def ohne_feld(nummer):                   # GitHub laesst das Feld bei Tickets ohne Eltern weg
        daten = rest(nummer)
        if daten["parent_issue_url"] is None:
            del daten["parent_issue_url"]
        return daten

    def run(args, **kw):
        assert args[0] == "gh-attrappe", args
        code, aus, fehler = welt.gh_prozess(args[1:])
        return SimpleNamespace(returncode=code, stdout=aus, stderr=fehler)

    monkeypatch.setattr(welt, "gh_prozess", gh_prozess)
    monkeypatch.setattr(welt, "_rest", ohne_feld)
    monkeypatch.setattr(welt, "gh", ot.Naht.gh.__get__(welt))
    welt._gh_original = welt.legacy._gh
    monkeypatch.setattr(welt.legacy, "subprocess", SimpleNamespace(**{**vars(subprocess), "run": run}))
    monkeypatch.setattr(welle_merge, "_gh_befehl", lambda: ["gh-attrappe"])
    capsys.readouterr()

    code = welt.ende(nr)

    fehler = capsys.readouterr().err
    assert gefragt, fehler
    if fall == "kein_eltern":
        assert code == 0, fehler
        assert welt.zustand(nr) == "CLOSED"
    else:
        assert code == 1 and welt.unberuehrt(nr), (code, welt.schreibungen, fehler)
        assert "issues/7006/parent" in fehler and "nichts geschlossen" in fehler


# --- #6593: Eltern-Ordner beim naechsten Vorfahren; nur GitHub/Orca sind Attrappen -------------------

def kette_6593(w, *nummern, planer=()):
    """GitHub-Eltern ueber #2700; nummern[0] ist das direkte Eltern-Ticket."""
    w.github_parent = {"number": nummern[0]}
    for kind, eltern in zip(nummern, [*nummern[1:], None]):
        w.tickets[kind] = {"parent": eltern, "labels": ["rolle:planer"] if kind in planer else []}


def gelesen_6593(w, nummer):
    return [c for c in w.calls if c == ("gh", "issue", "view", str(nummer), "--json", "number,parent,labels")]


# Fehler: Kind bleibt lose. Naechster: test_5165_3_kein_eltern_ordner endet genau beim direkten
# Eltern-Ticket und prueft keinen Vorfahren.
@pytest.mark.parametrize("mitte", [(), (3200,)])
@pytest.mark.parametrize("weg", ["auf", "rechner", "einhaengen", "titel"])
def test_6593_1_naechster_vorfahr_mit_ordner(welt_5327, welt_5443, capsys, weg, mitte):
    w = welt_5327
    kette_6593(w, 3330, *mitte, 3000, 2999)
    eltern = w.eintrag(3000)
    w.eintrag(2999)  # Ein hoeherer Ordner darf den naechsten nicht verdraengen.
    if weg == "einhaengen":
        w.eintrag(2700)
    args = {"auf": ["auf", "2700"], "rechner": ["auf", "2700", "--rechner", "hans-mini"],
            "einhaengen": ["einhaengen", "2700"],
            "titel": ["auf", "--titel", "Neuer Bau", "--eltern", "3330"]}[weg]
    assert ot.main(args, naht=w) == 0
    if weg in ("auf", "titel"):
        assert create_eltern_5165(w) == "id:" + eltern["id"]
    else:
        s = sets_5327(w)[0]
        assert s[s.index("--parent-worktree") + 1] == "id:" + eltern["id"]
    ausgabe = capsys.readouterr()
    text = ausgabe.out + ausgabe.err
    # Inhalt statt Wortlaut: eine HINWEIS-Zeile nennt die uebersprungenen und die genommene Nummer.
    zeilen = [z for z in text.splitlines() if all(f"#{n}" in z for n in (3330, *mitte, 3000))]
    assert len(zeilen) == 1 and zeilen[0].startswith("HINWEIS:")


# Fehler: bei unklarer Lage wird trotzdem ein Vorfahr eingehaengt. Naechster:
# test_5443_4_laute_ausgaenge_ohne_set prueft nur das direkte Eltern-Ticket.
@pytest.mark.parametrize("fall", ["rechner", "sichtgrenze", "mehrere", "github"])
def test_6593_2_unklar_wird_nicht_geraten(welt_5327, welt_5443, monkeypatch, capsys, fall):
    w = welt_5327
    kette_6593(w, 3330, 3200, 3000)
    w.eintrag(2700)
    if fall == "mehrere":
        w.eintrag(3000, "hans-mini")
        w.eintrag(3000, "razer")
    else:
        w.eintrag(3000)
    if fall == "rechner":
        w.hosts["razer"] = []
        w.host_fehler["razer"] = "offline"
    elif fall == "github":
        w.tickets[3200] = ot.Abbruch("gh Testfehler")
    elif fall == "sichtgrenze":
        w.hosts["razer"] = []
        original = w.orca

        def orca(*args, **kw):
            data = original(*args, **kw)
            if args[:2] == ("worktree", "list") and "--environment" not in args:
                data["hostScope"]["omittedHostSelectors"] = []
            return data
        monkeypatch.setattr(w, "orca", orca)
    assert ot.main(["einhaengen", "2700"], naht=w) == 1
    assert not sets_5327(w)
    err = capsys.readouterr().err
    assert "#3330" in err and "nichts gesetzt" in err
    grund = {"rechner": "nicht einsehbar (razer:", "sichtgrenze": "feste Sichtgrenze",
             "mehrere": "Vorfahr #3000: mehrere Eltern-Ordner",
             "github": "Vorfahr #3200 auf GitHub nicht lesbar: gh Testfehler"}[fall]
    assert grund in err


# Fehler: Suche laeuft ueber den Planer oder die Repo-Grenze hinaus oder endlos. Naechster:
# test_5443_4 (eltern-fehlt) hat keine Vorfahren-Kette.
@pytest.mark.parametrize("fall", ["planer", "ohne-planer", "kreis"])
def test_6593_3_planer_ist_die_grenze(welt_5327, welt_5443, capsys, fall):
    w = welt_5327
    w.eintrag(2700)
    if fall == "planer":
        kette_6593(w, 3330, 3200, 3000, planer=(3200,))
        w.eintrag(3000)
    else:
        kette_6593(w, 3330, 3200)
        if fall == "kreis":
            w.tickets[3200]["parent"] = 3330
    assert ot.main(["einhaengen", "2700"], naht=w) == 1
    assert not sets_5327(w)
    assert "Eltern-Ordner #3330 fehlt im einsehbaren Bestand" in capsys.readouterr().err
    assert len(gelesen_6593(w, 3330)) == len(gelesen_6593(w, 3200)) == 1


# Fehler: Kind bleibt nach dem Start seiner Initiative beim Planer. Naechster:
# test_5327_3_fremde_verweise_bleiben kennt keinen erlaubten Vorfahren-Ordner.
@pytest.mark.parametrize("mitte", [(), (3200,)])
@pytest.mark.parametrize("fall", ["lokal", "kind-fern", "start-fern"])
def test_6593_4_spaeter_start_holt_kinder(welt_5327, welt_5443, capsys, fall, mitte):
    w = welt_5327
    kette_6593(w, *mitte, 3000, planer=(3000,))
    w.tickets[2700] = {"parent": w.github_parent["number"], "labels": []}
    planer = w.eintrag(3000)
    kinder_5327(w, 5188, 5189)
    host = "hans-mini" if fall == "kind-fern" else None
    kinder = [w.eintrag(n, host, **({"lineage": {"parent": {"workspaceKey": "worktree:" + planer["id"]}}}
                                    if host else {"parent": planer["id"]})) for n in (5188, 5189)]
    args = ["auf", "2700"] + (["--rechner", "hans-mini"] if fall == "start-fern" else [])
    assert ot.main(args, naht=w) == 0
    assert "Kinder eingehaengt: #5188, #5189" in capsys.readouterr().out
    for kind in kinder:
        assert not zeigt_auf_6593(w, host, kind, planer)
    assert len(gelesen_6593(w, 2700)) == 1  # Vorfahren-Wahl hoechstens einmal je Start.


# Fehler: ein von Hand gesetzter Eintrag wird beim spaeten Start ueberschrieben. Naechster:
# test_5327_3 hat keine Vorfahren-Kette, also keinen erlaubten Ordner neben dem fremden.
@pytest.mark.parametrize("fall", ["parent", "lineage", "parent-planer", "lineage-planer",
                                  "pid-anderer-rechner", "selbst-planer"])
def test_6593_5_fremder_eintrag_bleibt_beim_spaeten_start(welt_5327, welt_5443, capsys, fall):
    w = welt_5327
    kette_6593(w, 3000, planer=(3000,))
    w.tickets[2700] = {"parent": 3000, "labels": ["rolle:planer"] if fall == "selbst-planer" else []}
    planer = w.eintrag(3000)
    kinder_5327(w, 5188)

    def verweis(ziel):
        return {"parent": {"workspaceKey": "worktree:" + ziel}}

    pid, lineage = {"parent": ("fremd::eins", None), "lineage": (None, verweis("fremd::eins")),
                    "parent-planer": ("fremd::eins", verweis(planer["id"])),
                    "lineage-planer": (planer["id"], verweis("fremd::eins")),
                    "pid-anderer-rechner": (planer["id"], None),
                    "selbst-planer": (planer["id"], None)}[fall]
    host = "hans-mini" if fall == "pid-anderer-rechner" else None
    kind = w.eintrag(5188, host, parent=pid, lineage=lineage)
    vorher = dict(w.shows[(host, ot.norm(kind["path"]))])
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert not sets_5327(w) and w.shows[(host, ot.norm(kind["path"]))] == vorher
    assert "anderer Verweis unveraendert: #5188" in capsys.readouterr().out


def verweis_6593(host, ziel):
    """Eltern-Eintrag auf `ziel`, wie Orca ihn fuer oertliche bzw. ferne Kinder fuehrt."""
    return ({"lineage": {"parent": {"workspaceKey": "worktree:" + ziel["id"]}}} if host
            else {"parent": ziel["id"]})


def zeigt_auf_6593(w, host, kind, ziel):
    stand = w.shows[(host, ot.norm(kind["path"]))]
    # json.dumps auch fuer die Id: sonst verfehlt der Vergleich Windows-Pfade.
    return json.dumps(ziel["id"])[1:-1] in json.dumps([stand["parentWorktreeId"], stand["crossStoreLineage"]])


# Fehler: nur der heute naechste Ordner gilt als voriger; der Planer-Eintrag bleibt stehen, sobald
# dazwischen ein Ticket einen Ordner bekam. Naechster: test_6593_4 hat nur einen Vorfahren-Ordner.
@pytest.mark.parametrize("fall", ["lokal", "kind-fern", "vorfahr-unklar"])
def test_6593_6_start_von_oben_nach_unten(welt_5327, welt_5443, capsys, fall):
    w = welt_5327
    kette_6593(w, 3330, 3000, planer=(3000,))
    w.tickets[2700] = {"parent": 3330, "labels": []}
    planer = w.eintrag(3000)
    w.eintrag(3330)
    kinder_5327(w, 5188)
    host = "hans-mini" if fall == "kind-fern" else None
    kind = w.eintrag(5188, host, **verweis_6593(host, planer))
    if fall == "vorfahr-unklar":
        w.tickets[3000] = ot.Abbruch("gh Testfehler")
    assert ot.main(["auf", "2700"], naht=w) == 0
    ausgabe = capsys.readouterr()
    if fall == "vorfahr-unklar":
        assert not sets_5327(w) and zeigt_auf_6593(w, host, kind, planer)
        assert "Vorfahren-Ordner ueber #2700 nicht bestimmt" in ausgabe.out + ausgabe.err
    else:
        assert "Kinder eingehaengt: #5188" in ausgabe.out
        assert not zeigt_auf_6593(w, host, kind, planer)


# Fehler: das Kind selbst kommt nicht vom eigenen Vorfahren weg (`fremd`). Naechster:
# test_6593_4 haengt Kinder nur beim Start des Eltern-Tickets um.
@pytest.mark.parametrize("weg", ["einhaengen", "auf", "rechner"])
def test_6593_7_kind_zieht_selbst_um(welt_5327, welt_5443, capsys, weg):
    w = welt_5327
    kette_6593(w, 3330, 3000, planer=(3000,))
    planer = w.eintrag(3000)
    eltern = w.eintrag(3330)
    host = "hans-mini" if weg == "rechner" else None
    if weg == "auf":  # Bestand: Git fuehrt den Ordner, Auftrag.md liegt, keine Sitzung laeuft.
        p = w.basis_dir / "2700"
        p.mkdir(parents=True)
        (p / "Auftrag.md").write_text("# Auftrag\n", encoding="utf-8")
        w.ziele = [(p, "ticket/2700-test")]
        kind = {"path": str(p)}
        w.shows[(None, ot.norm(p))] = {"id": "r::" + str(p), "path": str(p), "repoId": "repo-1",
                                       "parentWorktreeId": planer["id"], "crossStoreLineage": None}
    else:
        kind = w.eintrag(2700, host, **verweis_6593(host, planer))
    args = {"einhaengen": ["einhaengen", "2700"], "auf": ["auf", "2700"],
            "rechner": ["auf", "2700", "--rechner", "hans-mini"]}[weg]
    assert ot.main(args, naht=w) == 0
    ausgabe = capsys.readouterr()
    assert "fremder Eltern-Verweis" not in ausgabe.out + ausgabe.err
    assert len(sets_5327(w)) == 1
    assert zeigt_auf_6593(w, host, kind, eltern) and not zeigt_auf_6593(w, host, kind, planer)


# Fehler: die Nummer eines Eltern-Tickets aus fremdem Repo wird im eigenen gesucht. Naechster:
# test_6593_2 kennt nur Eltern im eigenen Repo.
@pytest.mark.parametrize("weg", ["auf", "einhaengen"])
def test_6593_8_eltern_ticket_aus_anderem_repo(welt_5327, welt_5443, capsys, weg):
    w = welt_5327
    w.github_parent = {"number": 3330, "url": "https://github.com/fremd/anderes/issues/3330"}
    w.eintrag(3330)  # Gleiche Nummer im eigenen Repo: nicht das Eltern-Ticket.
    if weg == "einhaengen":
        w.eintrag(2700)
    assert ot.main([weg, "2700"], naht=w) == (1 if weg == "einhaengen" else 0)
    assert not sets_5327(w)
    if weg == "auf":
        assert "--parent-worktree" not in orca_calls(w, "worktree", "create")[0]
    ausgabe = capsys.readouterr()
    assert "#3330 liegt in anderem Repo (fremd/anderes)" in ausgabe.out + ausgabe.err
