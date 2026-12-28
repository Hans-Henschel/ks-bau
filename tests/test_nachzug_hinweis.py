"""#4033 E2/E7 (Python-Seite): der Stop-Hook misst immer und weist die Sitzung selbst an.

Nur die Systemgrenzen sind ersetzt: Orca-Versand, die gh-Lesung der Tafel (`halte_tafel._gh`/`subprocess.run`)
und die Uhr (`nachzug._monotonic`, `halte_tafel.time`). Keine Wartezeiten (H2), alles unter tmp_path (H5).
"""
import json
import os
import shutil
import subprocess
import sys
import types
from pathlib import Path

import pytest

from scripts import nachzug
import halte_tafel  # flach importiert wie in nachzug.py, damit die Attrappen dasselbe Modul treffen
from scripts.start_hilfe import verborgen_kwargs

ROOT = Path(__file__).resolve().parents[1]
VERBOTEN = ("compact", "neuer chat", "neuen chat")
BASH = shutil.which("bash")

# Eine Datei-Marke statt je Test: die Pruefung `testgate_klassen.py schwer` verlangt sie je Datei (oder an jedem Test).
pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Der Hook-Vertrag (Exit 0, stdin, stdout als JSON) liegt an der Prozessgrenze: Anlasser-Skript und Python.",
    zustaendig="SYS-ORCA-SELBSTSTART-01 #4033",
)


class Lesung:
    """Ersatz fuer `nachzug._h7_lesen`: gibt die gesetzte Antwort zurueck und merkt sich die Fristen."""

    def __init__(self):
        self.antwort = ("aus", None)
        self.zeiten = []

    def __call__(self, nr, zeit):
        self.zeiten.append(zeit)
        return self.antwort


class Uhr:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def auftrag(cwd, rolle="Ticket-Sitzung:", starter=None):
    text = "## Rolle\n%s Test\n\n## Erster Schritt\nx\n" % rolle
    if starter:
        text += "Starter: orca_session_id:%s\n" % starter
    (cwd / "Auftrag.md").write_text(text, encoding="utf-8")


@pytest.fixture
def welt(tmp_path, monkeypatch):
    cwd = tmp_path / "999999"
    cwd.mkdir()
    auftrag(cwd)
    monkeypatch.setenv(nachzug.MERK_ORDNER_ENV, str(tmp_path / "merker"))
    monkeypatch.delenv(nachzug.STILL_ENV, raising=False)
    monkeypatch.delenv(nachzug.ORCA_SESSION_ENV, raising=False)
    monkeypatch.setattr(nachzug, "_melde_ziel", lambda *a: (None, "kein GitHub-Eltern", None))
    orca = []
    monkeypatch.setattr(nachzug, "_orca_senden", lambda *a: orca.append(a))
    h7 = Lesung()
    monkeypatch.setattr(nachzug, "_h7_lesen", h7, raising=False)
    return types.SimpleNamespace(cwd=cwd, orca=orca, h7=h7, tmp=tmp_path)


@pytest.mark.parametrize("anfang, erwartet", [
    ("Mini:", None), ("Planer:", "planer"),
    ("Chef:", None), ("Manager:", "manager"),
    ("Ticket-Sitzung:", "ticket"),
])
def test_rolle_alt_und_neu_nachzug(tmp_path, anfang, erwartet):
    """E1e: Alt-Wert entfernt, Gegentest T2/T12: alte Zeilen bleiben rollenlos."""
    auftrag(tmp_path, rolle=anfang)
    assert nachzug._rolle(str(tmp_path)) == erwartet


def messen(w, prozent=70, zeit=1000, nachricht="ZWISCHENSTAND: x", sid="probe", **extra):
    daten = dict(cwd=str(w.cwd), session_id=sid, last_assistant_message=nachricht, **extra)
    nachzug._fuellstand_verarbeiten(daten, (prozent * 10, 1000, prozent, zeit))


def stand(w, sid="probe"):
    return json.loads(Path(nachzug._fuellstand_pfad(sid, str(w.cwd))).read_text())


def mess(w, ereignis=None):
    pfad = Path(nachzug.merk_ordner(), nachzug.MESS_LOG)
    if not pfad.exists():
        return []
    zeilen = [json.loads(z) for z in pfad.read_text().splitlines()]
    return [z for z in zeilen if ereignis is None or z["ereignis"] == ereignis]


def hinweise(capsys):
    return [z for z in capsys.readouterr().out.splitlines() if z.strip()]


