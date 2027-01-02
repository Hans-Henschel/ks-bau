"""W-KSBAU-6 B′7.3 (Ticket #5032): Vorgabe `ks-bau`, Fern-Weg, Messlauf-Geruest A2, Bindung der Ketten-Aufrufer.

Abhaengigkeiten: scripts/ticket_sitzung.py (ticket_weg, _wartet_abgleich, _zu_hans_abgleich), scripts/orca_ticket.py
(starten, fern_beenden), scripts/wartet_marke.py, scripts/zu_hans.py, scripts/ks_bau_a2_lauf.py,
.github/workflows/ks-bau-a2-messung.yml, .claude/settings.json (nur gelesen).
Neue Faehigkeiten oder Park-Punkte: leer. Netzaufrufe: leer (gh ist ein Ersatzprogramm).
"""
import ast
import json
import os
import re
import shutil
import subprocess
import sys
from types import SimpleNamespace
from pathlib import Path

import pytest
import yaml

import ks_bau_lauf_messung as lm
import ks_bau_strace_auswertung as aw
import ticket_sitzung as ts
import wartet_marke
import welle_merge as wm
import wurzeln
import zu_hans
from start_hilfe import verborgen_kwargs
from scripts import orca_ticket as ot
from test_orca_ticket import FakeAuf, FakeB2Auf, orca_calls

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Echte Huellen, bash-Schritte und Hook-Kerne belegen Exit-Codes und Startnachweis; ein Fake wuerde sie nur behaupten",
    zustaendig="ticket-4610 (W-KSBAU-6 B′7.5)",
)


class _Messlauf:
    """Der Import des Messlauf-Skripts geschieht erst im Test, der es braucht: fehlt es, scheitern genau diese Tests."""

    def __getattr__(self, name):
        import ks_bau_a2_lauf
        return getattr(ks_bau_a2_lauf, name)


a2 = _Messlauf()


@pytest.fixture(autouse=True)
def _messlatte_ergebnis_aus_dem_exit(monkeypatch):
    """V7-Begruendung (U3 a9): `lauf` bewertet jetzt die Ergebnis-Datei der Messlatte selbst (fehlt sie, ist der Lauf nicht
    messbar, T7-38). Die Fake-Runner dieser Datei pruefen Hooks, Ablage und Form und liefern nur einen Exit-Code; der
    Fixture schreibt dafuer die Ergebnis-Datei, die zu diesem Exit gehoert (0 gruen, 1 dynamisch rot, sonst Exit 2).
    Die Bewertung selbst bleibt unveraendert und ist in tests/test_wksbau6_b7_u3.py (T7-38, T7-39a) gemessen."""
    import ks_bau_a2_lauf as modul
    echt = modul.messen_bewerten

    def mit_datei(ergebnis, art="messen", rc=None):
        if isinstance(ergebnis, (str, Path)) and rc is not None:      # kein echter Messlatte-Lauf in dieser Datei
            teil = {"exit_code": rc if rc in (0, 2, 3) else 0, "rote_arten": {}, "information": {}, "nicht_messbar_gruende": {}}
            bericht = dict(teil, exit_code=rc) if art == "zaehler" else {
                "exit_code": rc, "statisch": teil, "dynamisch": {"exit_code": 1 if rc == 1 else 0 if rc == 0 else rc}}
            Path(ergebnis).parent.mkdir(parents=True, exist_ok=True)
            Path(ergebnis).write_text(json.dumps(bericht), encoding="utf-8")
        return echt(ergebnis, art=art, rc=rc)

    monkeypatch.setattr(modul, "messen_bewerten", mit_datei)


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "ks-bau-a2-messung.yml"
SETTINGS = ROOT / ".claude" / "settings.json"
TICKET_REPO = "Hans-Henschel/kalter-stern"


# ------------------------------------------------------------------ (a) Vorgabe

def test_vorgabe_ist_ks_bau_ohne_umgebung_und_bei_leerem_wert(monkeypatch):
    """T7-1: ohne Schalter und bei leerem Wert gilt `ks-bau`; `alt` bleibt ausdruecklich waehlbar; Tippfehler laut."""
    monkeypatch.delenv("KS_TICKET_WEG", raising=False)
    assert ts.TICKET_WEG_VORGABE == "ks-bau"
    assert ts.ticket_weg() == "ks-bau"
    monkeypatch.setenv("KS_TICKET_WEG", "")
    assert ts.ticket_weg() == "ks-bau"
    monkeypatch.setenv("KS_TICKET_WEG", "alt")
    assert ts.ticket_weg() == "alt"
    for falsch in ("xyz", "Ks-Bau"):
        monkeypatch.setenv("KS_TICKET_WEG", falsch)
        with pytest.raises(SystemExit) as exc:
            ts.ticket_weg()
        text = str(exc.value.code)
        assert repr(falsch) in text and "alt" in text and "ks-bau" in text


def test_auf_ohne_schalter_legt_ks_bau_und_papier_an(tmp_path, monkeypatch):
    """T7-2: ohne Schalter entstehen der Ticket-Ordner aus dem Klon und der Papier-Baum; nichts aus dem Hauptordner."""
    w = FakeB2Auf(tmp_path, monkeypatch)
    monkeypatch.delenv("KS_TICKET_WEG", raising=False)       # nach dem Fake: er setzt `alt`, hier gilt die Vorgabe
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert w.repo_aufrufe[0] == (w.klon, True)
    ziele = [c[c.index("--repo") + 1] for c in orca_calls(w, "worktree", "create")]
    assert ziele == ["id:repo-ks-bau"]                       # kein create fuer das Repo des Hauptordners
    assert [c for c in w.log if c[0] == "anlage"] == [("anlage", "kalter-stern")]
    assert len(w.unterlaeufe) == 1 and w.unterlaeufe[0][0] == w.haupt
    assert "## Papier" in (w.basis_dir / "2700" / "Auftrag.md").read_text(encoding="utf-8")
    assert not (w.ablage / "ks-bau" / "2700").exists()


def _alt_protokoll(wurzel, monkeypatch, *, konstante, umgebung):
    """Ein `auf 2700` in eigener Wegwerf-Welt; gibt das Aufruf-Protokoll (Pfade der Welt ersetzt) und die Repo-Lesungen."""
    wurzel.mkdir()
    w = FakeAuf(wurzel, monkeypatch)
    monkeypatch.setattr(ts, "TICKET_WEG_VORGABE", konstante)
    if umgebung is None:                                     # nach dem Fake: er setzt selbst `alt`
        monkeypatch.delenv("KS_TICKET_WEG", raising=False)
    else:
        monkeypatch.setenv("KS_TICKET_WEG", umgebung)
    repos = []
    monkeypatch.setattr(w, "repo_id", lambda *a, **k: repos.append((a, k)) or "repo-1")
    assert ot.main(["auf", "2700"], naht=w) == 0
    protokoll = [tuple(str(x).replace(str(wurzel), "<welt>") for x in c) for c in (*w.calls, *w.log)]
    return w, protokoll, repos


def test_auf_mit_alt_ist_der_alte_pfad(tmp_path, monkeypatch):
    """T7-3: `KS_TICKET_WEG=alt` aus der UMGEBUNG ergibt das Aufruf-Protokoll des alten Stands. Scharf gestellt (R2-Fund):
    Konstante `ks-bau` + Umgebung `alt` ist gleich Konstante `alt` + keine Umgebung; wuerde `auf` die Umgebung
    uebergehen oder die Konstante an anderer Stelle lesen, waeren beide Protokolle verschieden."""
    w, mit_umgebung, repos = _alt_protokoll(tmp_path / "a", monkeypatch, konstante="ks-bau", umgebung="alt")
    assert repos == [((), {})]
    create = orca_calls(w, "worktree", "create")[0]
    assert create[create.index("--repo") + 1] == "id:repo-1"
    assert not [c for c in w.calls if c[:2] == ("git", "fetch")]
    assert "## Papier" not in (w.basis_dir / "2700" / "Auftrag.md").read_text(encoding="utf-8")
    _w2, nur_konstante, repos2 = _alt_protokoll(tmp_path / "b", monkeypatch, konstante="alt", umgebung=None)
    assert repos2 == repos
    assert mit_umgebung == nur_konstante and mit_umgebung
    # Gegenprobe (der Vergleich hat Zaehne): Konstante `ks-bau` ohne Umgebung ist ein anderer Weg
    try:
        _w3, ks_bau, _r3 = _alt_protokoll(tmp_path / "c", monkeypatch, konstante="ks-bau", umgebung=None)
    except (Exception, SystemExit):                          # Abbruch des ks-bau-Wegs ohne Klon ist ebenso verschieden
        ks_bau = None
    assert ks_bau != mit_umgebung


# ------------------------------------------------------------------ (b) Fern-Weg

class _Ende(BaseException):
    """Beendet den Fern-Ablauf am `terminal create`, nachdem der Befehl erfasst ist."""


class _FernNaht:
    """Erfasst den Befehl des Fern-Terminals; sonst nur das Noetigste, damit der Ablauf bis dorthin kommt."""

    def __init__(self):
        self.befehle = []

    # V7: Fern-Lauf prueft jetzt Commit und Repo vor Versand; nur Systemgrenzen ersetzen.
    # T7-74: neue lesende Herkunftsabfrage; diese Alt-Welt ist kalter-stern.
    # Keine Assertion entfaellt: unbekannte Git-Aufrufe bleiben verboten.
    def git(self, *args, **kwargs):
        if args == ("remote", "get-url", "origin"):
            return SimpleNamespace(stdout="https://github.com/Hans-Henschel/kalter-stern.git")
        assert args == ("merge-base", "HEAD", "origin/main")
        return SimpleNamespace(stdout="a" * 40)

    # Vor der Fern-Anlage liest die Planer-Zuordnung jetzt das frische Issue.
    def gh(self, *args):
        if (len(args) == 5 and args[:2] == ("issue", "view")
                and isinstance(args[2], str) and args[2].isdigit()
                and args[3:] == ("--json", "body,parent,labels,state")):
            return json.dumps({"body": "", "parent": None, "labels": [], "state": "OPEN"})
        raise AssertionError(f"unerwarteter GitHub-Aufruf: {args}")

    def grundkopie_pfad(self, projekt):
        # V7 #6080: Start darf ordnerlos den Weg lesen; beide Repo-Orte sind Naht-Eingaben.
        assert projekt in ("ks-bau", "kalter-stern")
        return "C:/fern/klon"

    def papier_soll(self, nr):
        # V4 #6080: dieser reine Fern-Fake hat keinen lokalen Weg-Beleg; Ziel prueft selbst.
        raise ot.Abbruch("Weg am Aufrufer nicht bestimmbar")

    def repo_id(self, pfad=None, **kwargs):
        assert not kwargs.get("anlegen")
        return "repo-test"

    def orca(self, *args, zeit=None):
        if zeit is not None:
            assert args[:2] == ("worktree", "list") and zeit == ot.MARKEN_FREMD_ZEIT_S
        if args[:2] == ("terminal", "create"):
            self.befehle.append(args[args.index("--command") + 1])
            raise _Ende()
        if args[:2] == ("worktree", "list"):
            return {"truncated": False, "hostScope": {"omittedHostIds": []}, "worktrees": []}
        if args[:2] == ("agent", "list"):
            return {}                                    # `agenten_aus` ist im Test ersetzt
        if args[:2] == ("repo", "list"):
            # #6080: lesende Klon-Auswahl, keine Wirkung ersetzt.
            return {"repos": [{"id": "bau", "path": "C:/fern/klon", "gitRemoteIdentity":
                               {"canonicalKey": ot.KS_BAU_KENNUNG}}]}
        raise ot.Abbruch("nicht benoetigt: %r" % (args,))


def test_fern_weg_mit_alt_reicht_den_schalter_an_den_fern_rechner(monkeypatch):
    """R2-Fund 5 (Plan Beispiel 2: Rueckweg je Aufruf). Am Fern-Rechner ist kuenftig `ks-bau` die Vorgabe; ohne
    ausdrueckliche Weitergabe legte `auf --rechner` dort bei `KS_TICKET_WEG=alt` ein ks-bau-Ticket an (und `ende` laese
    den falschen Weg). Gefangen: der Fern-Befehl traegt den geprueften Wert nicht."""
    monkeypatch.setenv("KS_TICKET_WEG", "alt")
    monkeypatch.setattr(ot, "eltern_selektor", lambda *a, **k: (_ for _ in ()).throw(ot.Abbruch("kein Eltern-Beleg")))
    monkeypatch.setattr(ot, "agenten_aus", lambda *a, **k: None)
    zuweisung = "$env:KS_TICKET_WEG = 'alt'; "

    starten = _FernNaht()
    args = ot.argparse.Namespace(rechner="razer", nr="9506", rolle=None)
    with pytest.raises(_Ende):
        ot.fern_starten(starten, args, "sess-x", "ticket", klon="C:/fern/klon")
    assert len(starten.befehle) == 1 and zuweisung in starten.befehle[0]
    assert starten.befehle[0].index(zuweisung) < starten.befehle[0].index("python scripts/orca_ticket.py")

    beenden = _FernNaht()
    args = ot.argparse.Namespace(rechner="razer", ticket="9506", hans_wort="schliessen", pruefen=False)
    # #6080: Klon-Naht nimmt nun Repo-Kennung/Snapshot an.
    monkeypatch.setattr(ot, "klon_pfad", lambda *a: "C:/fern/klon")
    with pytest.raises(_Ende):
        ot.fern_beenden(beenden, args)
    # B′7.5a (Umschreibung von T7-4): nur `auf` traegt die Zuweisung; `ende` traegt keinen Schalter,
    # der Zielrechner erkennt den Weg am Ticket-Ordner.
    assert len(beenden.befehle) == 1 and "KS_TICKET_WEG" not in beenden.befehle[0]
    assert "python -c" in beenden.befehle[0]


class _FernNahtTerminalFehler(_FernNaht):
    """Wie `_FernNaht`, aber die Terminal-Anlage scheitert laut (Abbruch): `fern_beenden` druckt dann den Ersatz-Befehl."""

    def orca(self, *args, zeit=None):
        if args[:2] == ("terminal", "create"):
            self.befehle.append(args[args.index("--command") + 1])
            raise ot.Abbruch("Terminal-Anlage gescheitert")
        return super().orca(*args, zeit=zeit)


def test_fern_ersatz_befehle_tragen_den_schalter(monkeypatch):
    """T7-29 (R3-Fund cr-8, Plan Beispiel 2: „dann entsteht ein Ordner aus `kalter-stern` wie vor B′7 und kein
    Papier-Ordner“). Gefangen: die gedruckten Ersatz-Befehle fuer `auf` (`fern_ersatz`, beide Fassungen) tragen
    den Schalter nicht; am Fern-Rechner (Vorgabe `ks-bau`) legte der von Hand ausgefuehrte Befehl ein
    ks-bau-Ticket an, obwohl `alt` verlangt war. B′7.5a: der Ersatz von `ende` traegt den Schalter nicht mehr
    (der Zielrechner erkennt den Weg am Ticket-Ordner, T7-85)."""
    monkeypatch.setenv("KS_TICKET_WEG", "alt")
    # (1) lokal angemeldet: PowerShell
    monkeypatch.setattr(ot, "lade_rechner", lambda pfad=None: {})
    lokal = ot.fern_ersatz("9", "sess-1", None, "razer", "C:/fern/klon")
    zuweisung = "$env:KS_TICKET_WEG = 'alt'; "
    assert zuweisung + "python scripts/orca_ticket.py auf 9" in lokal, lokal
    # (2) ssh: cmd.exe, kein Leerzeichen vor `&&` (sonst trueg der Wert ein Leerzeichen)
    monkeypatch.setattr(ot, "lade_rechner", lambda pfad=None: {"razer": {"fern_zugang": "u@h"}})
    ssh = ot.fern_ersatz("9", "sess-1", None, "razer", "C:/fern/klon")
    assert 'ssh u@h "set KS_TICKET_WEG=alt&& cd C:/fern/klon && python scripts/orca_ticket.py auf 9' in ssh, ssh
    # (3) `fern_beenden`
    monkeypatch.setattr(ot, "agenten_aus", lambda *a, **k: None)
    # #6080: Klon-Naht nimmt nun Repo-Kennung/Snapshot an.
    monkeypatch.setattr(ot, "klon_pfad", lambda *a: "C:/fern/klon")
    args = ot.argparse.Namespace(rechner="razer", ticket="9506", hans_wort="schliessen", pruefen=False)
    with pytest.raises(ot.Abbruch) as fehler:
        ot.fern_beenden(_FernNahtTerminalFehler(), args)
    text = str(fehler.value)
    # B′7.5a (T7-29, Umschreibung): der Ersatz-Befehl von `ende` traegt den Schalter nicht mehr;
    # am Ziel erkennt der Zielrechner den Weg am Ticket-Ordner.
    assert zuweisung + "python scripts/orca_ticket.py ende --ticket 9506" not in text, text
    assert "python scripts/orca_ticket.py ende --ticket 9506" in text, text
    # der Wert folgt dem gepruefen Schalter, nicht einer Festschreibung (Ersatz von `auf`, unveraendert)
    monkeypatch.setenv("KS_TICKET_WEG", "ks-bau")
    assert "KS_TICKET_WEG=ks-bau&& cd" in ot.fern_ersatz("9", "sess-1", None, "razer", "C:/fern/klon")