@pytest.fixture
def claude(welt, monkeypatch, tmp_path):
    """Claude-Weg (werte=None): echte Sitzungsdatei, Bezug 1000 aus der Umgebung."""
    root = tmp_path / "projects"
    projekt = root / "projekt"
    projekt.mkdir(parents=True)
    monkeypatch.setenv("KS_CLAUDE_PROJECTS_DIR", str(root))
    monkeypatch.setenv("CLAUDE_CODE_AUTO_COMPACT_WINDOW", "1000")
    letzte = [0.0]

    def uhr():
        letzte[0] = max(__import__("time").time(), letzte[0] + 0.01)
        return letzte[0]

    monkeypatch.setattr(nachzug, "time", type("U", (), {"time": staticmethod(uhr)}))

    def datei(tokens, sid="probe"):
        (projekt / (sid + ".jsonl")).write_text(json.dumps({"sessionId": sid, "message": {
            "model": "claude-sonnet-5-5", "usage": {"input_tokens": tokens,
                "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}}}) + "\n", encoding="utf-8")
    return datei


# --- T2.1 ---------------------------------------------------------------------------------------------

# E1e: Alt-Wert entfernt, alter Füllstand-Weg separat in T18 unten.
@pytest.mark.parametrize("rolle", ["Ticket-Sitzung:", "Planer:", "Manager:"])
def test_ohne_starter_misst_und_weist_an(welt, claude, capsys, rolle):
    """T2.1 (Beispiel 1). Fängt: fehlende Messung, fehlenden Hinweis, Aussperren von Chef/Mini.
    Fängt nicht: wie Claude Code den Text im echten Zug behandelt."""
    auftrag(welt.cwd, rolle)
    claude(700)
    nachzug._fuellstand(dict(cwd=str(welt.cwd), session_id="probe", last_assistant_message="ZWISCHENSTAND: x"))
    ausgabe = json.loads(capsys.readouterr().out)
    kern = ausgabe["hookSpecificOutput"]
    assert kern["hookEventName"] == "Stop"
    text = kern["additionalContext"]
    assert "`h7` steht auf `aus`" in text and "neustart 999999 --selbst" in text and "Bezug:" in text
    assert welt.orca == []
    assert [z["entscheidung"] for z in mess(welt, "fuellstand")] == ["Hinweis"]
    assert mess(welt, "hinweis")[0]["art"] == "erst" and mess(welt, "hinweis")[0]["stellung"] == "aus"
    assert mess(welt, "zugestellt")[0]["weg"] == "stop-hook"
    assert stand(welt)["selbst"] == "erledigt" and stand(welt)["h7_gelesen"] == "aus"


def test_fuellstand_reicht_cwd_an_zuordnung_durch(welt, claude, capsys, tmp_path):
    """Umzug G:->D:: dieselbe Sitzung in zwei Projekt-Ordnern; nur der Ordner des CWD (30 %) darf zählen, nicht der
    andere (70 %). Fängt: nachzug ruft claude() ohne cwd (dann mehrdeutig, keine Messung).
    Fängt nicht: Zuordnung ohne CWD-Treffer (Test in test_kontext_fuellstand)."""
    import kontext_fuellstand
    auftrag(welt.cwd)
    claude(700)                                        # Ordner "projekt": 70 %, passt nicht zum CWD
    eigener = tmp_path / "projects" / kontext_fuellstand.projekt_ordner_name(welt.cwd)
    eigener.mkdir()
    (eigener / "probe.jsonl").write_text(json.dumps({"sessionId": "probe", "message": {
        "model": "claude-sonnet-5-5", "usage": {"input_tokens": 300, "cache_read_input_tokens": 0,
                                                "cache_creation_input_tokens": 0}}}) + chr(10), encoding="utf-8")
    nachzug._fuellstand(dict(cwd=str(welt.cwd), session_id="probe", last_assistant_message="ZWISCHENSTAND: x"))
    assert [z["entscheidung"] for z in mess(welt, "fuellstand")] == ["unter Schwelle"]


def test_ohne_ordner_oder_rolle_schweigt_ohne_merker(welt, capsys, tmp_path):
    """T2.1b (Beispiel 7): Regressionsschutz, grün auf altem Stand. Fängt: Hinweis in Hans' Hauptordner-Chats.
    Fängt nicht: eine `Auftrag.md`, die ein Fremdprozess in einen Nicht-Ticket-Ordner legt."""
    haupt = tmp_path / "Bau_System"
    (haupt / ".git").mkdir(parents=True)
    ohne_rolle = tmp_path / "888888"
    ohne_rolle.mkdir()
    (ohne_rolle / "Auftrag.md").write_text("# nur ein Kopf\nx\n", encoding="utf-8")
    for cwd in (haupt, ohne_rolle):
        nachzug._fuellstand_verarbeiten(dict(cwd=str(cwd), session_id="probe",
                                             last_assistant_message="ZWISCHENSTAND: x"), (700, 1000, 70, 1000))
        assert capsys.readouterr().out == ""
        assert not Path(nachzug._fuellstand_pfad("probe", str(cwd))).exists()
    assert mess(welt) == []


# --- T2.2 bis T2.4: Zaehler ist der ganze Schleifenschutz -----------------------------------------------

def test_stop_hook_active_wird_nur_protokolliert(welt, capsys):
    """T2.2 (Beispiel 4a). Rot gegen die Fassung „bei true nie senden“. Fängt: verlorenen Erst-Hinweis.
    Fängt nicht: Claudes Cap von 8."""
    messen(welt, stop_hook_active=True)
    assert len(hinweise(capsys)) == 1
    assert stand(welt)["selbst"] == "erledigt"
    assert mess(welt, "fuellstand")[0]["stop_hook_active"] is True


def test_unter_schwelle_schweigt_aber_misst(welt, capsys, tmp_path):
    """T2.3 (Beispiel 3). Fängt: Fehlalarm, Messen im Hauptordner. Fängt nicht: Schwanken um 65 %."""
    messen(welt, 40)
    assert capsys.readouterr().out == ""
    assert stand(welt)["lage"] == "unter"
    assert [z["entscheidung"] for z in mess(welt)] == ["unter Schwelle"]
    assert welt.h7.zeiten == []                       # unter der Schwelle wird h7 nie gelesen


@pytest.mark.parametrize("folge,erwartet", [
    ([False, True, False, False], [1, 1, 0, 0]),      # Lauf A: false zuerst
    ([True, False, False], [1, 1, 0]),                # Lauf B: true zuerst (die Luecke)
])
def test_zaehler_ist_der_ganze_schleifenschutz(welt, capsys, folge, erwartet):
    """T2.4 (Beispiel 4b), Läufe A und B. Rot gegen ein Gate bei `true` und gegen eine Fassung ohne Zähler."""
    zahlen = []
    for i, aktiv in enumerate(folge):
        messen(welt, zeit=1000 + i, stop_hook_active=aktiv)
        zahlen.append(len(hinweise(capsys)))
    assert zahlen == erwartet
    assert stand(welt)["selbst"] == "wiederholt"


def test_zaehler_lauf_c_unter_schwelle_setzt_zurueck(welt, capsys):
    """T2.4 Lauf C: `lage` fällt auf `unter` und steigt wieder -> neuer Erst-Hinweis."""
    messen(welt, zeit=1000)
    messen(welt, zeit=1001)
    assert len(hinweise(capsys)) == 2
    messen(welt, 20, zeit=1002)
    assert stand(welt)["selbst"] == "offen"
    messen(welt, zeit=1003)
    assert len(hinweise(capsys)) == 1
    assert [z["art"] for z in mess(welt, "hinweis")][-1] == "erst"


def _nachfolge(w, zustand, alt):
    pfad = nachzug._nachfolge_pfad(w.cwd, "999999")
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text(json.dumps({"zustand": zustand, "alt": alt, "zeichen": "z", "eigner": {}}), encoding="utf-8")


@pytest.mark.parametrize("zustand,alt,erwartet", [
    ("anmeldung", "eigene", 0), ("wartet", "eigene", 0), ("startet", "eigene", 0), ("starter", "eigene", 0),
    ("unklar", "eigene", 0), ("ruecknahme_offen", "eigene", 0),                        # laufend/gesperrt: schweigt
    ("erledigt", "eigene", 1), ("fehler", "eigene", 1), ("abgebrochen", "eigene", 1),  # beendet: unterdrückt nichts
    ("zurueckgezogen", "eigene", 1), ("chat_geschlossen", "eigene", 1),
    ("anmeldung", "fremde", 1),                                                          # fremdes `alt`: nichts
])
def test_zaehler_lauf_d_laufender_merker_der_eigenen_sitzung(welt, monkeypatch, capsys, zustand, alt, erwartet):
    """T2.4 Lauf D. Fängt: Hinweis trotz Anmeldung. Fängt nicht: Merker einer toten Anmeldung (Zustand `fehler`
    wird als beendet gewertet, bewusst: Fehlerzustände meldet der Warte-Prozess selbst)."""
    monkeypatch.setenv(nachzug.ORCA_SESSION_ENV, "eigene")
    _nachfolge(welt, zustand, alt)
    messen(welt)
    assert len(hinweise(capsys)) == erwartet


def test_laufender_merker_bei_unlesbarer_eigener_id_schweigt_beendeter_nicht(welt, capsys):
    """Ist die eigene Orca-Id im Hook nicht lesbar: laufender Zustand schweigt, beendeter nicht."""
    _nachfolge(welt, "wartet", "irgendwer")
    messen(welt)
    assert hinweise(capsys) == []
    _nachfolge(welt, "erledigt", "irgendwer")
    messen(welt, zeit=1100)
    assert len(hinweise(capsys)) == 1


def test_unlesbarer_nachfolge_merker_hinweis_geht_hinaus(welt, capsys):
    pfad = nachzug._nachfolge_pfad(welt.cwd, "999999")
    pfad.parent.mkdir(parents=True)
    pfad.write_text("{kaputt", encoding="utf-8")
    messen(welt)
    assert len(hinweise(capsys)) == 1


def test_zaehler_lauf_e_fertig_schweigt_neue_arbeit_wird_gemessen(welt, capsys):
    """T2.4 Lauf E (Beispiel 4c): FERTIG still, Zähler unverändert; danach ZWISCHENSTAND weist an."""
    messen(welt, nachricht="FERTIG: ok", zeit=1000)
    assert capsys.readouterr().out == ""
    assert not Path(nachzug._fuellstand_pfad("probe", str(welt.cwd))).exists()
    messen(welt, zeit=1100)
    assert len(hinweise(capsys)) == 1


def test_mit_starter_beides(welt, capsys, monkeypatch):
    """T2.5 (Beispiel 6). Fängt: Verlust des Starter-Wegs. Fängt nicht: echte Zustellung."""
    auftrag(welt.cwd, starter="mini")
    messen(welt)
    assert len(welt.orca) == 1 and welt.orca[0][0] == "mini" and "KONTEXT ticket-999999" in welt.orca[0][1]
    assert len(hinweise(capsys)) == 1


# --- T2.7 Prozess ----------------------------------------------------------------------------------------

@pytest.mark.skipif(not BASH, reason="bash fehlt")
def test_hook_prozess_stdout_ist_json_exit_0(tmp_path):
    """T2.7. Fängt: Weitergabe durch das Shell-Skript, Zeichensatz. Fängt nicht: Claude Code selbst.
    gh ist ein Programm aus tmp_path, das nur die Tafel-Antwort schreibt (kein Netz)."""
    cwd = tmp_path / "999999"
    cwd.mkdir()
    auftrag(cwd)
    root = tmp_path / "projects" / "p"
    root.mkdir(parents=True)
    (root / "probe.jsonl").write_text(json.dumps({"sessionId": "probe", "message": {
        "model": "claude-sonnet-5-5", "usage": {"input_tokens": 700, "cache_read_input_tokens": 0,
                                                "cache_creation_input_tokens": 0}}}) + "\n", encoding="utf-8")
    gh = tmp_path / "fake_gh.py"
    # #5423: Kindprozess-Attrappe benutzt denselben reinen REST-Daten-Helfer.
    gh.write_text("import json, sys\nsys.path.insert(0, " + repr(str(ROOT / "tests")) + ")\n"
                  "from _gh_kommentar_seiten import rest_antwort\n"
                  "print(json.dumps(rest_antwort(sys.argv[1:], {'body': '', 'comments': "
                  "[{'body': 'Halte-Tafel: h7=aus', 'createdAt': '2026-12-10T10:00:00Z'}]})))\n",
                  encoding="utf-8")
    env = dict(os.environ, KS_CLAUDE_PROJECTS_DIR=str(tmp_path / "projects"), CLAUDE_CODE_AUTO_COMPACT_WINDOW="1000",
               KS_GH_BIN=json.dumps([sys.executable, str(gh)]), PYTHONIOENCODING="utf-8",
               **{nachzug.MERK_ORDNER_ENV: str(tmp_path / "merker")})
    env.pop(nachzug.STILL_ENV, None)
    p = subprocess.run([BASH, str(ROOT / "scripts" / "hooks" / "nachzug_melder.sh"), "--fuellstand"],
                       input=json.dumps(dict(cwd=str(cwd), session_id="probe",
                                             last_assistant_message="ZWISCHENSTAND: x")).encode("utf-8"),
                       capture_output=True, env=env, timeout=60, cwd=str(tmp_path), **verborgen_kwargs())
    assert p.returncode == 0, p.stderr
    text = json.loads(p.stdout.decode("utf-8"))["hookSpecificOutput"]["additionalContext"]
    assert "`h7` steht auf `aus`" in text and "neustart 999999 --selbst" in text


# --- E1d (#4834): alte Auftragsdateien und der echte Hook-Aufruf --------------------------------------------

def test_t8_alter_auftrag_ist_aktiv(welt):
    """E1e: Alt-Wert entfernt, Gegentest T2/T12: alte Zeile wird nicht mehr still aktiv."""
    zeile = ("Mini: Du führst dieses Ticket als Delegator, delegierst nur und baust und planst nie selbst. "
             "Lies `.opencode/agent/ks-steuer.md` und `gh issue view 1321 --comments`.")
    (welt.cwd / "Auftrag.md").write_text("# Auftrag zu Ticket #1321: x\n\n## Rolle\n%s\n\n## Ziel\ny\n" % zeile,
                                         encoding="utf-8")
    assert nachzug._rolle(str(welt.cwd)) is None
    assert nachzug._aktiv(str(welt.cwd)) is False
    assert "Rollen-Zeile veraltet" in nachzug._veraltet(str(welt.cwd))


@pytest.mark.parametrize("anfang", ["Mini:", "Planer:", "Chef:", "Manager:"])
def test_t14_hook_stop_liest_alte_und_neue_anfaenge(tmp_path, anfang):
    """T14/B8 (Konsumenten-Pfad): `bash nachzug_melder.sh --stop` wie der Harness (stdin, CLAUDE_PROJECT_DIR).
    Der Anlasser ist fail-open (Exit 0 auch bei Import-Fehler); darum belegt erst die Datei `*.ruhe.json` mit
    `ruhig`, dass nachzug.py samt neuem Modul wirklich bis zum Ruhe-Zustand lief. Kein Versand (Fake-Programm).
    Kein skipif: fehlt bash, scheitert der Test laut (der Konsumenten-Pfad bleibt nie ungeprueft)."""
    assert BASH, "bash fehlt: der echte Hook-Aufruf (B8) kann nicht geprueft werden"
    (tmp_path / ".git").mkdir()
    (tmp_path / "Auftrag.md").write_text("# Auftrag zu Ticket #9:\n\n## Rolle\n%s #9\n" % anfang, encoding="utf-8")
    fake = tmp_path / "fake_orca.py"
    fake.write_text("pass\n", encoding="utf-8")
    env = dict(os.environ, CLAUDE_PROJECT_DIR=ROOT.as_posix(), PYTHONIOENCODING="utf-8",
               KS_ORCA_BIN=json.dumps([sys.executable, str(fake)]),
               **{nachzug.MERK_ORDNER_ENV: str(tmp_path / "merk")})
    env.pop(nachzug.STILL_ENV, None)
    eingabe = dict(session_id="e1d-t14", turn_id="t1", hook_event_name="Stop", cwd=str(tmp_path),
                   stop_hook_active=False, background_tasks=[])
    p = subprocess.run([BASH, str(ROOT / "scripts" / "hooks" / "nachzug_melder.sh"), "--stop"],
                       input=json.dumps(eingabe).encode("utf-8"), capture_output=True, env=env,
                       timeout=60, cwd=str(tmp_path), **verborgen_kwargs())
    assert p.returncode == 0, p.stderr
    assert p.stdout == b"", p.stdout
    zustaende = [json.loads(f.read_text(encoding="utf-8")) for f in (tmp_path / "merk").glob("*.ruhe.json")]
    # E1e: Alt-Wert entfernt, Gegentest T9: kein Ruhe-Zustand mit alter Zeile.
    if anfang in ("Mini:", "Chef:"):
        assert zustaende == []
    else:
        assert zustaende and zustaende[0]["zustand"] == "ruhig", p.stderr


# --- E1e: Waechter T13/T14/T18 (keine Rollenfunktion bei alter Zeile) --------------------------------------

@pytest.mark.parametrize("anfang", ["Mini:", "Chef:", "Planer:", "Manager:", "Ticket-Sitzung:"])
@pytest.mark.parametrize("unterdrueckt", [None, "agent_id", "still"])
def test_e1e_t13_eingabe_waechter(welt, monkeypatch, capsys, anfang, unterdrueckt):
    """T13: echte Leser-Ausgabe; alt laut mit gezieltem Befehl, neue Rollen und Helfer ohne Warnung."""
    auftrag(welt.cwd, anfang)
    daten = dict(cwd=str(welt.cwd), session_id="waechter", prompt="weiter", hook_event_name="UserPromptSubmit")
    if unterdrueckt == "agent_id":
        daten["agent_id"] = "helfer"
    if unterdrueckt == "still":
        monkeypatch.setenv(nachzug.STILL_ENV, "1")
    nachzug._lesen_und_melden(daten)
    out = capsys.readouterr().out
    if anfang in ("Mini:", "Chef:") and unterdrueckt is None:
        text = json.loads(out)["hookSpecificOutput"]["additionalContext"]
        assert nachzug._veraltet(welt.cwd) in text
        assert "sed -b -i" in text and str(welt.cwd / "Auftrag.md") in text
        assert nachzug._rolle(welt.cwd) is None and not nachzug._aktiv(welt.cwd)
    else:
        assert "Rollen-Zeile veraltet" not in out
        if unterdrueckt:
            assert out == ""
    assert welt.orca == []


@pytest.mark.parametrize("schalter", [None, "--start", "--stop"])
def test_e1e_t14_echter_hook_waechter(tmp_path, schalter):
    """T14: echter Anlasser, JSON am Prompt, Start/Stop bleiben stumm. Fängt nicht: echte Harness-App."""
    assert BASH, "bash fehlt: echter Hook-Weg nicht pruefbar"
    (tmp_path / ".git").mkdir()
    auftrag(tmp_path, "Mini:")
    env = dict(os.environ, CLAUDE_PROJECT_DIR=ROOT.as_posix(), PYTHONIOENCODING="utf-8",
               **{nachzug.MERK_ORDNER_ENV: str(tmp_path / "merk")})
    env.pop(nachzug.STILL_ENV, None)
    argv = [BASH, str(ROOT / "scripts/hooks/nachzug_melder.sh")] + ([schalter] if schalter else [])
    eingabe = dict(cwd=str(tmp_path), session_id="waechter", prompt="weiter", hook_event_name="UserPromptSubmit")
    p = subprocess.run(argv, input=json.dumps(eingabe).encode("utf-8"), capture_output=True,
                       env=env, timeout=60, cwd=tmp_path, **verborgen_kwargs())
    assert p.returncode == 0, p.stderr
    if schalter is None:
        text = json.loads(p.stdout.decode("utf-8"))["hookSpecificOutput"]["additionalContext"]
        assert nachzug._veraltet(tmp_path) in text
    else:
        assert p.stdout == b""
    assert not list((tmp_path / "merk").glob("*.ruhe.json"))


@pytest.mark.parametrize("weg", ["opencode", "claude"])
@pytest.mark.parametrize("anfang", ["Mini:", "Chef:", "Planer:"])
def test_e1e_t18_fuellstand_waechter(welt, claude, capsys, weg, anfang):
    """T18: echter CLI-Parser (OpenCode/Pi) bzw. Claude-Eingang, alt ohne Messung/Versand.
    Faengt nicht: die echte App-Konfiguration ausserhalb des Repos."""
    auftrag(welt.cwd, anfang)
    claude(100)  # neuer Planer bleibt unter der Meldeschwelle; echte Messung erlaubt.
    if weg == "opencode":
        assert nachzug.main(["--fuellstand", "--werkzeug", "opencode", "--tokens", "100", "--fenster", "1000",
                             "--prozent", "10", "--gemessen", "1000", "--sitzung", "probe",
                             "--cwd", str(welt.cwd)]) in (None, 0)
    else:
        nachzug._fuellstand(dict(cwd=str(welt.cwd), session_id="probe"))
    out = capsys.readouterr().out
    if anfang != "Planer:":
        text = json.loads(out)["hookSpecificOutput"]["additionalContext"] if weg == "claude" else out
        assert nachzug._veraltet(welt.cwd) in text and "sed -b -i" in text
        assert welt.orca == [] and mess(welt) == []
        assert not Path(nachzug._fuellstand_pfad("probe", str(welt.cwd))).exists()
    else:
        assert "Rollen-Zeile veraltet" not in out


def test_e1e_zug_waechter(welt, capsys):
    """S5b-Folgestelle: --zug meldet alt statt Git-Nachzug auszufuehren."""
    auftrag(welt.cwd, "Mini:")
    nachzug._zug(dict(cwd=str(welt.cwd)))
    assert nachzug._veraltet(welt.cwd) in capsys.readouterr().out


# --- T2.8 / T2.9 -------------------------------------------------------------------------------------------

def test_nachfolge_pfad_gleich_wurzeln_runtime_pfad(tmp_path):
    """T2.8. Fängt: stille Pfad-Abweichung."""
    import wurzeln
    assert nachzug._nachfolge_pfad(tmp_path, "4033") == wurzeln.runtime_pfad(tmp_path, "4033", "neustart_selbst.json")


def test_zustandsmengen_gleich_orca_ticket():
    """T2.9 (Mengen-Drift): die Kopien in nachzug.py sind die Mengen aus orca_ticket.py."""
    import orca_ticket
    assert nachzug.SELBST_AKTIV == orca_ticket.SELBST_AKTIV
    assert nachzug.SELBST_GESPERRT == orca_ticket.SELBST_GESPERRT
    assert nachzug.SELBST_ENDE == orca_ticket.SELBST_ENDE
    assert nachzug.ORCA_SESSION_ENV == orca_ticket.SESSION_VAR


def test_zwei_aufeinanderfolgende_abloesungen(welt, monkeypatch, capsys):
    """T2.9 (Beispiel 8). Rot gegen „Datei vorhanden -> schweigen“ (B bliebe still). Fängt: unterdrückten Hinweis
    der Nachfolgerin. Fängt nicht: echte Orca-Id-Vererbung an den Hook."""
    monkeypatch.setenv(nachzug.ORCA_SESSION_ENV, "A")
    messen(welt, sid="A")
    assert len(hinweise(capsys)) == 1                                   # A bekommt den Hinweis
    _nachfolge(welt, "anmeldung", "A")
    messen(welt, sid="A", zeit=1100)
    assert hinweise(capsys) == []                                       # A meldet an -> schweigt
    _nachfolge(welt, "erledigt", "A")                                   # A ist abgelöst
    monkeypatch.setenv(nachzug.ORCA_SESSION_ENV, "B")
    messen(welt, sid="B")
    assert len(hinweise(capsys)) == 1                                   # B bekommt ihn trotz des alten Merkers
    _nachfolge(welt, "anmeldung", "B")
    messen(welt, sid="B", zeit=1100)
    assert hinweise(capsys) == []                                       # nach B's Anmeldung schweigt B
    monkeypatch.setenv(nachzug.ORCA_SESSION_ENV, "C")                   # fremde Sitzung C, Merker `alt=A`
    _nachfolge(welt, "anmeldung", "A")
    messen(welt, sid="C")
    assert len(hinweise(capsys)) == 1


# --- T2.10 Text ---------------------------------------------------------------------------------------------

def test_anweisungstext_zweige_stellung_zuerst_ohne_compact():
    """T2.10 (Beispiel 2). Fängt: Wiedereinladung der Bitte, falsche Reihenfolge, fehlenden Grund-Satz.
    Fängt nicht: ob die Sitzung dem Text folgt (Echt-Betrieb-Probe)."""
    a = nachzug._hinweis_text("4033", "an", 70, 700, 1000, "Fenster des Werkzeugs")
    b_aus = nachzug._hinweis_text("4033", "aus", 70, 700, 1000, "Fenster des Werkzeugs")
    b_semi = nachzug._hinweis_text("4033", "semi", 70, 700, 1000, "Fenster des Werkzeugs")
    c = nachzug._hinweis_text("4033", None, 70, 700, 1000, "Fenster des Werkzeugs")
    assert a.startswith("`h7` steht auf `an`: Halt")
    assert b_aus.startswith("`h7` steht auf `aus`: starte Deine Nachfolge selbst")
    assert b_semi.startswith("`h7` steht auf `semi`: starte Deine Nachfolge selbst")
    assert c.startswith("Tafel unlesbar")
    for text in (a, b_aus, b_semi, c):
        assert text.index("Füllstand:") > text.index(":")                # Stellung vor Füllstand
        assert text.index("Füllstand:") > text.index(".")
        for verboten in VERBOTEN:
            assert verboten not in text.lower()
    assert "bitte Hans um nichts" in b_aus and "neustart 4033 --selbst" in b_aus and "konkreten Grund" in b_aus
    for text in (b_aus, b_semi):
        assert "Handgriff-Zeile" not in text
        assert "ziehe Stand-Notiz und Protokoll-Zeile" in text
        assert "offen) nach (Regel" in text
    assert "Hans die Wahl" not in b_aus
    assert "Hans wählt" in a and "Füllstand" in a
    assert "Tafel unlesbar" in c and "neustart 4033 --selbst" in c and "halte_tafel.py zeigen 4033 h7" in c
    # eine Quelle: die Konstanten des Moduls
    assert nachzug.HINWEIS_AN and nachzug.HINWEIS_SELBST and nachzug.HINWEIS_UNLESBAR


def test_starter_meldung_ohne_bitte_und_im_limit():
    for quelle in ("Schwelle geschaetzt aus Modell x", "aus der Umgebung", "eingetippt", "Fenster des Werkzeugs"):
        text = nachzug._fuellstand_text("999999", 100, 9999999, 9999999, quelle)
        assert len(nachzug.KONTEXT_WIEDERHOLUNG + text) <= 400
        for verboten in VERBOTEN:
            assert verboten not in text.lower()


# --- T2.11 / T2.12 / T2.13: h7-Lesung -------------------------------------------------------------------

def gh_antwort(stellung, args):
    from _gh_kommentar_seiten import rest_antwort
    daten = {"body": "", "comments": [{"body": "Halte-Tafel: h7=" + stellung,
                                       "createdAt": "2026-12-10T10:00:00Z"}]}
    # #5423: dieselben Journal-Daten an der echten REST-Prozessnaht.
    return json.dumps(rest_antwort(args[args.index("api"):], daten))


@pytest.fixture
def echte_lesung(welt, monkeypatch):
    """Die echte `_h7_lesen` und `halte_tafel.stellung()`; gemockt ist `subprocess.run` in `halte_tafel._gh()`."""
    echt_gh = halte_tafel._gh
    monkeypatch.setenv("KS_GH_BIN", "gh-attrappe")
    aufrufe, uhr = [], Uhr()

    class Lauf:
        verbrauch = []
        antwort = lambda self, args: subprocess.CompletedProcess(args, 0, gh_antwort("aus", args), "")  # noqa: E731
        fehler = None

    lauf = Lauf()

    def run(args, **kw):
        # #5423: Zeitverbrauch/Protokoll je Ticket-Lesung am Kopf; Seiten sind hier kostenlos.
        # Die Seiten-Gesamtfrist und echte Aufrufzahl pruefen die neuen Tests in test_halte_tafel.
        if not any("/comments?" in a for a in args):
            aufrufe.append(kw["timeout"])
            uhr.t += lauf.verbrauch.pop(0) if lauf.verbrauch else 0
        if lauf.fehler:
            # #5423: Seite 1 startet zuerst; ihr Fehler kann den Kopf verhindern.
            if any("/comments?" in a for a in args):
                aufrufe.append(kw["timeout"])
            raise lauf.fehler
        antwort = lauf.antwort(args)
        if any("/comments?" in a for a in args):
            try:
                json.loads(antwort.stdout)
            except ValueError:
                aufrufe.append(kw["timeout"])  # #5423: auch fruehe gh-/JSON-Fehler belegen.
        return antwort

    # der conftest ersetzt `_gh` durch eine Sperre; mit gesetztem KS_GH_BIN reicht sie an das echte `_gh` weiter
    monkeypatch.setattr(halte_tafel, "_gh", echt_gh)
    monkeypatch.setattr(halte_tafel, "subprocess", types.SimpleNamespace(
        run=run, TimeoutExpired=subprocess.TimeoutExpired))
    monkeypatch.setattr(halte_tafel, "time", types.SimpleNamespace(monotonic=uhr))
    monkeypatch.setattr(nachzug, "_monotonic", uhr)
    monkeypatch.setattr(nachzug, "_h7_lesen", _echt_h7_lesen, raising=False)
    return types.SimpleNamespace(aufrufe=aufrufe, uhr=uhr, lauf=lauf)


_echt_h7_lesen = getattr(nachzug, "_h7_lesen", None)   # fehlt auf dem alten Stand: der Test scheitert dann am Assert, nicht beim Einlesen


@pytest.mark.parametrize("stellung,beginn", [
    ("aus", "`h7` steht auf `aus`: starte"), ("semi", "`h7` steht auf `semi`: starte"),
    ("an", "`h7` steht auf `an`: Halt")])
def test_hook_liest_h7_zweiggenau(welt, echte_lesung, capsys, stellung, beginn):
    """T2.11 (1)-(3). Rot auf altem Stand (kein Lesen, ein gemeinsamer Text). Fängt: falschen Zweig."""
    echte_lesung.lauf.antwort = lambda args: subprocess.CompletedProcess(args, 0, gh_antwort(stellung, args), "")
    messen(welt)
    text = hinweise(capsys)[0]
    assert text.startswith(beginn)
    assert all(v not in text.lower() for v in VERBOTEN)
    assert len(echte_lesung.aufrufe) == 2


@pytest.mark.parametrize("fehler,rc", [("exit", 1), ("oserror", 0), ("zeit", 0), ("kaputt", 0)])
def test_hook_liest_h7_fehlerfaelle_geben_text_c(welt, echte_lesung, capsys, fehler, rc):
    """T2.11 (4)-(6): gh-Exit ≠ 0, OSError, Zeitüberschreitung, kaputte Antwort -> Text (c), nie (a).
    Das `timeout=` ist die Restfrist, nie mehr als H7_LESE_SEKUNDEN."""
    if fehler == "exit":
        echte_lesung.lauf.antwort = lambda args: subprocess.CompletedProcess(args, 1, "", "boom")
    elif fehler == "oserror":
        echte_lesung.lauf.fehler = OSError("kein gh")
    elif fehler == "zeit":
        echte_lesung.lauf.fehler = subprocess.TimeoutExpired("gh", 5)
    else:
        echte_lesung.lauf.antwort = lambda args: subprocess.CompletedProcess(args, 0, "{kein json", "")
    messen(welt)
    assert hinweise(capsys)[0].startswith("Tafel unlesbar")
    assert echte_lesung.aufrufe and all(t <= nachzug.H7_LESE_SEKUNDEN for t in echte_lesung.aufrufe)
    assert stand(welt)["h7_gelesen"] == "unbekannt"


def test_hook_h7_restzeit_gemeinsame_frist(welt, echte_lesung, capsys):
    """T2.11 (6b): erste Lesung 4 s -> zweite bekommt ≈1 s; ab 5 s entfällt sie mit „Zeitgrenze erreicht“ (c)."""
    echte_lesung.lauf.verbrauch = [4.0, 0.0]
    messen(welt)
    # #5423/V7: erster Versuch auf 2,5 s begrenzt; synthetischer Verbrauch prueft weiter die Gesamtfrist.
    assert echte_lesung.aufrufe == [2.5, pytest.approx(1.0)]
    assert hinweise(capsys)[0].startswith("`h7` steht auf `aus`")
    echte_lesung.aufrufe.clear()
    echte_lesung.lauf.verbrauch = [5.0, 0.0]
    messen(welt, 20, zeit=1100)                                       # unter die Schwelle: neuer Lauf
    messen(welt, zeit=1200)
    assert echte_lesung.aufrufe == [2.5]                              # #5423/V7: neue Einzelgrenze; zweite Lesung entfiel
    assert hinweise(capsys)[0].startswith("Tafel unlesbar")


def test_hook_h7_nie_unter_schwelle_kontrolllesung_bei_erschoepftem_zaehler(welt, echte_lesung, capsys):
    """T2.11 (7): unter der Schwelle kein Aufruf; erschöpfter Zähler über der Schwelle liest, schweigt bei Gleichheit."""
    messen(welt, 40)
    assert echte_lesung.aufrufe == []
    messen(welt, zeit=1100)
    messen(welt, zeit=1200)
    assert stand(welt)["selbst"] == "wiederholt"
    echte_lesung.aufrufe.clear()
    capsys.readouterr()
    vorher = stand(welt)
    messen(welt, zeit=1300)
    assert len(echte_lesung.aufrufe) == 2                             # Kontroll-Lesung (beide gh-Lesungen)
    assert capsys.readouterr().out == "" and stand(welt)["selbst"] == vorher["selbst"]


def test_h7_zeit_parameter_vorgabe_unveraendert(monkeypatch):
    """T2.12. Fängt: unbeabsichtigte Änderung für andere Aufrufer. Fängt nicht: deren echtes Verhalten."""
    monkeypatch.setenv("KS_GH_BIN", "gh-attrappe")
    uhr, zeiten = Uhr(), []

    def run(args, **kw):
        # #5423: bisherige 1,5 s je logischer Lesung am REST-Kopf verbrauchen.
        if not any("/comments?" in a for a in args):
            zeiten.append(kw["timeout"])
            uhr.t += 1.5
        return subprocess.CompletedProcess(args, 0, gh_antwort("aus", args), "")

    echt = halte_tafel._gh
    monkeypatch.setattr(halte_tafel, "subprocess", types.SimpleNamespace(run=run, TimeoutExpired=subprocess.TimeoutExpired))
    monkeypatch.setattr(halte_tafel, "time", types.SimpleNamespace(monotonic=uhr))
    monkeypatch.setattr(halte_tafel, "_gh", echt)
    st, _, meldungen = halte_tafel.stellung("4033", "h7")
    # #5423/V7: unveraenderte Gesamtfrist, aber jeder erste Versuch jetzt hoechstens 2,5 s.
    assert halte_tafel.LESE_ZEIT == 8
    assert (st, meldungen) == ("aus", []) and zeiten == [2.5, 2.5]
    zeiten.clear()
    uhr.t = 0.0
    assert halte_tafel.stellung("4033", "h7", zeit=5)[0] == "aus"
    # #5423 Nachbesserung/V7: halbe Restzeit bei 3,5 s = 1,75 s; Gesamtfrist bleibt gleich.
    assert zeiten == [2.5, 1.75]
    zeiten.clear()

    def langsam(args, **kw):
        # #5423: ebenso beim erschoepften Gesamtbudget, keine Kosten je synthetischer Seite.
        if not any("/comments?" in a for a in args):
            zeiten.append(kw["timeout"])
            uhr.t += 5.0
        return subprocess.CompletedProcess(args, 0, gh_antwort("aus", args), "")

    monkeypatch.setattr(halte_tafel, "subprocess", types.SimpleNamespace(run=langsam, TimeoutExpired=subprocess.TimeoutExpired))
    st, _, meldungen = halte_tafel.stellung("4033", "h7", zeit=5)
    assert zeiten == [2.5] and st == "an" and any("Zeitgrenze erreicht" in m for m in meldungen)  # #5423/V7: neue Einzelgrenze


def test_h7_wechsel_oberhalb_der_schwelle(welt, capsys):
    """T2.13 (Beispiele 11/12). Rot gegen die Fassung ohne Wiederlesung. Fängt: übersehenen Wechsel, Dauer-Nörgeln,
    verlorenen Wechsel nach Lesefehler, falsche Art. Fängt nicht: echte `gh`-Dauer."""
    welt.h7.antwort = ("an", None)
    messen(welt, zeit=1000)
    messen(welt, zeit=1001)
    assert [z["art"] for z in mess(welt, "hinweis")] == ["erst", "wiederholung"]
    assert stand(welt)["selbst"] == "wiederholt" and stand(welt)["h7_gelesen"] == "an"
    capsys.readouterr()
    messen(welt, zeit=1002)                                           # gleich -> kein Hinweis
    assert capsys.readouterr().out == ""
    welt.h7.antwort = ("aus", None)
    messen(welt, zeit=1003)                                           # Wechsel an -> aus
    text = hinweise(capsys)
    assert len(text) == 1 and text[0].startswith("`h7` steht auf `aus`")
    assert mess(welt, "hinweis")[-1]["art"] == "wechsel" and stand(welt)["h7_gelesen"] == "aus"
    messen(welt, zeit=1004)                                           # die Wiederholung (b)
    assert len(hinweise(capsys)) == 1 and mess(welt, "hinweis")[-1]["art"] == "wiederholung"
    messen(welt, zeit=1005)
    assert capsys.readouterr().out == ""
    welt.h7.antwort = (None, "gh ohne Antwort nach 5 s")              # (5) unlesbar bei erschöpftem Zähler
    messen(welt, zeit=1006)
    assert capsys.readouterr().out == "" and stand(welt)["h7_gelesen"] == "aus"


def test_h7_alter_merker_ohne_feld_wird_nur_gespeichert(welt, capsys):
    """T2.13 (6)."""
    messen(welt, zeit=1000)
    messen(welt, zeit=1001)
    zustand = stand(welt)
    zustand.pop("h7_gelesen")
    Path(nachzug._fuellstand_pfad("probe", str(welt.cwd))).write_text(json.dumps(zustand))
    capsys.readouterr()
    welt.h7.antwort = ("an", None)
    messen(welt, zeit=1002)
    assert capsys.readouterr().out == "" and stand(welt)["h7_gelesen"] == "an"


def test_h7_lesefehler_dann_lesbar_gilt_als_wechsel(welt, capsys):
    """T2.13 (7) (Beispiel 12)."""
    welt.h7.antwort = (None, "Tafel nicht lesbar")
    messen(welt, zeit=1000)
    messen(welt, zeit=1001)
    assert all(t.startswith("Tafel unlesbar") for t in hinweise(capsys)) and stand(welt)["h7_gelesen"] == "unbekannt"
    messen(welt, zeit=1002)                                           # weiter unlesbar: kein Hinweis
    assert capsys.readouterr().out == ""
    welt.h7.antwort = ("aus", None)
    messen(welt, zeit=1003)
    text = hinweise(capsys)
    assert len(text) == 1 and text[0].startswith("`h7` steht auf `aus`")
    assert mess(welt, "hinweis")[-1]["art"] == "wechsel" and stand(welt)["h7_gelesen"] == "aus"
    messen(welt, zeit=1004)
    assert len(hinweise(capsys)) == 1
    messen(welt, zeit=1005)
    assert capsys.readouterr().out == ""


# --- T2.14 Frist --------------------------------------------------------------------------------------------

class FakeSchloss:
    """`_Schloss` mit Uhr: die Sperre kommt nach `warte` Sekunden oder gar nicht (dann vergeht `timeout`)."""
    uhr = None
    warte = 0.0

    def __init__(self, pfad, timeout=None):
        self.hat = self.warte <= (timeout or 0)
        self.uhr.t += self.warte if self.hat else (timeout or 0)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


@pytest.fixture
def frist(welt, monkeypatch):
    import pruefer_rotation
    uhr = Uhr()
    ereignisse = []
    monkeypatch.setattr(nachzug, "_monotonic", uhr)

    def lesen(nr, zeit):
        uhr.t += min(5.0, zeit)
        return ("aus", None)

    monkeypatch.setattr(nachzug, "_h7_lesen", lesen)
    FakeSchloss.uhr, FakeSchloss.warte = uhr, 3.5
    monkeypatch.setattr(pruefer_rotation, "_Schloss", FakeSchloss)
    original = nachzug._hinweis_ausgeben
    monkeypatch.setattr(nachzug, "_hinweis_ausgeben",
                        lambda text, werte: (ereignisse.append(("hinweis", uhr.t)), original(text, werte)))
    monkeypatch.setattr(nachzug, "_orca_senden", lambda *a: ereignisse.append(("orca", uhr.t)))
    return types.SimpleNamespace(uhr=uhr, ereignisse=ereignisse)


def test_hook_frist_9s_konkurrenzfall(welt, frist, capsys):
    """T2.14 (Beispiel 13). Rot auf altem Stand (Orca-Senden unter der Sperre vor der Ausgabe, keine Frist).
    Fängt: Überschreiten des 10-s-Budgets, Starter-Meldung vor Hinweis. Fängt nicht: reale Prozess-Startzeit."""
    auftrag(welt.cwd, starter="mini")
    messen(welt)
    assert [e[0] for e in frist.ereignisse] == ["hinweis"]            # Hinweis da, Starter-Meldung entfiel
    assert frist.ereignisse[0][1] <= nachzug.HOOK_FRIST_SEKUNDEN
    assert "Starter-Meldung übersprungen, Zeit" in capsys.readouterr().err
    assert stand(welt)["versand"] == "offen"
    # zweiter Lauf mit frischer Uhr: genug Restfrist -> die Starter-Meldung wird nachgeholt, Hinweis zuerst
    frist.uhr.t = 0.0
    FakeSchloss.warte = 0.0
    frist.ereignisse.clear()
    messen(welt, zeit=1100)
    assert [e[0] for e in frist.ereignisse] == ["hinweis", "orca"]
    assert stand(welt)["versand"] == "erledigt"


def test_hook_frist_sperre_zu_spaet_nichts_geht_hinaus(welt, frist, capsys):
    """T2.14 zweitens: Sperre nicht rechtzeitig (4 s) -> kein Hinweis, Zähler unverändert, Ende innerhalb 9 s."""
    FakeSchloss.warte = 4.5
    messen(welt)
    assert frist.ereignisse == [] and capsys.readouterr().out == ""
    assert not Path(nachzug._fuellstand_pfad("probe", str(welt.cwd))).exists()
    assert frist.uhr.t <= nachzug.HOOK_FRIST_SEKUNDEN


# --- T2.15 / T7.7 Messgroesse ----------------------------------------------------------------------------

def test_hinweis_zeile_und_selbst_quote(welt, capsys):
    """T2.15 (Messgröße). Rot auf altem Stand (keine Zeile, keine Funktion). Fängt: unberechenbare Messgröße.
    Fängt nicht: Zuordnung bei zwei gleichzeitigen Sitzungen desselben Tickets und die Eignung von 30 min."""
    messen(welt)
    zeile = mess(welt, "hinweis")[0]
    assert zeile["ticket"] == "999999" and zeile["stellung"] == "aus" and zeile["art"] == "erst" and zeile["zeit"]
    t0 = 1_000_000.0

    def hin(minute, stellung="aus", art="erst", ticket="1"):
        return dict(ereignis="hinweis", zeit=t0 + minute * 60, ticket=ticket, session_id="s", stellung=stellung, art=art)

    def folge(minute, ticket="1"):
        iso = __import__("datetime").datetime.fromtimestamp(t0 + minute * 60, tz=__import__("datetime").timezone.utc)
        return dict(zeit=iso.isoformat(), ticket=ticket, sitzung="s", art="angemeldet")

    messzeilen = [hin(0), hin(100, "semi"), hin(200, "aus"),
                  hin(300, "an"), hin(301, "aus", "wiederholung"), hin(302, "aus", "wechsel")]
    protokoll = [folge(10), folge(131), folge(215)]                   # 10 min nach 1., 31 min nach 2., 15 min nach 3.
    ergebnis = nachzug.selbst_quote(messzeilen, protokoll)
    assert (ergebnis["hinweise"], ergebnis["mit_folge"]) == (3, 2) and ergebnis["quote"] == pytest.approx(2 / 3)
    assert nachzug.selbst_quote([], [])["quote"] is None


def test_zugestellt_zeile_und_quote(welt, monkeypatch):
    """T7.7: `--zugestellt` schreibt `ereignis=zugestellt` mit Weg; `selbst_quote()` weist die Zustellung je Weg aus
    (4 Hinweise, 3 zugestellt, davon 1 `zug-ende`)."""
    monkeypatch.setattr(nachzug, "_eingabe_lesen", lambda: {})
    basis = ["--zugestellt", "--werkzeug", "opencode", "--sitzung", "probe", "--cwd", str(welt.cwd)]
    assert nachzug.main(basis + ["--weg", "zug-ende"]) == 0
    zeile = mess(welt, "zugestellt")[0]
    assert zeile["weg"] == "zug-ende" and zeile["ticket"] == "999999" and zeile["session_id"] == "probe"
    assert nachzug.main(basis + ["--weg", "nirgends"]) == 0           # laut, kein Wurf, keine zweite Zeile
    assert len(mess(welt, "zugestellt")) == 1
    hin = [dict(ereignis="hinweis", zeit=float(i), ticket="1", session_id="s", stellung="aus", art="erst")
           for i in range(4)]
    zu = [dict(ereignis="zugestellt", zeit=10.0 + i, ticket="1", session_id="s", weg=weg)
          for i, weg in enumerate(("vor-anfrage", "vor-anfrage", "zug-ende"))]
    ergebnis = nachzug.selbst_quote(hin + zu, [])
    assert ergebnis["zustellung"] == {"vor-anfrage": 0.5, "zug-ende": 0.25}


# --- T7.1 Werkzeug-Weg (OpenCode/Pi) -----------------------------------------------------------------------

@pytest.mark.parametrize("werkzeug", ["opencode", "pi"])
def test_nachzug_werkzeug_gibt_hinweistext_zurueck(welt, monkeypatch, capsys, werkzeug):
    """T7.1. Rot auf altem Stand (stdout leer). Fängt: falschen Zweig, Textkopien. Fängt nicht: den echten Plugin-Host."""
    monkeypatch.setattr(nachzug, "_eingabe_lesen", lambda: {})

    def aufruf(sitzung, gemessen):
        return nachzug.main(["--fuellstand", "--werkzeug", werkzeug, "--sitzung", sitzung, "--cwd", str(welt.cwd),
                             "--prozent", "70", "--tokens", "700", "--fenster", "1000", "--gemessen", str(gemessen)])

    def text(stellung):
        return nachzug._hinweis_text("999999", stellung, 70, 700, 1000, "Fenster des Werkzeugs") + "\n"

    for stellung, sitzung in (("aus", "s-aus"), ("an", "s-an"), (None, "s-c")):
        welt.h7.antwort = (stellung, None if stellung else "unlesbar")
        assert aufruf(sitzung, 1000) == 0
        assert capsys.readouterr().out == text(stellung)                  # eine Textquelle, reiner Text, kein JSON
        assert aufruf(sitzung, 1001) == 0                                 # Zähler `erledigt` -> die Wiederholung
        assert capsys.readouterr().out == text(stellung)
        assert aufruf(sitzung, 1002) == 0                                 # danach leer
        assert capsys.readouterr().out == ""


def test_h7_lesefehler_ueberschreibt_gelesene_stellung_nicht(welt, capsys):
    """Audit Runde 5 (#4033), Einwand 2 (Router-Vorgabe 2). Faengt: gescheiterte h7-Lesung schreibt `unbekannt` in
    `h7_gelesen`; die naechste unveraenderte Stellung zaehlt dann als `wechsel` (Folge an/Lesefehler/an/... ergibt
    mehr als zwei Hinweise). Faengt nicht: eine echte Aenderung zwischen zwei gelesenen Stellungen (eigene Tests)."""
    folge = [("an", None), (None, "Tafel nicht lesbar"), ("an", None), (None, "Tafel nicht lesbar"), ("an", None)]
    for i, antwort in enumerate(folge):
        welt.h7.antwort = antwort
        messen(welt, zeit=1000 + i)
    arten = [z["art"] for z in mess(welt, "hinweis")]
    assert len(arten) <= 2 and "wechsel" not in arten, arten
    assert stand(welt)["h7_gelesen"] == "an"

# #4834 (E1d): Parameter-IDs der Rollen-Tests tragen seit E1d die neuen Werte manager/planer statt chef/mini
# (alte IDs per Commit-Zeile Test-entfernt abgemeldet; die Faelle selbst bestehen weiter).