def _liest_umgebung(pfad):
    """Alle Stellen, die `KS_TICKET_WEG` aus der Umgebung lesen (kein Text in Meldungen)."""
    muster = re.compile(r"(environ\.get|getenv|environ\[|environ\.pop|environ\.setdefault)\s*\(?\s*[\"']KS_TICKET_WEG")
    treffer = []
    for datei in sorted((ROOT / pfad).rglob("*")):
        if datei.suffix not in (".py", ".sh") or "_archive" in datei.parts or "__pycache__" in datei.parts:
            continue
        for nr, zeile in enumerate(datei.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if muster.search(zeile):
                treffer.append((datei.relative_to(ROOT).as_posix(), nr))
    return treffer


def test_umgebung_ks_ticket_weg_wird_nur_in_ticket_weg_gelesen():
    """T7-5 (gruene Absicherung): genau ein Lese-Treffer, in `ticket_sitzung.ticket_weg()`."""
    treffer = _liest_umgebung("scripts")
    assert [t[0] for t in treffer] == ["scripts/ticket_sitzung.py"], treffer
    quelle = (ROOT / "scripts" / "ticket_sitzung.py").read_text(encoding="utf-8").splitlines()
    ab = max(i for i, z in enumerate(quelle, 1) if z.startswith("def ticket_weg"))
    assert ab < treffer[0][1] < ab + 4


# ------------------------------------------------------------------ (d) Messlauf-Geruest A2

def _workflow_text():
    # Der Mess-Workflow gehoert nur zum Haus ks-bau.
    if not WORKFLOW.is_file() and not (ROOT / "ks-bau-haus-eigen.txt").is_file():
        pytest.skip("bewusst: Mess-Workflow ist Haus-eigen und liegt nur in ks-bau (Plan W-KSBAU-6 B7.5)")
    assert WORKFLOW.is_file(), "Workflow fehlt: %s" % WORKFLOW
    return WORKFLOW.read_text(encoding="utf-8")


def test_a2_workflow_form():
    """T7-6: GitHub-Linux fest, strace mit -y, nur Lese-Recht, zwei Jobs, keine eigene Stoppuhr."""
    text = _workflow_text()
    # Wirkung steht im Code, nicht im Kopf-Kommentar (der nennt die verbotenen Namen, um sie zu verbieten).
    code = "\n".join(z for z in text.splitlines() if not z.lstrip().startswith("#"))
    assert code.count("runs-on: ubuntu-latest") == 2
    for verboten in (lm.SH_MUSTER, "vars.KS_RUNNER", "timeout-minutes", "secrets."):
        assert verboten not in code, verboten
    assert "strace -f -y -e trace=%file" in code
    daten = yaml.safe_load(text)
    assert daten["permissions"] == {"contents": "read"}
    assert set(daten["jobs"]) == {"mess", "koeder"}
    ausloeser = daten.get("on", daten.get(True))
    assert "workflow_dispatch" in ausloeser and ausloeser["push"]["branches"] == ["a2messung/**"]
    for job in daten["jobs"].values():
        assert job["runs-on"] == "ubuntu-latest"
        schritte = "\n".join(s.get("run", "") for s in job["steps"])
        # semgrep: feste Version, Pruefung vor dem Lauf unter strace
        assert re.search(r"pip\"?\s+install[^\n]*semgrep==%s\b" % re.escape(a2.SEMGREP_VERSION), schritte)
        assert schritte.index("semgrep --version") < schritte.index("strace -f -y")
    assert "Quelle" in text.split("\njobs:")[0] and a2.SEMGREP_VERSION in text.split("\njobs:")[0]


def _schritt(daten, job, teil):
    treffer = [s for s in daten["jobs"][job]["steps"] if teil in s.get("name", "")]
    assert len(treffer) == 1, (job, teil, [s.get("name") for s in daten["jobs"][job]["steps"]])
    return treffer[0]


def test_a2_workflow_auswertung_verschluckt_keinen_exit(tmp_path):
    """R2-Fund 1 (Plan B′7.4): „bei Exit 2 (Protokoll leer, `ptrace` verweigert, gekuerzter Pfad) gilt A2 als
    'nicht messbar', nie als gruen“. Gefangen: ein Fehlercode vor `| tee` geht unter der Standard-Shell verloren, und
    ein roter Messlauf-Schritt liess Auswertung und Positiv-Kontrolle ausfallen."""
    daten = yaml.safe_load(_workflow_text())
    assert daten["defaults"]["run"]["shell"] == "bash"          # Workflow-Ebene: `bash -eo pipefail`
    for name, job in daten["jobs"].items():
        assert "defaults" not in job, name                      # kein Job uebersteuert die Shell
        for schritt in job["steps"]:
            assert "shell" not in schritt, (name, schritt.get("name"))
    for job, teile in (("mess", ("Auswertung",)), ("koeder", ("Auswertung", "Positiv-Kontrolle"))):
        for teil in teile:
            assert _schritt(daten, job, teil)["if"] == "${{ !cancelled() }}", (job, teil)
    # Nachgestellt: die Pipe-Schritte unter `bash -eo pipefail` (so ruft GitHub `shell: bash` auf), mit einem
    # scheiternden Auswerter (`false` statt Python): der Schritt endet rot; ohne pipefail endete er gruen.
    bash = shutil.which("bash")
    assert bash, "Begruendung: ohne bash laesst sich das Pipe-Verhalten nicht nachstellen"
    # V7-Begruendung (U3): zwei neue Schritte tragen `| tee` ("Klon-Stand" je Job, Teil einer Klammer ohne Auswerter) und der
    # Zaehler-Stand-Schritt ist ein Pipe-Schritt mit Auswerter; gezaehlt werden nur Zeilen, die ein klon/scripts-Programm pipen.
    pipe_zeilen = [(s["name"], z) for j in daten["jobs"].values() for s in j["steps"]
                   for z in s.get("run", "").splitlines() if "| tee" in z and "klon/scripts" in z]
    assert len(pipe_zeilen) == 4                  # Mess-Auswertung, Zaehler-Stand, Koeder-Auswertung, Positiv-Kontrolle
    env = dict(os.environ, RUNNER_TEMP=tmp_path.as_posix(), GITHUB_WORKSPACE=tmp_path.as_posix(),
               KOEDER="/ks-koeder-werkstatt-x", KS_PY="false")
    for name, zeile in pipe_zeilen:
        text = zeile.replace("python3 ", "false ")
        gut = subprocess.run([bash, "-eo", "pipefail", "-c", text], env=env, capture_output=True, **verborgen_kwargs())
        assert gut.returncode != 0, name
        schlecht = subprocess.run([bash, "-c", text], env=env, capture_output=True, **verborgen_kwargs())
        assert schlecht.returncode == 0, name                   # Gegenprobe: ohne pipefail ginge der Fehlercode verloren


def _erlaubt_werte(schritt):
    return re.findall(r'--erlaubt\s+"([^"]+)"', schritt["run"])


def test_a2_workflow_erlaubt_nur_klon_beispiel_und_eigene_werkzeug_venvs():
    """T7-28 (R3-Fund cr-7, Plan E7-6: „das Nullkriterium wird nicht abgeschwaecht“). `langsmith` im Test-venv traegt
    `_runtime` im Dateinamen; die Teilwort-Muster des Auswerters treffen es. Gefangen: kein ausdrueckliches `--erlaubt`
    fuer die im Job angelegten Werkzeug-venvs; oder zu weit (`$RUNNER_TEMP`, der Koeder); oder die Muster geaendert."""
    daten = yaml.safe_load(_workflow_text())
    klon, beispiel = "$GITHUB_WORKSPACE/klon", "$RUNNER_TEMP/beispiel"
    soll = {"mess": {klon, beispiel, "$RUNNER_TEMP/ks-venv", "$RUNNER_TEMP/semgrep-venv", "$RUNNER_TEMP/semgrep-bin"},
            "koeder": {klon, "$RUNNER_TEMP/ks-venv", "$RUNNER_TEMP/semgrep-venv", "$RUNNER_TEMP/semgrep-bin"}}
    for job, erwartet in soll.items():
        schritt = next(s for s in daten["jobs"][job]["steps"] if s.get("name") == "Auswertung")
        werte = _erlaubt_werte(schritt)
        assert set(werte) == erwartet and len(werte) == len(erwartet), (job, werte)
        assert not any(w.rstrip("/") in ("$RUNNER_TEMP", "$GITHUB_WORKSPACE", "$HOME", "/") for w in werte), (job, werte)
        assert "$KOEDER" not in " ".join(werte)
        angelegt = "\n".join(s.get("run", "") for s in daten["jobs"][job]["steps"])
        for w in werte:
            if w.endswith(("-venv", "-bin")):
                assert 'mkdir -p "%s"' % w in angelegt or 'venv "%s"' % w in angelegt, (job, w)   # nur Eigenes
    # Die Muster bleiben, der Auswerter wertet unveraendert: ohne `--erlaubt` trifft das Paket, mit ihm nicht.
    assert "_runtime" in aw.STANDARD_MUSTER and "kalter-stern" in aw.STANDARD_MUSTER
    venv = "/home/runner/work/_temp/ks-venv"
    zeile = ('4711 openat(AT_FDCWD</>, "%s/lib/python3.12/site-packages/langsmith/_runtime/x.py", O_RDONLY) = 3<%s/x>'
             % (venv, venv))
    ohne = aw.auswerten(iter([zeile]), ["/home/runner/work/ks/klon"], aw.STANDARD_MUSTER, "/ks-koeder-werkstatt-abcd")
    assert len(ohne["treffer"]) == 1 and ohne["exit_code"] == 1
    mit = aw.auswerten(iter([zeile]), ["/home/runner/work/ks/klon", venv], aw.STANDARD_MUSTER, "/ks-koeder-werkstatt-abcd")
    assert mit["treffer"] == [] and mit["exit_code"] == 0


def test_a2_workflow_installiert_test_pakete_und_legt_papiere_im_papier_ort_ab(tmp_path):
    """R2-Funde 3 und 4 ( Plan E7-6: „`python scripts/papier_check.py` gegen den Beispiel-Ordner“). Gefangen: der
    Mess-Job startet pytest ohne Test-Pakete, und die Probe-Papiere lagen nicht am Papier-Ort, sodass `papier_check.py`
    0 Papiere pruefte und trotzdem bestand."""
    daten = yaml.safe_load(_workflow_text())
    mess = [s for s in daten["jobs"]["mess"]["steps"]]
    namen = [s.get("name", "") for s in mess]
    pakete = next(s for s in mess if "Test-Pakete" in s.get("name", ""))["run"]
    assert "requirements-ci-hosted.txt" in pakete and "pywin32|windows-curses" in pakete
    assert "pip" in pakete and "-r " in pakete
    semgrep = next(s for s in mess if "semgrep" in s.get("name", ""))["run"]
    assert 'semgrep-venv' in semgrep and 'ks-venv' not in semgrep   # semgrep verdraengt keine Paketstaende
    assert 'ks-venv' in pakete and 'semgrep' not in pakete
    lauf = next(i for i, s in enumerate(mess) if "Messlauf" in s.get("name", ""))
    assert namen.index(next(n for n in namen if "Test-Pakete" in n)) < lauf
    bilden = next(i for i, s in enumerate(mess) if "Probe-Papieren" in s.get("name", ""))
    assert bilden < lauf and " beispiel " in mess[bilden]["run"]          # der Unterbefehl legt sie am Papier-Ort ab
    assert "$KS_PY" in mess[lauf]["run"]                                   # der Lauf nimmt den Interpreter mit den Paketen
    assert not [s for s in daten["jobs"]["koeder"]["steps"] if "Test-Pakete" in s.get("name", "")]
    # Der Unterbefehl legt die Papiere dort ab, wo `papier_check.py` aktive Papiere sucht
    quelle = ROOT / "tests" / "fixtures" / "bauplaene_testdaten"
    assert list(quelle.glob("*.md"))
    beispiel = tmp_path / "beispiel"
    assert a2.main(["beispiel", "--quelle", str(quelle), "--ziel", str(beispiel)]) == 0
    ort = beispiel / Path(wurzeln.REL_VORHABEN)
    assert sorted(p.name for p in ort.glob("*.md")) == sorted(p.name for p in quelle.glob("*.md"))
    assert a2.papiere_zaehlen(str(beispiel)) == len(list(quelle.glob("*.md")))
    pruefer = subprocess.run([sys.executable, str(ROOT / "scripts" / "papier_check.py")],
                             env=dict(os.environ, KS_PAPIER_ROOT=str(beispiel), PYTHONUTF8="1", PYTHONIOENCODING="utf-8"),
                             capture_output=True, text=True, encoding="utf-8", cwd=str(ROOT),
                             **verborgen_kwargs())
    assert pruefer.returncode == 0, pruefer.stdout + pruefer.stderr
    assert re.search(r"\b%d aktive Docs\b" % a2.papiere_zaehlen(str(beispiel)), pruefer.stdout), pruefer.stdout
    # 0 Papiere sind nie „bestanden“: Unterbefehl und Messlauf enden mit Exit 2, ohne eine Probe zu starten
    leer = tmp_path / "leer"
    leer.mkdir()
    assert a2.main(["beispiel", "--quelle", str(leer), "--ziel", str(tmp_path / "ohne")]) == 2

    def nie(probe, env):
        raise AssertionError("keine Probe ohne Probe-Papiere: %r" % (probe["name"],))
    assert a2.lauf("mess", str(tmp_path / "klon"), beispiel=str(tmp_path / "ohne"), runner=nie, settings=SETTINGS,
                   semgrep_pruefer=lambda: None, ergebnis=tmp_path / "e.json") == 2


def test_messlauf_koeder_setzt_beide_einstellungen(tmp_path):
    """T7-7: Koeder-Job: beide Einstellungen auf den Koeder; Mess-Job: nur der Beispiel-Ordner; Koeder nie erlaubt."""
    klon, beispiel = str(tmp_path / "klon"), str(tmp_path / "beispiel")
    koeder = a2.koeder_pfad("abcd1234")
    assert koeder == "/ks-koeder-werkstatt-abcd1234"
    zufall = a2.koeder_pfad()
    assert re.fullmatch(r"/ks-koeder-werkstatt-[0-9a-f]{8}", zufall)
    k = a2.umgebung("koeder", klon, koeder=koeder)
    assert k["KS_MAIN_ROOT"] == koeder and k["KS_PAPIER_ROOT"] == koeder and k["CLAUDE_PROJECT_DIR"] == klon
    assert k["KS_SYSTEM_ORT"].startswith(a2.hook_ablage("koeder", klon) + "/")
    m = a2.umgebung("mess", klon, beispiel=beispiel)
    assert m["KS_PAPIER_ROOT"] == beispiel and m["CLAUDE_PROJECT_DIR"] == klon
    assert m["KS_MAIN_ROOT"] is None                          # None = aus der Umgebung entfernen
    assert m["KS_SYSTEM_ORT"].startswith(a2.hook_ablage("mess", klon, beispiel) + "/")
    for job, kw in (("mess", dict(beispiel=beispiel)), ("koeder", dict())):
        erlaubt = a2.erlaubt_praefixe(job, klon, **kw)
        assert klon in erlaubt
        assert not any(aw.darunter(koeder, normal) or normal == koeder for normal in erlaubt)
    with pytest.raises(ValueError):
        a2.umgebung("koeder", klon)                           # ohne Koeder kein Koeder-Lauf
    with pytest.raises(ValueError):
        a2.umgebung("mess", klon)


def test_positivkontrolle_zaehlt_ein_treffer(tmp_path):
    """T7-8: ein Zugriff auf den Koeder-Pfad ergibt `Treffer: 1`, Exit 1; fehlt der Zugriff, bricht die Kontrolle ab."""
    koeder = a2.koeder_pfad("abcd1234")
    protokoll = tmp_path / "kontrolle.strace"
    protokoll.write_text("\n".join(a2.kontrolle_zeilen(koeder)) + "\n", encoding="utf-8")
    code, text = a2.kontrolle_bewerten(protokoll, koeder, [str(tmp_path)])
    assert code == 0 and "Treffer: 1" in text and "Exit: 1" in text
    leer = tmp_path / "ohne.strace"
    leer.write_text('1 openat(AT_FDCWD</x>, "/usr/lib/x", O_RDONLY) = 3</usr/lib/x>\n', encoding="utf-8")
    code, text = a2.kontrolle_bewerten(leer, koeder, [])
    assert code != 0 and "Positiv-Kontrolle" in text


def _erwartete_hooks():
    daten = json.loads(SETTINGS.read_text(encoding="utf-8"))
    return sorted((ereignis, h["command"]) for ereignis, gruppen in daten["hooks"].items()
                  for gruppe in gruppen for h in gruppe["hooks"])


def test_messlauf_ruft_jeden_konfigurierten_hook_mit_argumenten_und_ereignis_json(tmp_path):
    """T7-15: Aufrufliste aus `.claude/settings.json` erzeugt; CLAUDE_PROJECT_DIR = Klon; je Art eine Eingabe-JSON."""
    klon = str(tmp_path / "klon")
    aufrufe = a2.hook_aufrufe(SETTINGS)
    assert sorted((a["ereignis"], a["befehl"]) for a in aufrufe) == _erwartete_hooks()
    assert any("--werkzeug claude" in a["befehl"] for a in aufrufe) and any("--start" in a["befehl"] for a in aufrufe)
    for a in aufrufe:
        eingabe = json.loads(a["eingabe"])
        assert eingabe["hook_event_name"] == a["ereignis"]
        if a["ereignis"] == "PreToolUse":
            assert eingabe["tool_name"] and "tool_input" in eingabe
        if a["ereignis"] == "UserPromptSubmit":
            assert eingabe["prompt"]
    # der Lauf startet jeden Eintrag mit seinem Befehl, seiner Eingabe und CLAUDE_PROJECT_DIR = Klon (nie die Quelle)
    gestartet = []

    def runner(probe, env):
        gestartet.append((probe, env))
        return probe["erwartet"]                              # R3: der Popup-Waechter lehnt mit Exit 2 ab (erwartet)
    assert a2.lauf("koeder", klon, koeder=a2.koeder_pfad("abcd1234"), runner=runner, settings=SETTINGS,
                   semgrep_pruefer=lambda: None, ergebnis=tmp_path / "e.json") == 0
    assert json.loads((tmp_path / "e.json").read_text(encoding="utf-8"))["exit"] == 0
    hooks = [(p["ereignis"], p["argv"][-1], p["eingabe"]) for p, _e in gestartet if p["art"] == "hook"]
    assert sorted((e, b) for e, b, _x in hooks) == _erwartete_hooks()
    assert all(json.loads(x)["hook_event_name"] == e for e, _b, x in hooks)
    assert all(env["CLAUDE_PROJECT_DIR"] == klon and str(ROOT) not in env["CLAUDE_PROJECT_DIR"]
               for _p, env in gestartet)
    assert all(p["cwd"] == klon for p, _e in gestartet)
    # V7-Begruendung (U3 a9): ein roter Zaehler mit allen Arten gemessen ist die offene Grenze (Exit 0, T7-38); rot macht den
    # Lauf nun ein Hook mit Exit != 0 (test_messlauf_hook_fehler_ist_nie_gruen)
    assert a2.lauf("koeder", klon, koeder=a2.koeder_pfad("abcd1234"), settings=SETTINGS, semgrep_pruefer=lambda: None,
                   runner=lambda p, e: 1 if p["art"] == "hook" else p["erwartet"]) == 1
    # eine Ereignisart ohne Beispiel-Eingabe ist ein lauter Fehler, nie ein Weglassen
    fremd = tmp_path / "settings.json"
    fremd.write_text(json.dumps({"hooks": {"PostToolUse": [{"hooks": [{"type": "command", "command": "x"}]}]}}),
                     encoding="utf-8")
    with pytest.raises(ValueError, match="PostToolUse"):
        a2.hook_aufrufe(fremd)


def test_messlauf_hook_fehler_ist_nie_gruen(tmp_path):
    """R2-Fund 2 (Plan E7-6): „Exit != 0 eines Hook-Skripts ist kein Treffer, aber ein Befund, nie gruen durch
    Weglassen“ (Abnahme B′7.4: „`messen` ohne roten Befund“).

    Begruendungszeile V7: der bisherige Test T7-15 verlangte bei Hook-Exit 2 Gesamt-Exit 0; das verschluckte den Befund
    und widerspricht dem Plan-Satz. Er verlangt jetzt Exit 1 (Hook Exit != 0) bzw. 2 (Hook lief nicht: 126/127, negativ,
    nicht startbar); die Pruefung wird strenger, nicht schwaecher. Gefangen: ein Hook mit Exit != 0 liess den Lauf gruen."""
    klon = str(tmp_path / "klon")
    koeder = a2.koeder_pfad("abcd1234")

    def lauf(rc_hook, ziel="hook-02", ergebnis=None):
        gestartet = []

        def runner(probe, env):
            gestartet.append(probe["name"])
            if probe["name"] == ziel:
                if isinstance(rc_hook, BaseException):
                    raise rc_hook
                return rc_hook
            return probe["erwartet"]
        pfad = tmp_path / ("e%s.json" % len(list(tmp_path.glob("e*.json"))))
        code = a2.lauf("koeder", klon, koeder=koeder, settings=SETTINGS, semgrep_pruefer=lambda: None,
                       runner=runner, ergebnis=pfad)
        return code, gestartet, json.loads(pfad.read_text(encoding="utf-8"))
    alle = [p["name"] for p in a2.proben("koeder", klon, koeder=koeder, settings=SETTINGS)]
    ziel = next(n for n in alle if n.startswith("hook-02-"))
    for rc_hook, erwartet in ((0, 0), (1, 1), (2, 1), (3, 1), (126, 2), (127, 2), (-9, 2), (OSError("kein bash"), 2)):
        code, gestartet, daten = lauf(rc_hook, ziel=ziel)
        assert code == erwartet, (rc_hook, code)
        assert gestartet == alle, rc_hook                       # alle Proben laufen zu Ende, auch nach dem Hook
        assert daten["exit"] == erwartet and len(daten["proben"]) == len(alle), rc_hook
    # Rangfolge: nicht gelaufen (2) geht vor Befund (1) geht vor gruen (0), auch ueber mehrere Proben
    # V7-Begruendung (U3 a9): Exit 1 der Messlatte ist mit allen Arten gemessen die offene Grenze (Exit 0), kein Befund mehr
    code, _g, daten = lauf(1, ziel=alle[0])
    assert code == 0
    code, _g, daten = lauf(1, ziel=ziel)                        # roter Hook
    assert code == 1
    assert a2.lauf("koeder", klon, koeder=koeder, settings=SETTINGS, semgrep_pruefer=lambda: None,
                   runner=lambda p, e: 127 if p["name"] == ziel else 2 if p["art"] == "hook" else 0) == 2


def _hook_probe(klon, koeder, teil):
    return next(p for p in a2.proben("koeder", klon, koeder=koeder, settings=SETTINGS)
                if p["art"] == "hook" and teil in p["argv"][-1])


def test_messlauf_erwartete_waechter_ablehnung_ist_kein_befund(tmp_path):
    """T7-26 (R3-Fund cr-1, Plan E7-6: „einer passenden Ereignis-Eingabe je Hook-Art“). `popup_block.sh` lehnt
    `RemoteTrigger` absichtlich mit Exit 2 ab (H9); der Vergleich auf Exit 0 machte jeden Messlauf rot. Gefangen: kein
    `erwartet` je Aufruf, oder ein Vergleich, der die Ablehnung (2) und einen durchgewinkten RemoteTrigger (0) nicht trennt."""
    klon = str(tmp_path / "klon")
    koeder = a2.koeder_pfad("abcd1234")
    menge = a2.proben("koeder", klon, koeder=koeder, settings=SETTINGS)
    haken = [p for p in menge if p["art"] == "hook"]
    assert all("erwartet" in p for p in menge)
    assert {p["erwartet"] for p in menge if p["art"] != "hook"} == {0}
    ausnahmen = [p for p in haken if p["erwartet"] != 0]
    assert len(ausnahmen) == 1 and ausnahmen[0]["erwartet"] == 2 and "popup_block.sh" in ausnahmen[0]["argv"][-1]
    assert a2.ERWARTETER_EXIT_AUSNAHMEN["popup_block.sh"][1]               # benannte Ausnahme mit Grund im Code
    # V7: Hans 2026-12-29 H8/H9: RemoteTrigger statt AskUserQuestion als Sperrprobe;
    # jede Abweichung bleibt Befund, kein Verlust der Exit-/Fehler-Zusicherungen.
    # Die Beispiel-Eingabe ist wirklich H9; der echte Kern lehnt mit 2 ab, git status nicht.
    popup = _hook_probe(klon, koeder, "popup_block.sh")
    assert json.loads(popup["eingabe"])["tool_name"] == "RemoteTrigger"
    env = dict(os.environ, CLAUDE_PROJECT_DIR=str(ROOT))
    kern = ROOT / "scripts" / "hooks" / "popup_block.py"
    echt = subprocess.run([sys.executable, str(kern)], input=popup["eingabe"], text=True, env=env, capture_output=True,
                         **verborgen_kwargs())
    assert echt.returncode == 2, echt.stderr
    bash_eingabe = json.dumps({"tool_name": "Bash", "tool_input": {"command": "git status"}})
    assert subprocess.run([sys.executable, str(kern)], input=bash_eingabe, text=True, env=env,
                          capture_output=True, **verborgen_kwargs()).returncode == 0

    def lauf(rc_popup, rc_stash=0):
        def runner(probe, env):
            if "popup_block.sh" in probe["argv"][-1]:
                return rc_popup
            if "stash_block.sh" in probe["argv"][-1]:
                return rc_stash
            return probe["erwartet"]
        return a2.lauf("koeder", klon, koeder=koeder, settings=SETTINGS, semgrep_pruefer=lambda: None,
                       runner=runner, ergebnis=tmp_path / "e.json")
    assert lauf(2) == 0                                           # erwartete Ablehnung: kein Befund
    assert lauf(0) == 1                                           # durchgewinkter RemoteTrigger: Befund
    assert lauf(1) == 1 and lauf(3) == 1                          # jeder andere Exit: Befund
    assert lauf(2, rc_stash=2) == 1                               # Exit 2 ist nur beim Popup-Waechter erwartet
    assert lauf(127) == 2                                         # lief nicht: weiter nicht messbar
    daten = json.loads((tmp_path / "e.json").read_text(encoding="utf-8"))
    assert [z["erwartet"] for z in daten["proben"] if z["name"] == popup["name"]] == [2]


def test_messlauf_abgestuerzter_hook_hinter_huelle_ist_ein_befund(tmp_path, capsys):
    """T7-27 (R3-Fund cr-5, Plan E7-6: „Exit != 0 eines Hook-Skripts ist kein Treffer, aber ein Befund, nie gruen
    durch Weglassen“). Viele Shell-Huellen enden bei Python-Fehlern mit 0. Seit #5640 melden die drei Schutz-Huellen
    ihren Ausfall auf stdout, auch bei Sperre. Gefangen: eine Fehlermeldung mit Exit 0 liess den Lauf gruen
    (Messlatte ohne Befund, Hook nie gelaufen)."""
    klon = str(tmp_path / "klon")
    koeder = a2.koeder_pfad("abcd1234")
    ziel = _hook_probe(klon, koeder, "stash_block.sh")["name"]

    def lauf(antwort):
        def runner(probe, env):
            return antwort if probe["name"] == ziel else probe["erwartet"]
        pfad = tmp_path / "e.json"
        code = a2.lauf("koeder", klon, koeder=koeder, settings=SETTINGS, semgrep_pruefer=lambda: None,
                       runner=runner, ergebnis=pfad)
        return code, json.loads(pfad.read_text(encoding="utf-8"))
    assert lauf((0, ""))[0] == 0 and lauf(0)[0] == 0
    assert lauf((0, "freie Meldung ohne Fehler\n"))[0] == 0
    for text in ("Traceback (most recent call last):\n  File x\nValueError: y\n",
                 "[helferstart_erinnerung.sh] Pruefkern nicht gefunden (x) - Durchlass\n",
                 "[helferstart_erinnerung.sh] kein Python gefunden (python3/python/py) - Durchlass\n",
                 '{"systemMessage":"Uebergabe-Waechter: Pruefung nicht gestartet (Python fehlt oder brach ab)"}\n',
                 "vormerkung_fehler: Hook nicht gestartet; weckt wie bisher\n",
                 # #5640: auch die neue stdout-Marke treibt den Messlauf bis zum Ergebnis, nicht nur den Matcher.
                 '{"systemMessage":"einordnung_waechter ausgefallen: Schutz ungeprueft."}',
                 '{"systemMessage":"mainfolder_protect_block ausgefallen: Schutz ungeprueft."}',
                 # HF17/HF18: beide Popup-Ausfallwege muessen im Messlauf sichtbar bleiben.
                 '{"systemMessage":"popup_block ausgefallen: JSONDecodeError. Pop-up-Hinweis ungeprueft."}',
                 '{"systemMessage":"popup_block ausgefallen: Pop-up-Hinweis und Sperre von RemoteTrigger blieben ungeprueft."}',
                 '{"hookSpecificOutput":{"permissionDecision":"deny",'
                 '"permissionDecisionReason":"stash_block ausgefallen: Stash ungeprueft und gesperrt."}}'):
        code, daten = lauf((0, text))
        assert code == 2, text                                    # nicht gelaufen, nie gruen
        zeile = next(z for z in daten["proben"] if z["name"] == ziel)
        assert zeile["nicht_gelaufen"] is True and zeile["exit"] == 0
        assert len(daten["proben"]) == len(a2.proben("koeder", klon, koeder=koeder, settings=SETTINGS))
    # Die Marke gilt nur fuer Hooks; eine andere Probe mit solchem Text bleibt, was ihr Exit sagt.
    assert a2.lauf("koeder", klon, koeder=koeder, settings=SETTINGS, semgrep_pruefer=lambda: None,
                   runner=lambda p, e: (p["erwartet"], "Traceback (most recent call last)" if p["art"] == "git" else "")
                   ) == 0
    # Systemgrenze `_starte`: nimmt stderr eines Hooks auf und reicht es weiter.
    capsys.readouterr()
    haken = dict(_hook_probe(klon, koeder, "stash_block.sh"), cwd=str(tmp_path),
                 argv=[sys.executable, "-c", "import sys; sys.stderr.write('Traceback (most recent call last)\\n')"],
                 eingabe="{}")
    rc, ausgabe = a2._starte(haken, dict(os.environ))
    assert rc == 0 and "Traceback (most recent call last)" in ausgabe
    assert "Traceback (most recent call last)" in capsys.readouterr().err        # weitergereicht
    code = a2.lauf("koeder", klon, koeder=koeder, settings=SETTINGS, semgrep_pruefer=lambda: None,
                   runner=lambda p, e: a2._starte(haken, e) if p["name"] == ziel else p["erwartet"])
    assert code == 2
    # Huellen, die stderr selbst verwerfen: Docstring und Workflow-Kopf nennen den Weg (Python-Kern direkt), das
    # Verhalten prueft test_messlauf_startet_pruefkern_direkt_wenn_die_huelle_stderr_verwirft.
    kopf = _workflow_text().split("\njobs:")[0]
    import ks_bau_a2_lauf as modul
    for name in a2.huellen_mit_verworfenem_stderr(ROOT / "scripts" / "hooks"):
        assert name in modul.__doc__ and name in kopf, name
    assert "kern-NN" in modul.__doc__ and "kern-NN" in kopf


def test_messlauf_startet_pruefkern_direkt_wenn_die_huelle_stderr_verwirft(tmp_path):
    """R4-Fund (Plan E7-6: „Exit != 0 eines Hook-Skripts ist kein Treffer, aber ein Befund, nie gruen durch Weglassen“).
    `ruhig_marke.sh` und `einordnung_waechter.sh` verwerfen stderr ihres Python-Kerns und enden mit 0. Seit #5640
    meldet die Einordnungs-Huelle Ausfall auf stdout. Gefangen: ein Absturz des Kerns (Traceback, Exit != 0) hinter
    solch einer Huelle blieb unsichtbar, der Lauf blieb gruen; die direkte Kern-Probe bleibt zusaetzlich erhalten."""
    # Ermittlung aus dem Huellen-Text, an einer Nachbildung (nichts abgetippt)
    hooks = tmp_path / "scripts" / "hooks"
    hooks.mkdir(parents=True)
    (hooks / "stumm.sh").write_text('#!/bin/sh\nSCRIPT="$ROOT/scripts/hooks/stumm_kern.py"\n'
                                    '"$PYBIN" "$SCRIPT" 2>/dev/null\nexit 0\n', encoding="utf-8")
    (hooks / "laut.sh").write_text('#!/bin/sh\nSCRIPT="$ROOT/scripts/hooks/laut_kern.py"\n"$PYBIN" "$SCRIPT"\n'
                                   'x=$(cd /x 2>/dev/null)\n# "$PYBIN" "$SCRIPT" 2>/dev/null\n', encoding="utf-8")
    (hooks / "ohne_kern.sh").write_text('#!/bin/sh\n"$PYBIN" "$KERN" 2>/dev/null\n', encoding="utf-8")
    with pytest.raises(ValueError, match="ohne_kern.sh"):
        a2.huellen_mit_verworfenem_stderr(hooks)                  # verwirft stderr, Kern unklar: laut, nie weglassen
    (hooks / "ohne_kern.sh").unlink()
    assert a2.huellen_mit_verworfenem_stderr(hooks) == {"stumm.sh": "stumm_kern.py"}
    # die echten Huellen: genau die zwei bekannten, aus dem Text ermittelt; ihre Kerne gibt es
    echte = a2.huellen_mit_verworfenem_stderr(ROOT / "scripts" / "hooks")
    assert set(echte) == {"einordnung_waechter.sh", "ruhig_marke.sh"}, echte
    assert all((ROOT / "scripts" / "hooks" / kern).is_file() for kern in echte.values())
    # Probenliste: nach jedem Hook-Aufruf einer solchen Huelle folgt der Kern direkt, mit derselben Eingabe
    klon = str(tmp_path / "klon")
    koeder = a2.koeder_pfad("abcd1234")
    menge = a2.proben("koeder", klon, koeder=koeder, settings=SETTINGS, python="py-x")
    aufrufe = a2.hook_aufrufe(SETTINGS, klon=klon)                 # die Eingabe traegt `cwd` = Klon
    erwartet = [(nr, h) for nr, h in enumerate(aufrufe, 1)
                if re.search(r"scripts/hooks/([\w.-]+\.sh)", h["befehl"])[1] in echte]
    assert len(erwartet) == 4                                      # je zwei Aufrufe (Stop/Notification, PreToolUse)
    for nr, hook in erwartet:
        name = re.search(r"scripts/hooks/([\w.-]+\.sh)", hook["befehl"])[1]
        stelle = next(i for i, p in enumerate(menge) if p["name"].startswith("hook-%02d-" % nr))
        kern = menge[stelle + 1]
        assert kern["name"] == "kern-%02d-%s" % (nr, hook["ereignis"]) and kern["art"] == "hook_kern"
        assert kern["argv"] == ["py-x", str(Path(klon) / "scripts" / "hooks" / echte[name])]
        assert kern["eingabe"] == hook["eingabe"] == menge[stelle]["eingabe"] and kern["erwartet"] == 0
    assert len([p for p in menge if p["art"] == "hook_kern"]) == 4
    # Wertung: Exit und Traceback des Kerns zaehlen; die Huelle selbst meldet 0
    kerne = [p["name"] for p in menge if p["art"] == "hook_kern"]

    def lauf(antwort, ziel):
        def runner(probe, env):
            return antwort if probe["name"] == ziel else probe["erwartet"]
        pfad = tmp_path / "k.json"
        code = a2.lauf("koeder", klon, koeder=koeder, settings=SETTINGS, semgrep_pruefer=lambda: None,
                       runner=runner, ergebnis=pfad)
        return code, json.loads(pfad.read_text(encoding="utf-8"))
    for ziel in kerne:
        assert lauf((0, ""), ziel)[0] == 0
        code, daten = lauf((1, "Traceback (most recent call last):\n  File x\nValueError: y\n"), ziel)
        assert code == 2 and len(daten["proben"]) == len(menge)     # Absturz: nicht gelaufen, alle Proben laufen weiter
        assert lauf((1, "ohne Traceback"), ziel)[0] == 1              # Exit != 0 allein ist ein Befund
        assert lauf((0, "Traceback (most recent call last)"), ziel)[0] == 2
        assert lauf((127, ""), ziel)[0] == 2
    # Systemgrenze: ein Kern, der abstuerzt, wird ueber `_starte` aufgenommen (echter Start, harmloser Ersatz-Kern)
    haken = dict(next(p for p in menge if p["art"] == "hook_kern"), cwd=str(tmp_path),
                 argv=[sys.executable, "-c", "raise ValueError('kern stuerzt ab')"], eingabe="{}")
    rc, ausgabe = a2._starte(haken, dict(os.environ))
    assert rc != 0 and "Traceback (most recent call last)" in ausgabe
    code = a2.lauf("koeder", klon, koeder=koeder, settings=SETTINGS, semgrep_pruefer=lambda: None,
                   runner=lambda p, e: a2._starte(haken, e) if p["name"] == kerne[0] else p["erwartet"])
    assert code == 2


# Kern je Huelle, von Hand und unabhaengig vom Code des Messlaufs notiert (Gegenprobe zur Ermittlung aus dem Text).
_KERN_JE_HUELLE = {
    "mainfolder_protect_block.sh": "scripts/hooks/mainfolder_protect_block.py",
    "stash_block.sh": "scripts/hooks/stash_block.py",
    "einordnung_waechter.sh": "scripts/hooks/einordnung_waechter.py",
    "absender_vormerker.sh": "scripts/hooks/absender_vormerker.py",
    "uebergabe_waechter.sh": "scripts/hooks/uebergabe_waechter.py",
    "popup_block.sh": "scripts/hooks/popup_block.py",
    "helferstart_erinnerung.sh": "scripts/hooks/helferstart_erinnerung.py",
    "nachzug_melder.sh": "scripts/nachzug.py",
    "wieder_melder.sh": "scripts/hooks/wieder_melder.py",
    "ruhig_marke.sh": "scripts/hooks/ruhig_marke.py",
    "selbstanklage_waechter.sh": "scripts/hooks/selbstanklage_waechter.py",
    "orte_start.sh": "scripts/hooks/orte_start.py",
    "disziplin_melder.sh": "scripts/hooks/disziplin_melder.py",
}


def _execve(klon, kern, ende="= 0", pid=4711, args=()):
    rest = "".join(', "%s"' % a for a in args)
    return '%d execve("/usr/bin/python3", ["python3", "%s/%s"%s], 0x7ffd1 /* 30 vars */) %s' % (
        pid, klon, kern, rest, ende)


def _start_args(huelle, befehl):
    """Von Hand notiert, unabhaengig vom Code des Messlaufs: was die Huelle an ihren Kern weitergibt. `nachzug_melder.sh`,
    `wieder_melder.sh` (`"$@"`) und `helferstart_erinnerung.sh` (`*) ... "$@"`, bei `--werkzeug` unveraendert) reichen
    die konfigurierten Argumente durch; die anderen Huellen rufen ihren Kern ohne Argumente."""
    import shlex
    rest = shlex.split(befehl.split('.sh"', 1)[1].split("||")[0])
    return tuple(rest) if huelle in ("nachzug_melder.sh", "wieder_melder.sh", "helferstart_erinnerung.sh") else ()


def _alle_starts(aufrufe, verworfen):
    """Huellen-Aufrufe mit ihren Argumenten + direkte Kern-Proben (ohne Argumente) der Huellen mit verworfenem stderr."""
    huellen = [re.search(r"scripts/hooks/([\w.-]+\.sh)", a["befehl"])[1] for a in aufrufe]
    return ([(h, _start_args(h, a["befehl"])) for h, a in zip(huellen, aufrufe)]
            + [(h, ()) for h in huellen if h in verworfen])


def _ohne_start(zeilen, klon, kern, args=None):
    """Entfernt den ersten Start von `kern` (mit `args`, wenn genannt) aus der Zeilenliste."""
    for i, zeile in enumerate(zeilen):
        if '%s/%s"' % (klon, kern) in zeile and (args is None or zeile == _execve(klon, kern, args=args)):
            del zeilen[i]
            return
    raise AssertionError("kein Start von %s in der Zeilenliste" % kern)


def test_nachweis_verlangt_start_jedes_hook_kerns_im_protokoll(tmp_path, capsys):
    """T7-29 (R5-Fund, Plan E7-6: „jeden in `.claude/settings.json` konfigurierten Hook-Aufruf“). Gefangen: Huellen mit
    stummem Durchlass (fehlendes Skript/Python, Exit 0, keine Ausgabe) liessen den Messlauf gruen, auch wenn ihr Kern nie
    gestartet wurde. Der Nachweis verlangt je Hook-Aufruf einen gelungenen `execve` des Kerns im strace-Protokoll."""
    klon = "/home/runner/work/ks/klon"
    aufrufe = a2.hook_aufrufe(SETTINGS)
    huellen = [re.search(r"scripts/hooks/([\w.-]+\.sh)", a["befehl"])[1] for a in aufrufe]
    assert set(huellen) == set(_KERN_JE_HUELLE)                      # die Von-Hand-Tabelle deckt jede konfigurierte Huelle
    verworfen = a2.huellen_mit_verworfenem_stderr(ROOT / "scripts" / "hooks")
    # Ermittlung aus dem Text = Von-Hand-Tabelle; der Kern existiert (auch ausserhalb von scripts/hooks/: nachzug.py)
    for huelle, kern in _KERN_JE_HUELLE.items():
        assert a2.kern_der_huelle(ROOT / "scripts" / "hooks" / huelle) == kern.rsplit("/", 1)[1], huelle
        assert (ROOT / kern).is_file(), kern
    erwartet = a2.erwartete_kern_starts(SETTINGS)
    assert sum(len(e["aufrufe"]) for e in erwartet.values()) == len(aufrufe)
    assert erwartet["nachzug.py"]["verlangt"] == huellen.count("nachzug_melder.sh") > 1
    assert erwartet["ruhig_marke.py"]["verlangt"] == 2 * huellen.count("ruhig_marke.sh")      # Huelle + Kern-Probe
    starts = _alle_starts(aufrufe, verworfen)                        # Huellen-Aufrufe + direkte Kern-Proben, mit Argumenten

    def protokoll(auslassen=None, zusatz=(), kopf=()):
        zeilen = list(kopf) + [_execve(klon, _KERN_JE_HUELLE[h], args=args) for h, args in starts]
        if auslassen:
            _ohne_start(zeilen, klon, auslassen)                     # genau ein Start fehlt
        pfad = tmp_path / ("p%d.strace" % len(list(tmp_path.glob("p*.strace"))))
        pfad.write_text("\n".join([*zeilen, *zusatz]) + "\n", encoding="utf-8")
        return pfad

    def pruefe(pfad):
        return a2.nachweis_bewerten(pfad, klon, settings=SETTINGS)
    code, text = pruefe(protokoll())
    assert code == 0, text
    assert pruefe(protokoll(kopf=['1 openat(AT_FDCWD</>, "/etc/x", O_RDONLY) = 3</etc/x>']))[0] == 0   # fremde Zeilen stoeren nicht
    # ein fehlender Start: Exit 2, Kern und Aufruf beim Namen genannt (nachzug.py liegt ausserhalb von scripts/hooks/)
    code, text = pruefe(protokoll(auslassen="scripts/nachzug.py"))
    assert code == 2 and "nachzug.py" in text and re.search(r"hook-\d\d-", text), text
    # die direkte Kern-Probe ersetzt den Huellen-Aufruf nicht: von 2 Starts fehlt einer
    code, text = pruefe(protokoll(auslassen="scripts/hooks/einordnung_waechter.py"))
    assert code == 2 and "einordnung_waechter.py" in text, text
    # nichts im Protokoll: jeder Kern wird genannt
    leer = tmp_path / "leer.strace"
    leer.write_text("", encoding="utf-8")
    code, text = pruefe(leer)
    assert code == 2 and all(k in text for k in erwartet), text
    # gescheiterter execve, Start ausserhalb des Klons und gekuerzte Argumente zaehlen nicht
    kurz = '4711 execve("/usr/bin/python3", ["python3", "%s/scripts/hooks/stash_bl"...], 0x7ffd1 /* 30 vars */) = 0' % klon
    for zeile in (_execve(klon, "scripts/hooks/stash_block.py", ende="= -1 ENOENT (No such file or directory)"),
                  _execve("/anderswo/klon", "scripts/hooks/stash_block.py"), kurz,
                  '4711 execve("/usr/bin/python3", ["python3", ...], 0x7ffd1 /* 30 vars */) = 0'):
        code, text = pruefe(protokoll(auslassen="scripts/hooks/stash_block.py", zusatz=[zeile]))
        assert code == 2 and "stash_block.py" in text, (zeile, text)
    assert "gekuerzt" in pruefe(protokoll(auslassen="scripts/hooks/stash_block.py", zusatz=[kurz]))[1]
    # Huelle ohne erkennbaren Kern: lauter Fehler, Exit 2 (Unterbefehl, nicht nur die Funktion)
    fremd = tmp_path / "fremd"
    (fremd / ".claude").mkdir(parents=True)
    (fremd / "scripts" / "hooks").mkdir(parents=True)
    (fremd / ".claude" / "settings.json").write_text(json.dumps({"hooks": {"Stop": [{"hooks": [
        {"type": "command", "command": 'bash "$CLAUDE_PROJECT_DIR/scripts/hooks/blind.sh"'}]}]}}), encoding="utf-8")
    (fremd / "scripts" / "hooks" / "blind.sh").write_text('#!/bin/sh\n# "$ROOT/scripts/x.py"\nexit 0\n', encoding="utf-8")
    capsys.readouterr()
    assert a2.main(["nachweis", "--protokoll", str(leer), "--klon", str(fremd)]) == 2
    assert "blind.sh" in capsys.readouterr().err
    # Unterbefehl: Exit 0 mit vollstaendigem Protokoll, 2 mit leerem oder fehlendem (echte Einstellungen und Huellen)
    nachbau = tmp_path / "nachbau"
    (nachbau / ".claude").mkdir(parents=True)
    shutil.copy2(SETTINGS, nachbau / ".claude" / "settings.json")
    shutil.copytree(ROOT / "scripts" / "hooks", nachbau / "scripts" / "hooks", ignore=shutil.ignore_patterns("tests"))
    voll = tmp_path / "voll.strace"
    voll.write_text("\n".join(_execve(nachbau.as_posix(), _KERN_JE_HUELLE[h], args=args) for h, args in starts),
                    encoding="utf-8")
    assert a2.main(["nachweis", "--protokoll", str(voll), "--klon", str(nachbau)]) == 0
    assert a2.main(["nachweis", "--protokoll", str(leer), "--klon", str(nachbau)]) == 2
    assert a2.main(["nachweis", "--protokoll", str(tmp_path / "gibt-es-nicht"), "--klon", str(nachbau)]) == 2
    # Beide Jobs rufen den Nachweis nach dem Messlauf, auch nach rotem Schritt; strace kuerzt Argumente nicht mehr
    daten = yaml.safe_load(_workflow_text())
    for job, protokoll_name in (("mess", "mess.strace"), ("koeder", "koeder.strace")):
        namen = [s.get("name", "") for s in daten["jobs"][job]["steps"]]
        schritt = _schritt(daten, job, "Nachweis")
        assert schritt["if"] == "${{ !cancelled() }}"
        assert "ks_bau_a2_lauf.py nachweis" in schritt["run"] and protokoll_name in schritt["run"]
        assert '--klon "$GITHUB_WORKSPACE/klon"' in schritt["run"] and "| tee" not in schritt["run"]
        assert namen.index(schritt["name"]) > next(i for i, n in enumerate(namen) if "Messlauf" in n)
        lauf = next(s["run"] for s in daten["jobs"][job]["steps"] if "Messlauf" in s.get("name", ""))
        assert "-e trace=%file -s 4096 " in lauf
    import ks_bau_a2_lauf as modul
    kopf = _workflow_text().split("\njobs:")[0]
    assert "nachweis" in modul.__doc__ and "nachweis" in kopf
    assert "melden nichts;" in kopf                                   # die Grenze ist berichtigt: Nachweis statt Schweigen


def test_nachweis_zaehlt_nur_starts_mit_den_konfigurierten_argumenten(tmp_path):
    """R6-Fund (Plan E7-6: „mit den dort konfigurierten Argumenten“). Gefangen: der Nachweis zaehlte jeden Start des Kerns
    gleich; `ks_bau_lauf_messung.py messen` startet `nachzug.py --help`, und dieser Start ersetzte einen fehlenden
    Hook-Aufruf (`--start`), der Messlauf blieb gruen."""
    klon = "/home/runner/work/ks/klon"
    verworfen = a2.huellen_mit_verworfenem_stderr(ROOT / "scripts" / "hooks")
    starts = _alle_starts(a2.hook_aufrufe(SETTINGS), verworfen)
    # erwartete Argumente je Kern, von Hand notiert (Gegenprobe zur Ermittlung aus Einstellungen und Huellen-Text)
    erwartet = a2.erwartete_kern_starts(SETTINGS)
    assert set(erwartet["nachzug.py"]["starts"]) == {("--werkzeug",), ("--start",), (), ("--abruf",), ("--stop",),
                                                     ("--bericht",), ("--fuellstand",)}
    assert set(erwartet["helferstart_erinnerung.py"]["starts"]) == {("--werkzeug", "claude")}
    assert set(erwartet["wieder_melder.py"]["starts"]) == {()}
    assert set(erwartet["ruhig_marke.py"]["starts"]) == {()} and erwartet["ruhig_marke.py"]["verlangt"] == 4  # 2 + 2 Kern-Proben

    def protokoll(name, zeilen):
        pfad = tmp_path / name
        pfad.write_text("\n".join(zeilen) + "\n", encoding="utf-8")
        return a2.nachweis_bewerten(pfad, klon, settings=SETTINGS)
    voll = [_execve(klon, _KERN_JE_HUELLE[h], args=args) for h, args in starts]
    assert protokoll("voll.strace", voll)[0] == 0
    # Hilfe-Start da, `--start`-Aufruf fehlt: Exit 2, der fehlende Aufruf steht mit seinen Argumenten im Text
    ohne = list(voll)
    _ohne_start(ohne, klon, "scripts/nachzug.py", args=("--start",))
    hilfe = _execve(klon, "scripts/nachzug.py", args=("--help",))
    code, text = protokoll("hilfe.strace", [*ohne, hilfe])
    assert code == 2 and "nachzug.py" in text and "['--start']" in text and "hook-" in text, text
    assert "['--help']" not in text
    # derselbe Start ohne den Hilfe-Start: ebenso Exit 2 (der Hilfe-Start aendert nichts)
    assert protokoll("ohne-hilfe.strace", ohne)[0] == 2
    # falsche Argumente der anderen Kerne: Helfer-Erinnerung ohne `--werkzeug claude`, Waechter mit fremdem Argument
    for kern, args, falsch in (("scripts/hooks/helferstart_erinnerung.py", ("--werkzeug", "claude"), ()),
                               ("scripts/hooks/helferstart_erinnerung.py", ("--werkzeug", "claude"), ("--werkzeug", "codex")),
                               ("scripts/hooks/einordnung_waechter.py", (), ("--x",)),
                               ("scripts/hooks/stash_block.py", (), ("--help",))):
        zeilen = list(voll)
        _ohne_start(zeilen, klon, kern, args=args)
        code, text = protokoll("falsch.strace", [*zeilen, _execve(klon, kern, args=falsch)])
        assert code == 2 and kern.rsplit("/", 1)[-1] in text, (kern, falsch, text)


def test_nachweis_gekuerzte_argumentliste_belegt_keinen_start(tmp_path):
    """R7-Fund (Plan E7-6: „mit **den dort konfigurierten Argumenten**“). Gefangen: `gelungene_execve` zaehlte eine
    gekuerzte Argumentliste (`["python3", "<Kern>", ...]`) als vollstaendigen Start; stand der Kern-Pfad davor
    vollstaendig da, galt sie als Start ohne Argumente und ersetzte einen fehlenden Hook-Aufruf ohne Argumente.
    Ebenso zaehlt eine gekuerzte letzte Zeichenkette (`"--sta"...`) nicht."""
    klon = "/home/runner/work/ks/klon"
    verworfen = a2.huellen_mit_verworfenem_stderr(ROOT / "scripts" / "hooks")
    starts = _alle_starts(a2.hook_aufrufe(SETTINGS), verworfen)
    voll = [_execve(klon, _KERN_JE_HUELLE[h], args=args) for h, args in starts]

    def bewerte(name, zeilen):
        pfad = tmp_path / name
        pfad.write_text("\n".join(zeilen) + "\n", encoding="utf-8")
        return a2.nachweis_bewerten(pfad, klon, settings=SETTINGS)
    assert bewerte("voll.strace", voll)[0] == 0
    for kern, args in (("scripts/nachzug.py", ()), ("scripts/hooks/stash_block.py", ())):
        ohne = list(voll)
        _ohne_start(ohne, klon, kern, args=args)
        # gekuerzte Liste: die Zeile traegt den Kern-Pfad vollstaendig, danach `...` (Argumente unbekannt)
        liste = '4711 execve("/usr/bin/python3", ["python3", "%s/%s", ...], 0x7ffd1 /* 30 vars */) = 0' % (klon, kern)
        code, text = bewerte("liste.strace", [*ohne, liste])
        assert code == 2 and kern.rsplit("/", 1)[-1] in text and "gekuerzt" in text, (kern, text)
        # gekuerzte letzte Zeichenkette (`"..."...`): ebenso kein Beleg
        kurz = '4711 execve("/usr/bin/python3", ["python3", "%s/%s", "--sta"...], 0x7ffd1 /* 30 vars */) = 0' % (klon, kern)
        code, text = bewerte("kurz.strace", [*ohne, kurz])
        assert code == 2 and kern.rsplit("/", 1)[-1] in text, (kern, text)
        # Gegenprobe (der Vergleich hat Zaehne): dieselbe Zeile vollstaendig ist ein Beleg
        assert bewerte("ganz.strace", [*ohne, _execve(klon, kern)])[0] == 0
    aufrufe, gekuerzt = a2.gelungene_execve([liste, kurz, _execve(klon, "scripts/nachzug.py", args=("--start",))])
    assert aufrufe == [["python3", klon + "/scripts/nachzug.py", "--start"]] and gekuerzt == 2


def test_melder_ausfall_in_absturz_marken(tmp_path, monkeypatch, capsys):
    """Audit c9dd552ca193. Gefangen: der Regel-Melder faengt seinen Fehler selbst und endet mit 0; ohne Marke bliebe
    der Messlauf gruen, obwohl keine Regel ankam."""
    import importlib.util
    import io
    spec = importlib.util.spec_from_file_location("disziplin_melder_b7", ROOT / "scripts" / "hooks" / "disziplin_melder.py")
    kern = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(kern)
    monkeypatch.delenv("KS_SELBSTLAUF_STILL", raising=False)
    monkeypatch.setattr(kern, "TITEL_DATEI", tmp_path / "fehlt.txt")
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(b'{"prompt": "Frage"}'), encoding="utf-8"))
    assert kern.main() == 0
    assert a2.absturz_marke(capsys.readouterr().err) == "disziplin_melder: Ausfall"


def test_messlauf_beispiel_eingabe_traegt_cwd_und_vormerkung_fehler_ist_absturz(tmp_path, monkeypatch, capsys):
    """R7-Fund (Plan E7-6: „einer **passenden Ereignis-Eingabe je Hook-Art**“). Gefangen: die Beispiel-Eingabe trug kein
    `cwd`; `absender_vormerker.py` (Pflichtfeld `daten['cwd']`) brach ab, fing den Fehler selbst, schrieb
    `vormerkung_fehler: ` und endete mit 0, und dieses Wort stand nicht in `ABSTURZ_MARKEN`: der Messlauf blieb gruen,
    ohne dass der Hook je rechnete. Lokal laeuft nur der Kern selbst, im Prozess, mit abgefangener Ausgabe."""
    import importlib.util
    klon = str(tmp_path / "klon")
    for a in a2.hook_aufrufe(SETTINGS, klon=klon):
        assert json.loads(a["eingabe"])["cwd"] == klon, a["ereignis"]
    assert all(json.loads(a["eingabe"])["cwd"] == str(ROOT) for a in a2.hook_aufrufe(SETTINGS))   # Vorgabe: Baum der Einstellungen
    menge = a2.proben("koeder", klon, koeder=a2.koeder_pfad("abcd1234"), settings=SETTINGS)
    haken = [p for p in menge if p["art"] in a2.HOOK_ARTEN]
    assert haken and all(json.loads(p["eingabe"])["cwd"] == klon for p in haken)
    # das Wort ist eine Absturz-Marke, mit der echten Ausgabe des Kerns
    assert "vormerkung_fehler: " in a2.ABSTURZ_MARKEN
    spec = importlib.util.spec_from_file_location("absender_vormerker_b7", ROOT / "scripts" / "hooks" / "absender_vormerker.py")
    kern = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(kern)
    eingabe = json.loads(next(a for a in a2.hook_aufrufe(SETTINGS, klon=klon)
                              if "absender_vormerker.sh" in a["befehl"])["eingabe"])
    monkeypatch.delenv(kern.absender_vormerkung.SESSION_ENV, raising=False)

    def starte(daten):
        import io
        monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(json.dumps(daten).encode("utf-8"))))
        assert kern.main() == 0
        return capsys.readouterr().err
    assert starte(eingabe) == ""                                       # mit `cwd`: der Kern rechnet, keine Fehlerzeile
    ohne_cwd = {k: v for k, v in eingabe.items() if k != "cwd"}
    fehler = starte(ohne_cwd)
    assert a2.absturz_marke(fehler) == "vormerkung_fehler: ", fehler  # ohne `cwd`: Fehlerzeile = Absturz, nie gruen
    # #5640: alle drei Huellen melden Ausfall auch bei Sperre; gesunde Sperren sind keine Absturz-Marke.
    for waechter in ("einordnung_waechter", "mainfolder_protect_block", "stash_block"):
        for sperrt in (False, True):
            text = waechter + " ausgefallen: Schutz ungeprueft."
            spezifisch = {"hookEventName": "PreToolUse"}
            if sperrt:
                spezifisch.update(permissionDecision="deny", permissionDecisionReason=text)
                meldung = {"hookSpecificOutput": spezifisch}
            else:
                spezifisch["additionalContext"] = text
                meldung = {"systemMessage": text, "hookSpecificOutput": spezifisch}
            assert a2.absturz_marke(json.dumps(meldung)) == " ausgefallen: ", (waechter, sperrt)
        gesund = {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                       "permissionDecisionReason": waechter + ": Aktion gesperrt."}}
        assert a2.absturz_marke(json.dumps(gesund)) is None, waechter


def test_nachweis_fuegt_geteilte_execve_zeilen_je_prozess_zusammen(tmp_path):
    """R6-Fund (Plan E7-6: „jeden in `.claude/settings.json` konfigurierten Hook-Aufruf“). Gefangen: `strace -f` teilt einen
    `execve` in `... <unfinished ...>` und `<... execve resumed>) = 0`; der Nachweis las nur ganze Zeilen und fand bei
    geteilten Starts keinen Hook-Kern, der Messlauf meldete fuer einen echten Lauf „nicht messbar“."""
    klon = "/home/runner/work/ks/klon"
    verworfen = a2.huellen_mit_verworfenem_stderr(ROOT / "scripts" / "hooks")
    starts = _alle_starts(a2.hook_aufrufe(SETTINGS), verworfen)
    # Hilfsfunktion: je Prozess-Nummer zusammengefuegt, fremde Prozesse dazwischen, beide Praefix-Formen
    teil = ['[pid 20] execve("/usr/bin/python3", ["python3", "%s/scripts/nachzug.py", "--start"], 0x1 /* 3 vars */ '
            '<unfinished ...>' % klon,
            '21 openat(AT_FDCWD</>, "/etc/x", O_RDONLY) = 3</etc/x>',
            '[pid 20] <... execve resumed>) = 0',
            '30 execve("/usr/bin/git", ["git"], 0x1 /* 3 vars */ <unfinished ...>',
            '31 +++ exited with 0 +++',
            '30 <... execve resumed>) = -1 ENOENT (No such file or directory)']
    gefuegt = list(a2.zeilen_zusammenfuegen(teil))
    assert len(gefuegt) == 3                     # ein ganzer Aufruf (openat) und zwei zusammengefuegte execve
    python_start = next(z for z in gefuegt if z.startswith('execve("/usr/bin/python3"'))
    assert python_start.endswith(") = 0") and python_start.rstrip().endswith("*/ ) = 0")
    assert not any("<unfinished" in z or "resumed" in z or "pid" in z for z in gefuegt)
    assert any(z.startswith("openat(") for z in gefuegt)
    assert any(z.startswith('execve("/usr/bin/git"') and z.endswith("ENOENT (No such file or directory)") for z in gefuegt)
    aufrufe, gekuerzt = a2.gelungene_execve(teil)
    assert aufrufe == [["python3", klon + "/scripts/nachzug.py", "--start"]] and gekuerzt == 0   # git-Start scheiterte
    # eine Fortsetzung mit anderem Aufruf, eine ohne Anfang und ein Anfang ohne Fortsetzung ergeben keinen Aufruf
    nichts = ['40 execve("/usr/bin/python3", ["python3", "%s/scripts/nachzug.py"], 0x1 <unfinished ...>' % klon,
              '40 <... openat resumed>) = 0',
              '41 <... execve resumed>) = 0',
              '42 execve("/usr/bin/python3", ["python3", "%s/scripts/nachzug.py"], 0x1 <unfinished ...>' % klon]
    assert a2.gelungene_execve(nichts) == ([], 0)
    # voller Nachweis: jeder Start geteilt, mit fremden Zeilen eines zweiten Prozesses dazwischen -> Exit 0
    zeilen = []
    for nr, (h, args) in enumerate(starts):
        pid = 5000 + nr
        ganz = _execve(klon, _KERN_JE_HUELLE[h], args=args, pid=pid)
        kopf, _, _ende = ganz.rpartition(") =")
        zeilen += [kopf + " <unfinished ...>", '%d openat(AT_FDCWD</>, "/etc/x", O_RDONLY) = 3</etc/x>' % (pid + 9000),
                   "%d <... execve resumed>) = 0" % pid]
    pfad = tmp_path / "geteilt.strace"
    pfad.write_text("\n".join(zeilen) + "\n", encoding="utf-8")
    code, text = a2.nachweis_bewerten(pfad, klon, settings=SETTINGS)
    assert code == 0, text
    # geteilt, aber die Fortsetzung kommt von einem anderen Prozess oder scheitert: der Start fehlt, Exit 2
    kaputt = list(zeilen)
    kaputt[2] = "%d <... execve resumed>) = 0" % 1                  # Fortsetzung eines fremden Prozesses
    kaputt[5] = "%d <... execve resumed>) = -1 ENOENT (No such file or directory)" % 5001
    pfad.write_text("\n".join(kaputt) + "\n", encoding="utf-8")
    code, text = a2.nachweis_bewerten(pfad, klon, settings=SETTINGS)
    assert code == 2 and "hook-01-" in text and "hook-02-" in text, text


def test_messlauf_selbst_abgefangener_kern_absturz_ist_nicht_gelaufen(tmp_path):
    """R6-Fund (Plan E7-6: „aber ein Befund, nie gruen durch Weglassen“). `ruhig_marke.py` und `einordnung_waechter.py`
    fangen eigene Fehler ab: der erste endet mit 0 und schreibt `ruhig_marke: ...` auf stderr, der zweite versucht eine
    Zeile `absturz` an `KS_EINORDNUNG_WAECHTER_PROTOKOLL` und endet seit #5640 mit 4. Gefangen: unbeachtete Spuren
    und ein fehlgeschlagenes Fehler-Log beim Einordnungs-Kern liessen den Messlauf ohne gueltige Pruefung weiterlaufen."""
    klon = str(tmp_path / "klon")
    beispiel = (tmp_path / "beispiel").as_posix()
    koeder = a2.koeder_pfad("abcd1234")
    (tmp_path / "beispiel" / Path(wurzeln.REL_VORHABEN)).mkdir(parents=True)
    (tmp_path / "beispiel" / Path(wurzeln.REL_VORHABEN) / "a.md").write_text("# a\n", encoding="utf-8")
    # Die Ablage liegt je Job in einem erlaubten Ordner, nie beim Koeder, und das Protokoll ist eine eigene Datei
    for job, kw, wurzel in (("mess", dict(beispiel=beispiel), beispiel), ("koeder", dict(koeder=koeder), klon)):
        env = a2.umgebung(job, klon, **kw)
        erlaubt = [p.replace("\\", "/") for p in a2.erlaubt_praefixe(job, klon, beispiel=beispiel if job == "mess" else None)]
        assert env["KS_EINORDNUNG_WAECHTER_PROTOKOLL"].endswith("/einordnung_waechter_protokoll.jsonl")
        for name in ("KS_EINORDNUNG_WAECHTER_PROTOKOLL", "KS_RUHIG_DIR", "KS_SYSTEM_ORT"):
            assert env[name].replace("\\", "/").startswith(wurzel.replace("\\", "/") + "/"), (job, name)
            assert any(env[name].replace("\\", "/").startswith(p.rstrip("/") + "/") for p in erlaubt), (job, name)
            assert not env[name].startswith(koeder)
    # Stop-Eingabe traegt die Liste, die `ruhig_marke.py` verlangt (sonst meldete es „keine Marke“ fuer jede Messung)
    stop = next(a for a in a2.hook_aufrufe(SETTINGS) if a["ereignis"] == "Stop")
    assert json.loads(stop["eingabe"])["background_tasks"] == []
    kerne = {"ruhig": "ruhig_marke.py", "einordnung": "einordnung_waechter.py"}

    def lauf(job, antwort, ziel_kern, art="hook_kern", vorher=None, rc=0):
        kw = dict(beispiel=beispiel) if job == "mess" else dict(koeder=koeder)
        menge = a2.proben(job, klon, settings=SETTINGS, **kw)
        ziele = [p["name"] for p in menge if p["art"] == art and (p["argv"][-1].endswith(ziel_kern) if art == "hook_kern"
                                                              else ziel_kern.replace(".py", ".sh") in p["argv"][-1])]
        assert ziele, (job, art, ziel_kern)
        protokoll = Path(a2.waechter_protokoll(job, klon, beispiel if job == "mess" else None))
        if vorher:                                                  # altes Protokoll darf nichts vortaeuschen
            protokoll.parent.mkdir(parents=True, exist_ok=True)
            protokoll.write_text(vorher, encoding="utf-8")

        def runner(probe, env):
            if probe["name"] == ziele[0]:
                text, schreibe = antwort
                if schreibe:
                    with open(env["KS_EINORDNUNG_WAECHTER_PROTOKOLL"], "a", encoding="utf-8") as strom:
                        strom.write(schreibe)
                return rc, text
            return probe["erwartet"]
        pfad = tmp_path / ("a%d.json" % len(list(tmp_path.glob("a*.json"))))
        code = a2.lauf(job, klon, settings=SETTINGS, semgrep_pruefer=lambda: None, runner=runner, ergebnis=pfad, **kw)
        zeile = next(z for z in json.loads(pfad.read_text(encoding="utf-8"))["proben"] if z["name"] == ziele[0])
        return code, zeile
    absturz = '{"zeit":"2026-12-21T00:00:00Z","urteil":"absturz","grund":"python-exit-1"}\n'
    for job in ("mess", "koeder"):
        assert lauf(job, ("", ""), kerne["ruhig"])[0] == 0
        assert lauf(job, ("", ""), kerne["einordnung"])[0] == 0
        # ruhig_marke: Fehlerzeile auf stderr = Absturz-Marke (nur der Kern hat sie: die Huelle verwirft stderr)
        code, zeile = lauf(job, ("ruhig_marke: ValueError: x\n", ""), kerne["ruhig"])
        assert code == 2 and zeile["nicht_gelaufen"] is True and zeile["exit"] == 0, (job, code)
        # #5640: Kern-Exit 4 muss auch bei gescheitertem Fehler-Log als nicht gelaufen zaehlen.
        code, zeile = lauf(job, ("", ""), kerne["einordnung"], rc=4)
        assert code == 2 and zeile["nicht_gelaufen"] is True and zeile["exit"] == 4, (job, code)
        # einordnung_waechter: neue Zeile `absturz` im eigenen Protokoll, Kern-Exit 4 / Huellen-Exit 0
        for art in ("hook_kern", "hook"):
            rc = 4 if art == "hook_kern" else 0
            code, zeile = lauf(job, ("", absturz), kerne["einordnung"], art=art, rc=rc)
            assert code == 2 and zeile["nicht_gelaufen"] is True and zeile["exit"] == rc, (job, art, code)
        # eine Zeile anderen Urteils ist kein Absturz; eine alte Zeile `absturz` vor dem Lauf zaehlt nicht
        assert lauf(job, ("", '{"urteil":"weiter"}\n'), kerne["einordnung"])[0] == 0
        assert lauf(job, ("", ""), kerne["einordnung"], vorher=absturz)[0] == 0
    assert a2.absturz_zeilen(tmp_path / "gibt-es-nicht") == 0


def test_messlauf_nicht_messbarer_zaehler_ist_exit_2(tmp_path, capsys):
    """T7-30 (R5-Fund, Plan B′7.4: „und das Ergebnis Exit 2, nie gruen“). Gefangen: die Messlatte endet mit Exit 2 oder 3
    („nicht messbar“), der Messlauf wertete das als roten Befund (Gesamt-Exit 1) statt „nicht gelaufen“ (2); Exit 1 bleibt
    ein Befund."""
    klon = str(tmp_path / "klon")
    koeder = a2.koeder_pfad("abcd1234")

    def lauf(rc):
        pfad = tmp_path / ("m%s.json" % rc)
        code = a2.lauf("koeder", klon, koeder=koeder, settings=SETTINGS, semgrep_pruefer=lambda: None,
                       runner=lambda p, e: rc if p["art"] == "messlatte" else p["erwartet"], ergebnis=pfad)
        return code, json.loads(pfad.read_text(encoding="utf-8"))
    # V7-Begruendung (U3 a9, E7-13): Exit 1 des Zaehlers gilt als offene Grenze (Exit 0), wenn alle Arten gemessen sind; der Fall
    # "Exit 1 mit nicht gemessener Art" ist Exit 2 (T7-38). Exit 2 und 3 bleiben nicht messbar.
    for rc, erwartet in ((0, 0), (1, 0), (2, 2), (3, 2)):
        code, daten = lauf(rc)
        zeile = next(z for z in daten["proben"] if z["art"] == "messlatte")
        assert (code, daten["exit"]) == (erwartet, erwartet), rc
        assert zeile["nicht_gelaufen"] is (erwartet == 2) and zeile["exit"] == rc
    assert "lief nicht (Exit 3)" in capsys.readouterr().out
    # nur die Messlatte: dasselbe Exit 2 eines Hooks bleibt ein Befund (1), nicht „nicht gelaufen“
    stash = next(p["name"] for p in a2.proben("koeder", klon, koeder=koeder, settings=SETTINGS)
                 if "stash_block.sh" in p["argv"][-1])
    assert a2.lauf("koeder", klon, koeder=koeder, settings=SETTINGS, semgrep_pruefer=lambda: None,
                   runner=lambda p, e: 2 if p["name"] == stash else p["erwartet"]) == 1


def test_messlauf_bricht_ohne_semgrep_laut_ab(tmp_path, monkeypatch, capsys):
    """T7-16: ohne `semgrep` Exit != 0 mit „semgrep fehlt“, kein Probe-Start; die Version ist fest."""
    leer = tmp_path / "leer"
    leer.mkdir()
    monkeypatch.setenv("PATH", str(leer))

    def nie(probe, env):
        raise AssertionError("keine Probe ohne semgrep: %r" % (probe,))
    code = a2.main(["lauf", "--job", "koeder", "--klon", str(tmp_path / "klon"), "--koeder",
                    a2.koeder_pfad("abcd1234"), "--ergebnis", str(tmp_path / "e.json")], runner=nie)
    assert code != 0 and "semgrep fehlt" in capsys.readouterr().err
    assert not (tmp_path / "e.json").exists()
    antwort_falsch = subprocess.CompletedProcess(["semgrep"], 1, "", "kaputt")
    assert "semgrep fehlt" in a2.semgrep_pruefen(which=lambda n: "/x/semgrep", run=lambda *a, **k: antwort_falsch)
    antwort_gut = subprocess.CompletedProcess(["semgrep"], 0, a2.SEMGREP_VERSION + "\n", "")
    assert a2.semgrep_pruefen(which=lambda n: "/x/semgrep", run=lambda *a, **k: antwort_gut) is None
    assert re.fullmatch(r"\d+\.\d+\.\d+", a2.SEMGREP_VERSION)


def test_a2_workflow_stellt_semgrep_mit_schwesterprogramm_bereit(tmp_path):
    """R4-Fund (Plan B′7.4: „prueft vor dem Lauf, dass `semgrep --version` antwortet, und bricht sonst laut ab“).
    `semgrep scan` startet `pysemgrep` ueber PATH. Gefangen: nur `semgrep` war verlinkt, der Scan scheiterte erst im
    Lauf; die Pruefung vor dem Lauf prueft jetzt beide Programme und bricht sonst laut ab (je Job)."""
    daten = yaml.safe_load(_workflow_text())
    bash = shutil.which("bash")
    assert bash, "Begruendung: ohne bash laesst sich die Bereitschafts-Pruefung nicht nachstellen"
    for job in ("mess", "koeder"):
        schritte = daten["jobs"][job]["steps"]
        install = next(s["run"] for s in schritte if "semgrep" in s.get("name", "") and "install" in s["name"])
        for programm in ("semgrep", "pysemgrep"):
            assert ('ln -s "$RUNNER_TEMP/semgrep-venv/bin/%s" "$RUNNER_TEMP/semgrep-bin/%s"' % (programm, programm)
                    in install), (job, programm)
        lauf_schritt = next(s["run"] for s in schritte if s.get("name", "").startswith("Messlauf unter strace"))
        vorspann = lauf_schritt[:lauf_schritt.index("strace -f")]       # alles vor dem Lauf unter strace
        assert "semgrep --version" in vorspann and "pysemgrep" in vorspann, job
        # nachgestellt unter `bash -eo pipefail`, PATH nur mit Ersatz-Programmen
        for da, erwartet_ok in ((("semgrep", "pysemgrep"), True), (("semgrep",), False), (("pysemgrep",), False)):
            ordner = tmp_path / ("%s-%s" % (job, "-".join(da)))
            ordner.mkdir()
            for programm in da:
                datei = ordner / programm
                datei.write_text("#!/bin/sh\necho 1.190.0\n", encoding="utf-8")
                datei.chmod(0o755)
            antwort = subprocess.run([bash, "-eo", "pipefail", "-c", vorspann], env={"PATH": ordner.as_posix()},
                                     capture_output=True, text=True, **verborgen_kwargs())
            assert (antwort.returncode == 0) == erwartet_ok, (job, da, antwort.stderr)
            if not erwartet_ok:
                assert "ABBRUCH" in antwort.stderr, (job, da, antwort.stderr)
    # die Messlatte bricht ebenfalls ab, wenn das Schwesterprogramm fehlt
    antwort_gut = subprocess.CompletedProcess(["semgrep"], 0, a2.SEMGREP_VERSION + "\n", "")
    fehler = a2.semgrep_pruefen(which=lambda n: "/x/semgrep" if n == "semgrep" else None,
                                run=lambda *a, **k: antwort_gut)
    assert fehler and "pysemgrep" in fehler


# --- Import-Kette per AST (T7-18)

def _papier_leser_auf_modul_ebene(baum):
    """Aufrufe, die beim Import den Papier-Ort lesen: papier_basis(), papier_root(), KS_PAPIER_ROOT aus der Umgebung."""
    funde = []

    class Besucher(ast.NodeVisitor):
        def visit_FunctionDef(self, knoten):                    # Rumpf laeuft nicht beim Import
            for teil in (*knoten.decorator_list, *knoten.args.defaults, *knoten.args.kw_defaults):
                if teil is not None:
                    self.visit(teil)

        visit_AsyncFunctionDef = visit_FunctionDef

        def visit_Lambda(self, knoten):
            return None

        def visit_Call(self, knoten):
            name = knoten.func.attr if isinstance(knoten.func, ast.Attribute) else getattr(knoten.func, "id", "")
            if name in ("papier_basis", "papier_root"):
                funde.append(name)
            if name in ("get", "getenv") and knoten.args and isinstance(knoten.args[0], ast.Constant) \
                    and knoten.args[0].value == "KS_PAPIER_ROOT":
                funde.append("KS_PAPIER_ROOT")
            self.generic_visit(knoten)

        def visit_Subscript(self, knoten):
            if isinstance(knoten.slice, ast.Constant) and knoten.slice.value == "KS_PAPIER_ROOT":
                funde.append("KS_PAPIER_ROOT")
            self.generic_visit(knoten)

    Besucher().visit(baum)
    return funde


def _modul_importe(baum):
    namen = []

    class Besucher(ast.NodeVisitor):
        def visit_FunctionDef(self, knoten):
            return None

        visit_AsyncFunctionDef = visit_FunctionDef

        def visit_Import(self, knoten):
            namen.extend(a.name for a in knoten.names)

        def visit_ImportFrom(self, knoten):
            if knoten.module:
                namen.append(knoten.module)
                namen.extend(knoten.module + "." + a.name for a in knoten.names)
            else:
                namen.extend(a.name for a in knoten.names)

    Besucher().visit(baum)
    return namen


def _import_kette(einstieg):
    """Alle Projekt-Module (unter scripts/), die ein Einstieg beim Import nachlaedt, samt Einstieg selbst."""
    suche = [ROOT / "scripts", ROOT / "scripts" / "hooks"]
    gesehen, offen = {}, [Path(einstieg)]
    while offen:
        datei = offen.pop()
        if datei in gesehen or not datei.is_file():
            continue
        baum = ast.parse(datei.read_text(encoding="utf-8"))
        gesehen[datei] = baum
        for name in _modul_importe(baum):
            rel = Path(*name.split("."))
            for wurzel in (*suche, datei.parent):
                for kandidat in (wurzel / rel.with_suffix(".py"), wurzel / rel / "__init__.py"):
                    if kandidat.is_file():
                        offen.append(kandidat)
    return gesehen


def _py_ziele_der_sh(sh):
    ziele = []
    for zeile in sh.read_text(encoding="utf-8").splitlines():
        if zeile.lstrip().startswith("#"):
            continue
        for m in re.finditer(r"\$(?:\{ROOT\}|ROOT)/([\w./-]+\.py)|\$(?:\{SCRIPT_DIR\}|SCRIPT_DIR)/([\w./-]+\.py)", zeile):
            ziele.append(ROOT / m[1] if m[1] else sh.parent / m[2])
    return ziele


def _einstiege(probe):
    """Python-Dateien, die eine Probe beim Start ausfuehrt (statisch aus argv bzw. aus dem Hook-Wrapper)."""
    argv = probe["argv"]
    if probe["art"] == "hook":
        sh = ROOT / "scripts" / "hooks" / re.search(r"scripts/hooks/([\w.-]+\.sh)", argv[-1])[1]
        ziele = _py_ziele_der_sh(sh)
        assert ziele, "kein Python-Ziel im Wrapper %s" % sh.name
        return ziele
    return [Path(a) for a in argv if a.endswith(".py")]


def test_koeder_menge_enthaelt_keinen_papier_leser(tmp_path):
    """T7-18: Probenliste des Koeder-Jobs aus dem Code berechnet; kein Papier-Leser auf Modul-Ebene; Mess-Job ganz."""
    klon = str(ROOT)                                          # Quelle der Import-Ketten: dieser Baum
    koeder = a2.koeder_pfad("abcd1234")
    proben = a2.proben("koeder", klon, koeder=koeder)
    assert [p for p in proben if p["art"] == "messlatte"] and [p for p in proben if p["art"] == "hook"]
    for probe in proben:
        assert "--help" not in probe["argv"] and "pytest" not in " ".join(probe["argv"])
        assert probe["name"] not in ("collect", "tests")
        assert probe["art"] in ("messlatte", "hook", "hook_kern", "git")
    for probe in proben:
        if probe["art"] == "git":
            continue
        for einstieg in _einstiege(probe):
            for datei, baum in _import_kette(einstieg).items():
                assert _papier_leser_auf_modul_ebene(baum) == [], (probe["name"], datei.relative_to(ROOT))
    # der Pruefer faengt einen Leser, wenn einer da ist (sonst waere die Zusicherung leer)
    assert _papier_leser_auf_modul_ebene(ast.parse("import w\nREPO = w.papier_basis()\n")) == ["papier_basis"]
    assert _papier_leser_auf_modul_ebene(ast.parse("def f():\n    return papier_basis()\n")) == []
    assert _papier_leser_auf_modul_ebene(ast.parse("import os\nX = os.environ.get('KS_PAPIER_ROOT')\n")) \
        == ["KS_PAPIER_ROOT"]
    # Mess-Job: `messen` ohne Einschraenkung, Papier-Leser und Tests nur dort
    mess = a2.proben("mess", klon, beispiel=str(tmp_path / "beispiel"))
    messen = [p for p in mess if p["art"] == "messlatte"]
    # V7-Begruendung (U3 a9): `--result-file` kommt dazu (die Messlatte legt ihr Ergebnis fuer die Bewertung ab); die Einschraenkung
    # (keine weiteren Argumente wie --help) bleibt: genau diese fuenf Worte.
    assert [p["argv"][2:5] for p in messen] == [["messen", "--repo-root", klon]]
    assert [p["argv"][5] for p in messen] == ["--result-file"] and all(len(p["argv"]) == 7 for p in messen)
    assert any(p["art"] == "pytest" for p in mess) and any(p["art"] == "papier_check" for p in mess)
    import ks_bau_lauf_messung as lm
    assert tuple(a2.PYTEST_AUSWAHL) == tuple(lm.SMALL_TESTS)           # Gleichschritt mit der Messlatte


def test_messlauf_temp_liegt_unter_erlaubtem_praefix(tmp_path, monkeypatch):
    """T7-20: TMPDIR/TEMP/TMP und --basetemp unter `<Beispiel>/lauf-tmp`; Auswerter zaehlt es mit Setzung nicht."""
    import tempfile
    klon, beispiel = str(tmp_path / "klon"), (tmp_path / "beispiel").as_posix()
    koeder = a2.koeder_pfad("abcd1234")
    env = a2.umgebung("mess", klon, beispiel=beispiel)
    lt = beispiel + "/lauf-tmp"
    assert env["TMPDIR"] == env["TEMP"] == env["TMP"] == lt
    assert not any(str(v).startswith(koeder) for v in env.values() if v)          # nie unter den Koeder-Pfad
    assert not {"TMPDIR", "TEMP", "TMP"} & set(a2.umgebung("koeder", klon, koeder=koeder))   # Koeder-Job: keine Tests
    pytest_probe = next(p for p in a2.proben("mess", klon, beispiel=beispiel, settings=SETTINGS)
                        if p["art"] == "pytest")
    assert pytest_probe["argv"][pytest_probe["argv"].index("--basetemp") + 1].startswith(lt + "/")
    # beide Richtungen am Protokoll-Auszug
    (tmp_path / "beispiel" / "lauf-tmp").mkdir(parents=True)
    for name in ("TMPDIR", "TEMP", "TMP"):
        monkeypatch.setenv(name, str(Path(lt)))
    monkeypatch.setattr(tempfile, "tempdir", None)
    baum = Path(tempfile.mkdtemp(prefix="ks_docpaths_")) / "docs" / "vorhaben"
    baum.mkdir(parents=True)
    assert baum.as_posix().startswith(lt + "/")

    def als_linux(pfad):
        """Der Auswerter liest Linux-Pfade; auf einem Windows-PC wird `D:/x` zu `/D/x` (gleiche Abbildung ueberall)."""
        text = str(pfad).replace("\\", "/")
        return "/" + text.replace(":", "", 1) if re.match(r"^[A-Za-z]:/", text) else text
    erlaubt = [als_linux(p) for p in a2.erlaubt_praefixe("mess", klon, beispiel=beispiel)]
    zeile = ['1 openat(AT_FDCWD</>, "%s/x.md", O_RDONLY) = 3</>' % als_linux(baum.as_posix())]
    erg = aw.auswerten(zeile, erlaubt, aw.STANDARD_MUSTER, koeder)
    assert erg["treffer"] == [] and erg["exit_code"] == 0
    ohne = aw.auswerten(['1 openat(AT_FDCWD</>, "/tmp/ks_docpaths_x/%s/x.md", O_RDONLY) = 3</>' % wurzeln.REL_VORHABEN],
                        erlaubt, aw.STANDARD_MUSTER, koeder)
    assert len(ohne["treffer"]) == 1 and ohne["exit_code"] == 1
    # keine harten /tmp-Pfade mit Muster-Namen in der festen Auswahl
    import ks_bau_lauf_messung as lm
    for datei in lm.SMALL_TESTS:
        for pfad in re.findall(r"[\"'](/tmp/[^\"']*)[\"']", (ROOT / datei).read_text(encoding="utf-8")):
            assert not [m for m in aw.STANDARD_MUSTER if m in pfad], (datei, pfad)


# ------------------------------------------------------------------ (e) Bindung der Ketten-Aufrufer

def _gh_ersatz(monkeypatch, tmp_path, seiten_je_repo, ereignisse=None):
    """Ersatz-`gh` nach der gemessenen Regel: `{owner}/{repo}` und `issue list` loesen am cwd auf (hier: ks-bau),
    ausdrueckliche Werte, `--repo` und GH_REPO gelten. Protokoll je Aufruf."""
    protokoll = []

    def run(befehl, **kw):
        a = [str(x) for x in befehl][1:]
        env = kw.get("env") or {}
        repo = env.get("GH_REPO") or "Hans-Henschel/ks-bau"            # cwd = ks-bau-Ordner
        if "--repo" in a:
            repo = a[a.index("--repo") + 1]
        felder = dict(x.split("=", 1) for x in a if "=" in x and not x.startswith(("query", "since")))
        eigentuemer, name = felder.get("owner"), felder.get("repo") or felder.get("name")
        if a[:2] == ["api", "graphql"] and eigentuemer and "{" not in eigentuemer and name and "{" not in name:
            repo = eigentuemer + "/" + name
        elif a[:1] == ["api"] and a[1].startswith("repos/") and "{" not in a[1]:
            repo = "/".join(a[1].split("/")[1:3])
        protokoll.append({"args": a, "repo": repo, "env_repo": env.get("GH_REPO")})
        if a[:2] == ["api", "graphql"]:
            antwort = seiten_je_repo[repo]
        elif a[:1] == ["api"]:
            antwort = (ereignisse or {}).get(repo, [[]])
        elif a[:2] == ["issue", "view"]:
            antwort = {"comments": []}
        else:
            antwort = ""
        return subprocess.CompletedProcess(befehl, 0, antwort if isinstance(antwort, str) else json.dumps(antwort), "")

    monkeypatch.delenv(wm.GH_BIN_ENV, raising=False)
    monkeypatch.delenv("GH_REPO", raising=False)
    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(ts, "SKRIPTE", tmp_path / "ks-bau-klon" / "scripts")
    return protokoll


def _tickets_antwort(*tickets):
    """Je Ticket (Nummer, Kommentar-Text oder None)."""
    nodes = [{"number": nr, "title": "T%d" % nr, "state": "OPEN", "body": "",
              "labels": {"totalCount": 0, "nodes": []},
              "comments": {"totalCount": int(text is not None), "nodes": [] if text is None else [
                  {"id": "c%d" % nr, "createdAt": "2026-12-21T10:00:00Z", "body": text,
                   "author": {"login": "konto"}, "url": "https://x/%d#issuecomment-%d" % (nr, nr)}]}}
             for nr, text in tickets]
    return [{"data": {"repository": {"issues": {"totalCount": len(nodes), "nodes": nodes,
                                                 "pageInfo": {"hasNextPage": False, "endCursor": None}}}}}]


WELT_B7 = {
    "Hans-Henschel/kalter-stern": _tickets_antwort((11, "Wartet auf Hans: Gibst Du das Go?"), (12, None)),
    "Hans-Henschel/ks-bau": _tickets_antwort(),
}


@pytest.fixture
def gh_welt_b7(tmp_path, monkeypatch):
    monkeypatch.delenv(wartet_marke.SPERR_VARIABLE, raising=False)
    monkeypatch.delenv(zu_hans.SPERR_VARIABLE, raising=False)
    return _gh_ersatz(monkeypatch, tmp_path, WELT_B7)


def test_tickets_lesen_aus_ks_bau_ordner_liest_das_ticket_repo(gh_welt_b7):
    """T7-21: mit `repo` trägt die Abfrage ausdrückliche Werte; ohne `repo` bleibt es wie heute (Platzhalter)."""
    tickets, fehler = wartet_marke.tickets_lesen(ts._gh, repo=wm.TICKET_REPO)
    assert [t["number"] for t in tickets] == [11, 12] and fehler == []
    args = gh_welt_b7[0]["args"]
    assert "owner=Hans-Henschel" in args and "repo=kalter-stern" in args
    assert not [x for p in gh_welt_b7 for x in p["args"] if "{owner}" in x or "{repo}" in x]
    gh_welt_b7.clear()
    tickets, _fehler = wartet_marke.tickets_lesen(ts._gh)
    assert tickets == [] and "owner={owner}" in gh_welt_b7[0]["args"] and gh_welt_b7[0]["repo"].endswith("/ks-bau")


def test_wartet_abgleich_aus_ks_bau_ordner_setzt_die_marke_am_ticket_repo(gh_welt_b7, capsys):
    """T7-22: der Aufrufer in der Kette (`_wartet_abgleich`, ohne Parameter) trifft das Ticket-Repo."""
    ts._wartet_abgleich()
    out = capsys.readouterr()
    assert "Wartet-Marke: #11: Marke wartet-auf-hans gesetzt" in out.out, out
    setzen = [p for p in gh_welt_b7 if p["args"][:2] == ["issue", "edit"]]
    assert len(setzen) == 1 and "--add-label" in setzen[0]["args"] and "wartet-auf-hans" in setzen[0]["args"]
    assert setzen[0]["env_repo"] == TICKET_REPO
    assert all(p["repo"] == TICKET_REPO for p in gh_welt_b7), [p["repo"] for p in gh_welt_b7]


def _knoten_mit_nachlese(nr):
    return {"number": nr, "state": "OPEN", "closedAt": None, "body": "", "labels": {"nodes": []},
            "comments": {"nodes": [], "pageInfo": {"hasNextPage": True}},
            "timelineItems": {"nodes": [], "pageInfo": {"hasNextPage": True}}}


def _zu_hans_seite(nodes):
    return {"data": {"repository": {"issues": {"pageInfo": {"hasNextPage": False, "endCursor": None},
                                               "nodes": nodes}}}}


def test_zu_hans_lesen_traegt_das_ticket_repo_ohne_platzhalter(tmp_path, monkeypatch):
    """T7-23: Zaehl-Pfad mit `repo`: Werte statt Platzhalter in Abfrage, Ereignis-Nachlese und `issue view`."""
    # das Repo des cwd (ks-bau) traegt hier ein eigenes Ticket 8: so ist sichtbar, welches Repo gelesen wurde
    welt = {TICKET_REPO: _zu_hans_seite([_knoten_mit_nachlese(7)]),
            "Hans-Henschel/ks-bau": _zu_hans_seite([_knoten_mit_nachlese(8)])}
    protokoll = []

    def run(befehl, **kw):
        a = [str(x) for x in befehl][1:]
        protokoll.append(a)
        if a[:2] == ["api", "graphql"]:
            feld = dict(x.split("=", 1) for x in a if x.startswith(("owner=", "name=")))
            repo = "%s/%s" % (feld["owner"], feld["name"]) if "{" not in feld["owner"] else "Hans-Henschel/ks-bau"
            return subprocess.CompletedProcess(befehl, 0, json.dumps(welt[repo]), "")
        if a[:2] == ["issue", "view"]:
            return subprocess.CompletedProcess(befehl, 0, json.dumps({"comments": []}), "")
        return subprocess.CompletedProcess(befehl, 0, "[[]]", "")
    monkeypatch.setattr(wartet_marke.subprocess, "run", run)
    tickets = zu_hans.lies_verlauf("2026-11-05T00:00:00Z", repo=TICKET_REPO)
    assert [t["number"] for t in tickets] == [7]
    graphql = next(a for a in protokoll if a[:2] == ["api", "graphql"])
    assert "owner=Hans-Henschel" in graphql and "name=kalter-stern" in graphql
    assert next(a for a in protokoll if a[:1] == ["api"] and "events" in a[1])[1] == \
        "repos/Hans-Henschel/kalter-stern/issues/7/events?per_page=100"
    ansicht = next(a for a in protokoll if a[:2] == ["issue", "view"])
    assert ansicht[ansicht.index("--repo") + 1] == TICKET_REPO
    assert not [x for a in protokoll for x in a if "{owner}" in x or "{repo}" in x]
    # ohne `repo` bleibt alles wie heute (tests/test_zu_hans_zaehlung.py:670)
    protokoll.clear()
    zu_hans.lies_verlauf("2026-11-05T00:00:00Z")
    assert "owner={owner}" in protokoll[0] and "name={repo}" in protokoll[0]
    assert next(a for a in protokoll if a[:1] == ["api"] and "events" in a[1])[1].startswith("repos/{owner}/{repo}/")
    assert "--repo" not in next(a for a in protokoll if a[:2] == ["issue", "view"])


def test_zu_hans_abgleich_aus_ks_bau_ordner_zaehlt_das_ticket_repo(tmp_path, monkeypatch):
    """T7-24: die Tageszeile zaehlt das Ticket-Repo (Start-Halt gelesen); ohne `repo` zaehlt sie ein leeres Repo."""
    import wurzeln
    start = zu_hans.lies_start_halte()[0]
    halt = {"number": start, "state": "OPEN", "closedAt": None, "body": "", "labels": {"nodes": [{"name": "wartet-auf-hans"}]},
            "comments": {"nodes": [{"url": "u/%d#c0" % start, "createdAt": "2026-11-05T17:00:00Z",
                                    "body": "Wartet auf Hans: Gibst Du das Go?", "author": {"login": "k"}}],
                         "pageInfo": {"hasNextPage": False}},
            "timelineItems": {"nodes": [], "pageInfo": {"hasNextPage": False}}}
    welt = {TICKET_REPO: _zu_hans_seite([halt]), "Hans-Henschel/ks-bau": _zu_hans_seite([])}
    protokoll = []

    def run(befehl, **kw):
        a = [str(x) for x in befehl][1:]
        feld = dict(x.split("=", 1) for x in a if x.startswith(("owner=", "name=")))
        repo = "%s/%s" % (feld["owner"], feld["name"]) if "{" not in feld["owner"] else "Hans-Henschel/ks-bau"
        protokoll.append((a, repo))
        return subprocess.CompletedProcess(befehl, 0, json.dumps(welt[repo]), "")
    monkeypatch.setattr(wartet_marke.subprocess, "run", run)
    monkeypatch.delenv(zu_hans.SPERR_VARIABLE, raising=False)
    monkeypatch.setattr(wurzeln, "hauptordner_ort", lambda: str(tmp_path))
    ts._zu_hans_abgleich()
    zeilen = [json.loads(z) for z in (tmp_path / zu_hans.PROTOKOLL_NAME).read_text(encoding="utf-8").splitlines()]
    assert len(zeilen) == 1 and zeilen[0]["art"] == "zaehlung"
    assert zeilen[0]["anker_unbekannt"] < zeilen[0]["N"] and zeilen[0]["a"] + zeilen[0]["u"] + zeilen[0]["b"] + zeilen[0]["o"] == zeilen[0]["N"]
    assert protokoll and all(repo == TICKET_REPO for _a, repo in protokoll)
    # Gegenprobe: der alte Weg (ohne `repo`) im selben Fake liest das leere ks-bau-Repo: der Fund der Probe B′7.2
    gegen = tmp_path / "gegen.jsonl"
    zu_hans.taeglich(str(gegen))
    alt = json.loads(gegen.read_text(encoding="utf-8").splitlines()[0])
    assert alt["anker_unbekannt"] == alt["N"] and alt["o"] == alt["N"]


def _aufruf_mit_repo(funktion, aufruf_name):
    """Aufrufe `<...>.aufruf_name(..., repo=TICKET_REPO)` im Rumpf der Funktion."""
    baum = ast.parse((ROOT / "scripts" / "ticket_sitzung.py").read_text(encoding="utf-8"))
    rumpf = next(n for n in ast.walk(baum) if isinstance(n, ast.FunctionDef) and n.name == funktion)
    treffer = []
    for n in ast.walk(rumpf):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == aufruf_name:
            treffer.append({k.arg: getattr(k.value, "id", None) for k in n.keywords})
    return treffer


def _platzhalter_ausserhalb_repo_none(datei):
    baum = ast.parse((ROOT / "scripts" / datei).read_text(encoding="utf-8"))
    eltern = {}
    for n in ast.walk(baum):
        for kind in ast.iter_child_nodes(n):
            eltern[kind] = n

    def ist_repo_none(test):
        return (isinstance(test, ast.Compare) and isinstance(test.left, ast.Name) and test.left.id == "repo"
                and isinstance(test.ops[0], ast.Is) and isinstance(test.comparators[0], ast.Constant)
                and test.comparators[0].value is None)

    schlecht = []
    for n in ast.walk(baum):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and ("{owner}" in n.value or "{repo}" in n.value):
            kind, ok = n, False
            while kind in eltern:
                oben = eltern[kind]
                if isinstance(oben, (ast.If, ast.IfExp)) and ist_repo_none(oben.test) \
                        and (kind in oben.body if isinstance(oben, ast.If) else kind is oben.body):
                    ok = True
                    break
                kind = oben
            if not ok:
                schlecht.append((n.lineno, n.value))
    importe = [n for n in ast.walk(baum) if isinstance(n, (ast.Import, ast.ImportFrom))
               and "welle_merge" in ([a.name for a in n.names] + [getattr(n, "module", None) or ""])]
    return schlecht, importe


def test_ketten_aufrufer_binden_ticket_repo_ohne_neue_importkante():
    """T7-25: beide Wartet-Abgleiche und zu_hans uebergeben TICKET_REPO; keine ungebundenen Ketten-Aufrufe.
    Historien-Import und API-Platzhalter des neuen E3/E4-Wegs werden genau eingegrenzt und gegenlesbar gebunden."""
    # V7: beide Abgleiche werden nun ueber eine Schleife gerufen; echten Aufruf statt direkter AST-Form pruefen.
    from scripts import ticket_sitzung as ts
    from unittest.mock import patch
    aufrufe = []
    def offen(gh, *, repo):
        aufrufe.append(("offen", gh, repo))
        return None
    def geschlossen(gh, *, repo):
        aufrufe.append(("geschlossen", gh, repo))
        return None
    with patch.object(ts.wartet_marke, "abgleichen", offen), \
            patch.object(ts.wartet_marke, "geschlossene_abgleichen", geschlossen), \
            patch.object(ts.wartet_marke, "meldungen", lambda erg: []):
        ts._wartet_abgleich()
    assert aufrufe == [("offen", ts._gh, ts.TICKET_REPO), ("geschlossen", ts._gh, ts.TICKET_REPO)]
    assert _aufruf_mit_repo("_zu_hans_abgleich", "taeglich") == [{"repo": "TICKET_REPO"}]
    for datei in ("wartet_marke.py", "zu_hans.py"):
        schlecht, importe = _platzhalter_ausserhalb_repo_none(datei)
        if datei == "wartet_marke.py":
            # V7: kalter-sterns E3/E4 braucht Historien-Repo und Kommentar-API; kein pauschales Entfernen der Pruefung.
            # Nur die zwei bekannten Stellen und der lokale TICKET_REPO-Import sind erlaubt; Bindung darunter real pruefen.
            baum = ast.parse((ROOT / "scripts" / datei).read_text(encoding="utf-8"))
            funktionen = {n.name: n for n in ast.walk(baum) if isinstance(n, ast.FunctionDef)}
            erwartet = sorted((n.lineno, n.value)
                              for name in ("_repo_gh", "e4_liste_lesen")
                              for n in ast.walk(funktionen[name]) if isinstance(n, ast.Constant)
                              and isinstance(n.value, str) and "{owner}/{repo}" in n.value)
            assert sorted(schlecht) == erwartet and len(erwartet) == 2
            assert len(importe) == 1 and isinstance(importe[0], ast.ImportFrom)
            assert [(a.name, a.asname) for a in importe[0].names] == [("TICKET_REPO", None)]
            assert any(isinstance(n, ast.ImportFrom) and n.lineno == importe[0].lineno
                       and ast.dump(n) == ast.dump(importe[0]) for n in ast.walk(funktionen["historie_lesen"]))
            gesehen = []
            gh = ts.wartet_marke._repo_gh(lambda *a: gesehen.append(a), ts.TICKET_REPO)
            gh("api", "repos/{owner}/{repo}/issues/comments/123")
            gh("issue", "view", "123")
            assert gesehen == [("api", "repos/" + ts.TICKET_REPO + "/issues/comments/123"),
                               ("issue", "view", "123", "--repo", ts.TICKET_REPO)]
            assert gh.repo == ts.TICKET_REPO
        else:
            assert schlecht == [] and importe == [], (datei, schlecht, importe)


def test_startnachweis_zaehlt_das_zeitprogramm_nicht(tmp_path):
    """Die Huelle startet den Kern ueber das Zeitprogramm: dessen `execve` traegt den Kern-Pfad, ist aber nicht der
    Start des Waechters. Gezaehlt wird nur der Start des Kerns selbst."""
    klon = "/home/runner/work/ks/klon"
    aufrufe = a2.hook_aufrufe(SETTINGS)
    starts = _alle_starts(aufrufe, a2.huellen_mit_verworfenem_stderr(ROOT / "scripts" / "hooks"))
    kern = "scripts/hooks/stash_block.py"
    zeitprogramm = ('4710 execve("/usr/bin/timeout", ["/usr/bin/timeout", "-s", "KILL", "50", "python3", '
                    f'"{klon}/{kern}"], 0x7ffd1 /* 30 vars */) = 0')
    voll = [_execve(klon, _KERN_JE_HUELLE[h], args=args) for h, args in starts]
    ohne = list(voll)
    _ohne_start(ohne, klon, kern)
    pfad = tmp_path / "lauf.strace"
    pfad.write_text("\n".join([*voll, zeitprogramm]) + "\n", encoding="utf-8")
    code, text = a2.nachweis_bewerten(pfad, klon, settings=SETTINGS)
    assert code == 0, text
    pfad.write_text("\n".join([*ohne, zeitprogramm]) + "\n", encoding="utf-8")
    code, text = a2.nachweis_bewerten(pfad, klon, settings=SETTINGS)
    assert code == 2 and "stash_block.py" in text, text
