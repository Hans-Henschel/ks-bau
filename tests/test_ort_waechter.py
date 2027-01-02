"""W-B (#5428): Orts-Hinweis im Durchlass-Pfad des Hauptordner-Waechters und Start-Text.

Beispiel 2: Schreibaufruf oben laeuft durch, Hinweis nennt den vorgesehenen Ort, Protokoll-Zeile.
Beispiel 3: kaputte Orts-Pruefung laesst durch, Hauptordner bleibt gesperrt.
Beispiel 4: acht Proben aus anhang_5416/vergleich_waechter.txt plus rm und mv.

Die Proben und der Direktstart brauchen die echte scripts/orte.py (W-A) und sind bis zu deren
Landung erwartbar rot; alles andere injiziert ein Ersatz-Modul in sys.modules["orte"].
"""
import importlib
import importlib.util
import io
import json
import os
import shlex
import subprocess
import sys
import types
from pathlib import Path

import pytest

from scripts.start_hilfe import verborgen_kwargs

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Beide Hooks laufen als echte Kindprozesse (python, bash) an der Prozessgrenze; die Proben und der Direktstart laden scripts/orte.py",
    zustaendig="ticket-5428 W-B",
)

REPO = Path(__file__).resolve().parents[1]
HOOKS = REPO / "scripts" / "hooks"
SCRIPTS = REPO / "scripts"
for _p in (str(REPO), str(SCRIPTS), str(HOOKS)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

MAIN_SCRIPT = HOOKS / "mainfolder_protect_block.py"
START_SCRIPT = HOOKS / "orte_start.py"
START_SH = HOOKS / "orte_start.sh"
DIREKT_SCRIPT = HOOKS / "checks" / "orte_hinweis.py"


def _modul(name, pfad):
    spec = importlib.util.spec_from_file_location(name, pfad)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


def _fake_orte(tmp_path, start_text="Orte: C:/neu (Temp: D:/Temp)"):
    """Ersatz-Modul mit aufzeichenbarem Protokoll; keine echten Laufwerks-Ordner."""
    m = types.ModuleType("orte")

    class OrteFehler(Exception):
        pass

    m.OrteFehler = OrteFehler
    m.protokoll = []
    m.zweck_aufrufe = []

    def protokoll_schreiben(art, pfad, **felder):
        eintrag = {"art": art, "pfad": pfad}
        eintrag.update(felder)
        m.protokoll.append(eintrag)

    def zweck_ordner(zweck, *, ort=None, anlegen=True):
        m.zweck_aufrufe.append((zweck, ort, anlegen))
        if zweck == "sicherung":
            raise OrteFehler("Laufwerk G: fehlt")
        return str(tmp_path / ("zweck_" + zweck))

    m.protokoll_schreiben = protokoll_schreiben
    m.zweck_ordner = zweck_ordner
    m.start_text = lambda: start_text
    m.laden = lambda pfad=None: {"version": 1, "zwecke": {}, "zonen": []}
    m.zonen = lambda liste=None, *, ort=None: []
    m.angelegte_ziele = lambda werkzeug, eingabe, basis: []
    m.beurteile = lambda pfad, *, liste=None: None
    m.form_stelle = lambda befehl, werkzeug, cwd=None: None
    m.form_stellen = lambda befehl, werkzeug, cwd=None: []
    return m


def _hole_ausgabe(monkeypatch, modul, payload):
    """modul.main() mit JSON-Bytes auf stdin und Bytes auf stdout; gibt (rc, roh_bytes)."""
    roh = payload if isinstance(payload, (bytes, bytearray)) else json.dumps(payload).encode("utf-8")
    stdin = io.TextIOWrapper(io.BytesIO(roh), encoding="utf-8")
    ziel = io.BytesIO()
    stdout = io.TextIOWrapper(ziel, encoding="utf-8", write_through=True)
    monkeypatch.setattr(sys, "stdin", stdin)
    monkeypatch.setattr(sys, "stdout", stdout)
    rc = modul.main()
    stdout.flush()
    return rc, ziel.getvalue()


# ------------------------------------------------------------------ Beispiel 2

def test_hinweis_kommt_als_kontext_und_steht_im_protokoll(monkeypatch, tmp_path):
    fake = _fake_orte(tmp_path, "Orte: C:/neu \u00b7 \u00fc")
    ziele = ["D:/neu_5428", "D:/noch_neu_5428"]
    fake.angelegte_ziele = lambda werkzeug, eingabe, basis: list(ziele)
    fake.beurteile = lambda pfad, *, liste=None: {
        "zone": "D:/", "name": Path(pfad).name, "gelistet": False,
        "grund": None, "existiert": False}
    monkeypatch.setitem(sys.modules, "orte", fake)
    mpb = _modul("_ks_mpb_ort", MAIN_SCRIPT)
    payload = {"tool_name": "Write", "tool_input": {"file_path": "D:/neu_5428"},
               "cwd": str(REPO), "session_id": "sess-1", "agent_id": "helfer-2"}
    rc, roh = _hole_ausgabe(monkeypatch, mpb, payload)
    assert rc == 0
    zeilen = [z for z in roh.decode("utf-8").splitlines() if z.strip()]
    assert len(zeilen) == 1, "mehrere Ziele: ein Text"
    nutz = json.loads(zeilen[0])
    assert list(nutz) == ["hookSpecificOutput"], "kein decision/systemMessage"
    h = nutz["hookSpecificOutput"]
    assert h["hookEventName"] == "PreToolUse"
    text = h["additionalContext"]
    assert "Orts-Hinweis: D:/neu_5428" in text and "Orts-Hinweis: D:/noch_neu_5428" in text
    assert "Vorgesehen:" in text and str(tmp_path / "zweck_temp") in text
    assert "python scripts/orte.py grund" in text and "aufgehalten" in text
    assert not [k for k in h if k in ("permissionDecision", "updatedInput")]
    assert all(a[2] is False for a in fake.zweck_aufrufe), "Zweck-Orte nie anlegen"
    assert len(fake.protokoll) == 2, "je Pfad eine Protokoll-Zeile"
    for zeile, pfad in zip(fake.protokoll, ziele):
        assert zeile["art"] == "warnung" and zeile["pfad"] == pfad
        assert zeile["werkzeug"] == "Write" and zeile["sitzung"] == "sess-1"
        assert zeile["helfer"] == "helfer-2" and zeile["cwd"] == str(REPO)
        assert zeile["regel"] == "oben-neu" and zeile["grund"] is None
        assert "command" not in zeile and "file_path" not in zeile
    # Bestehendes bleibt still (existiert True) und wird nicht protokolliert.
    fake.protokoll.clear()
    fake.beurteile = lambda pfad, *, liste=None: {
        "zone": "D:/", "name": "alt", "gelistet": False, "grund": None, "existiert": True}
    rc, roh = _hole_ausgabe(monkeypatch, mpb, payload)
    assert rc == 0 and roh == b"" and fake.protokoll == []


def test_grundregel_hinweis_nennt_nutzer_ort_und_schreibt_keinen_merkzettel(monkeypatch, tmp_path):
    fake = _fake_orte(tmp_path)
    allgemein = str(tmp_path / "neutral neu")
    geregelt = str(tmp_path / "geregelt")
    ziele = [allgemein]
    fake.angelegte_ziele = lambda werkzeug, eingabe, basis: list(ziele)
    fake.beurteile = lambda pfad, *, liste=None: {
        "zone": str(tmp_path), "name": Path(pfad).name, "gelistet": False,
        "grund": None, "existiert": False, "allgemein": pfad != geregelt}
    monkeypatch.setitem(sys.modules, "orte", fake)
    monkeypatch.setitem(sys.modules, "_ks_grundregel_text", None)
    modul = _modul("_ks_grundregel_text", DIREKT_SCRIPT)
    eingabe = {"file_path": allgemein}
    text = modul.hinweis("Write", eingabe, str(tmp_path))
    assert text == (
        "Orts-Hinweis: %s w\u00e4re ein neuer Eintrag ganz oben. F\u00fcr diesen Ort gibt es keine "
        "eigenen Regeln, darum gilt die Grundregel: ganz oben nichts Neues. Vorgesehen: %s. "
        "Hat der Nutzer diesen Ort ausdr\u00fccklich genannt, ist er in Ordnung; sonst an den "
        "vorgesehenen Ort umziehen oder den Grund nachreichen: python scripts/orte.py grund "
        '"%s" "<Grund>".' % (allgemein, modul._zweck_orte(fake), allgemein))
    assert fake.protokoll == []
    assert "aufgehalten" not in text and "Nicht im Merkzettel" not in text

    ziele.append(geregelt)
    text = modul.hinweis("Write", eingabe, str(tmp_path))
    assert text.count("Orts-Hinweis:") == 2
    assert [z["pfad"] for z in fake.protokoll] == [geregelt]
    fake.protokoll.clear()
    fake.protokoll_schreiben = lambda *a, **k: False
    text = modul.hinweis("Write", eingabe, str(tmp_path))
    assert "1 von 1 Protokoll-Zeilen" in text

    ziele[:] = [allgemein]
    fake.form_stellen = lambda *a: [
        {"pfad": allgemein, "regel": "laufwerk-als-ordner", "oben": allgemein}]
    text = modul.hinweis("Write", eingabe, str(tmp_path))
    assert text.startswith(modul._KOPF["laufwerk-als-ordner"] % allgemein)
    assert "Hat der Nutzer diesen Ort" in text and "aufgehalten" not in text
    assert "Nicht im Merkzettel" not in text and fake.protokoll == []

    # Die staerkere Fehlform am selben Pfad behaelt bisherigen Text und Merkzettel.
    fake.form_stellen = lambda *a: [
        {"pfad": allgemein, "regel": "laufwerk-als-ordner", "oben": allgemein},
        {"pfad": allgemein, "regel": "schraegstrich-verloren", "oben": None}]
    fake.protokoll_schreiben = lambda art, pfad, **felder: fake.protokoll.append(
        {"art": art, "pfad": pfad, **felder})
    text = modul.hinweis("Write", eingabe, str(tmp_path))
    assert text == (modul._KOPF["schraegstrich-verloren"] % allgemein + modul._REST % (
        modul._zweck_orte(fake), modul._zitat(allgemein, "Write")))
    assert [z["regel"] for z in fake.protokoll] == ["schraegstrich-verloren"]


def test_grundregel_probe_ohne_rechner_liste_mit_echtem_leser(monkeypatch, tmp_path, capsys):
    import orte as echte_orte
    from scripts import ablage_zustand

    # Konto-Grenze stellen: die echte Liste und Ablage bleiben unter tmp_path,
    # auch wenn das Betriebssystem kein geladenes Benutzerprofil bereitstellt.
    monkeypatch.setattr(ablage_zustand, "konto_standardpfad", lambda: str(tmp_path / "konto" / "ks-bau"))
    home = tmp_path / "benutzer"
    home.mkdir()
    (home / "vorhanden").mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("KS_ABLAGE_ORDNER", str(tmp_path / "leere_ablage"))
    liste_pfad = tmp_path / "orte.json"
    liste_pfad.write_text(json.dumps({
        "version": 1, "zwecke": {z: str(tmp_path / ("zweck_" + z)) for z in echte_orte.ZWECKE},
        "zonen": []}), encoding="utf-8")
    monkeypatch.setattr(echte_orte, "LISTE_PFAD", str(liste_pfad))
    monkeypatch.setitem(sys.modules, "orte", echte_orte)
    monkeypatch.setitem(sys.modules, "_ks_grundregel_echt", None)
    modul = _modul("_ks_grundregel_echt", DIREKT_SCRIPT)
    geladen = echte_orte.laden()
    assert "rechner_fehlt" in geladen and echte_orte.zonen(geladen) == []
    assert "Rechner-Liste fehlt" in capsys.readouterr().err
    wurzel = os.path.splitdrive(str(tmp_path))[0] + os.sep
    neu_oben = os.path.join(wurzel, "neutral_neu")
    alt_oben = os.path.join(wurzel, "neutral_vorhanden")
    echt_isdir, echt_lexists = os.path.isdir, os.path.lexists
    monkeypatch.setattr(os.path, "isdir", lambda p: True if str(p) == wurzel else echt_isdir(p))
    monkeypatch.setattr(os.path, "lexists", lambda p: (
        False if str(p) == neu_oben else True if str(p) == alt_oben else echt_lexists(p)))
    text = modul.hinweis("Bash", {"command": 'mkdir "%s"' % neu_oben.replace("\\", "/")}, str(home))
    assert text is not None and "Grundregel: ganz oben nichts Neues" in text
    assert "Hat der Nutzer diesen Ort" in text and str(tmp_path / "zweck_temp") in text
    for pfad in (alt_oben, os.path.join(alt_oben, "tief", "neu")):
        assert modul.hinweis("Write", {"file_path": pfad}, str(home)) is None
    for name in ("neu", "neu/tief"):
        text = modul.hinweis("Bash", {"command": 'mkdir "%s"' % (home / name)}, str(home))
        assert text is not None and "Grundregel: ganz oben nichts Neues" in text
        assert "Hat der Nutzer diesen Ort" in text and str(tmp_path / "zweck_temp") in text
    for name in ("vorhanden", "vorhanden/tief/neu", ".neutral", ".neutral/tief"):
        assert modul.hinweis("Write", {"file_path": str(home / name)}, str(home)) is None
    assert echte_orte.protokoll_lesen() == []
    assert not (tmp_path / "leere_ablage" / echte_orte.PROTOKOLL).exists()
    assert echte_orte.zonen(echte_orte.laden()) == []


# ------------------------------------------------------------------ Beispiel 3

def test_kaputte_pruefung_laesst_beide_kanaele_durch(monkeypatch, tmp_path):
    for fehler in (RuntimeError("Orts-Liste kaputt"), SystemExit(7)):
        fake = _fake_orte(tmp_path)

        def kaputt(*_a, **_k):
            raise fehler

        fake.angelegte_ziele = kaputt
        fake.protokoll_schreiben = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("auch das kaputt"))
        monkeypatch.setitem(sys.modules, "orte", fake)
        mpb = _modul("_ks_mpb_kaputt", MAIN_SCRIPT)
        for payload in (
            {"tool_name": "Bash", "tool_input": {"command": "mkdir D:/neu_5428"},
             "cwd": str(REPO), "session_id": "s"},
            {"tool_name": "Write", "tool_input": {"file_path": "D:/neu_5428/x.txt"},
             "cwd": str(REPO), "session_id": "s"},
        ):
            rc, roh = _hole_ausgabe(monkeypatch, mpb, payload)
            assert rc == 0, (fehler, payload)
            assert roh == b"", "kein Hinweis und keine Sperre bei kaputter Orts-Pruefung"


def test_hauptordner_bleibt_gesperrt(tmp_path):
    """Ein Aufruf in den Hauptordner bleibt genauso gesperrt wie heute (exit 2, deny-Wortlaut)."""
    haupt = tmp_path / "Bau_System"
    haupt.mkdir()
    ziel = str(haupt / "x.md")
    from checks.mainfolder import HAUPTORDNER_GRUND, SHELL_GRUND
    for payload, grund, praefix in (
        ({"tool_name": "Write", "tool_input": {"file_path": ziel}, "cwd": str(REPO)},
         HAUPTORDNER_GRUND, "SYS-ENF-01 Hauptordner-Sperre"),
        ({"tool_name": "Bash", "tool_input": {"command": "echo x > " + ziel}, "cwd": str(REPO)},
         SHELL_GRUND, "SYS-ENF-01 Hauptordner-Sperre (Shell)"),
    ):
        p = subprocess.run([sys.executable, str(MAIN_SCRIPT)],
                           input=json.dumps(payload), capture_output=True, text=True, timeout=60,
                           **verborgen_kwargs())
        assert p.returncode == 2, p.stderr
        nutz = json.loads(p.stdout)
        h = nutz["hookSpecificOutput"]
        assert h["permissionDecision"] == "deny" and h["permissionDecisionReason"] == grund
        assert "additionalContext" not in h and "systemMessage" not in nutz
        assert praefix in p.stderr


# ------------------------------------------------------------------ Beispiel 4

def _kleine_liste(tmp_path):
    return {
        "version": 1,
        "zwecke": {
            "temp": str(tmp_path / "temp"), "test": str(tmp_path / "test"),
            "mess": str(tmp_path / "mess"), "sicherung": str(tmp_path / "sicherung"),
            "erzeugt": str(tmp_path / "erzeugt"),
        },
        "zonen": [
            {"pfad": "C:/", "eintraege": [
                {"name": "Users", "grund": "Benutzer"},
                {"name": "Windows", "grund": "Windows"}]},
            {"pfad": "D:/", "eintraege": [
                {"name": "00_AI_Projekte", "grund": "Projekte"},
                {"name": "Temp", "grund": "Temp"},
                {"name": "$RECYCLE.BIN", "grund": "Windows"}]},
        ],
    }


@pytest.mark.skipif(os.name != "nt", reason="Proben loesen Laufwerks-Pfade (C:/, D:/) auf; das kann nur Windows")
def test_proben_warnen_und_schweigen(tmp_path, monkeypatch):
    """Acht Proben aus anhang_5416/vergleich_waechter.txt plus rm und mv (still)."""
    import orte as echte_orte

    monkeypatch.setattr(echte_orte, "_ist_windows", lambda: True)

    # orte.py ueberspringt Zonen ohne Laufwerk (os.path.isdir); C: und D: gelten hier als vorhanden,
    # damit die Probe nicht davon abhaengt, ob der Test-Rechner ein D:-Laufwerk hat.
    echt_isdir = os.path.isdir

    def _isdir(pfad):
        if str(pfad).replace("/", "\\").upper().rstrip("\\") in ("C:", "D:"):
            return True
        return echt_isdir(pfad)

    echt_lexists = os.path.lexists

    def _lexists(pfad):
        s = str(pfad).replace("\\", "/").rstrip("/").casefold()
        if s.startswith(("c:/", "d:/")):
            return False
        return echt_lexists(pfad)

    monkeypatch.setattr(os.path, "isdir", _isdir)
    monkeypatch.setattr(os.path, "lexists", _lexists)
    monkeypatch.setenv("KS_ABLAGE_ORDNER", str(tmp_path / "ablage"))
    liste = _kleine_liste(tmp_path)
    monkeypatch.setattr(echte_orte, "laden", lambda pfad=None: liste)
    original_beurteile = echte_orte.beurteile
    monkeypatch.setattr(echte_orte, "beurteile",
                        lambda pfad, *, liste=None: original_beurteile(pfad, liste=liste or _kleine_liste(tmp_path)))
    monkeypatch.setitem(sys.modules, "orte", echte_orte)
    modul = _modul("_ks_orte_hinweis_probe", DIREKT_SCRIPT)
    # Arbeitsordner der Proben fest auf einen gelisteten Ort, unabhaengig vom Rechner.
    wt = "D:\\00_AI_Projekte\\probe_werkstatt"
    proben = [
        ("P1", "Write", {"file_path": "C:\\neu_5416\\x.txt", "content": "x"}, True),
        ("P2", "Write", {"file_path": "D:\\neu_5416\\x.txt", "content": "x"}, True),
        ("P3", "Write", {"file_path": wt + "\\docs\\x.md", "content": "x"}, False),
        ("P4", "Bash", {"command": "mkdir C:\\Users\\probe\\AppData\\Local\\Temp\\a"}, True),
        ("P5", "Bash", {"command": "python -c \"import os;os.makedirs('/d/neu_5416')\""}, True),
        ("P6", "Bash", {"command": "echo hi > /c/neu_5416.txt"}, True),
        ("P7", "PowerShell", {"command": "New-Item -ItemType Directory D:\\neu_5416"}, True),
        ("P8", "Bash", {"command": "ls /c/Windows"}, False),
        ("rm", "Bash", {"command": "rm -rf D:/neu_5416"}, False),
        ("mv", "Bash", {"command": "mv D:/neu_5416 " + wt.replace("\\", "/") + "/x"}, False),
    ]
    gefangen = []
    for name, werkzeug, eingabe, soll in proben:
        text = modul.hinweis(werkzeug, eingabe, wt)
        ist = text is not None
        if ist != soll:
            gefangen.append((name, soll, ist))
        if soll and text is not None:
            assert "Orts-Hinweis:" in text and "Vorgesehen:" in text, name
    assert not gefangen, "Proben weichen ab: %r" % (gefangen,)
    assert sum(1 for p in proben if p[3]) == 6
    assert sum(1 for p in proben if not p[3]) == 4


# ------------------------------------------------------------------ Fehlform derselbe Aufruf

def test_fehlform_gibt_einen_hinweis(monkeypatch, tmp_path):
    """Fehlform + getroffenes Ziel desselben Aufrufs: ein Hinweis, Pfad = Ziel, regel = Fehlform."""
    fake = _fake_orte(tmp_path)
    fake.beurteile = lambda pfad, *, liste=None: {
        "zone": "D:/", "name": Path(pfad).name, "gelistet": False,
        "grund": None, "existiert": False}
    fake.form_stellen = lambda befehl, werkzeug, cwd=None: (
        [{"regel": "laufwerk-als-ordner", "pfad": befehl.split(" ")[-1], "oben": "D:/d"}]
        if befehl.startswith("mkdir D:/d/") else [])
    monkeypatch.setitem(sys.modules, "orte", fake)
    modul = _modul("_ks_orte_hinweis_fehlform", DIREKT_SCRIPT)

    # Ein Ziel + Fehlform: genau ein Hinweis, genau eine Protokoll-Zeile.
    fake.angelegte_ziele = lambda werkzeug, eingabe, basis: ["D:/d/x"]
    text = modul.hinweis("Bash", {"command": "mkdir D:/d/x"}, str(REPO),
                         session_id="s-1", agent_id=None)
    assert text is not None
    assert text.count("Orts-Hinweis:") == 1, text
    assert "Orts-Hinweis: D:/d/x" in text
    assert "legt einen Ordner an, der nur wie ein Laufwerksbuchstabe" in text, text
    assert len(fake.protokoll) == 1, fake.protokoll
    assert fake.protokoll[0]["art"] == "warnung"
    assert fake.protokoll[0]["pfad"] == "D:/d/x"
    assert fake.protokoll[0]["regel"] == "laufwerk-als-ordner"

    # Zwei getroffene Ziele + Fehlform am selben Pfad: erstes Ziel traegt die Fehlform, das zweite oben-neu.
    fake.protokoll.clear()
    fake.angelegte_ziele = lambda werkzeug, eingabe, basis: ["D:/d/x", "D:/d/y"]
    text = modul.hinweis("PowerShell", {"command": "mkdir D:/d/x"}, str(REPO))
    assert text is not None
    assert text.count("Orts-Hinweis:") == 2, text
    assert "Orts-Hinweis: D:/d/y w\u00e4re ein neuer Eintrag ganz oben" in text, text
    assert [(z["pfad"], z["regel"]) for z in fake.protokoll] == [
        ("D:/d/x", "laufwerk-als-ordner"), ("D:/d/y", "oben-neu")], fake.protokoll

    # Ohne getroffenes Ziel + Fehlform: Pfad aus `form_stellen`.
    fake.protokoll.clear()
    fake.angelegte_ziele = lambda werkzeug, eingabe, basis: []
    text = modul.hinweis("Bash", {"command": "mkdir D:/d/z"}, str(REPO))
    assert text is not None and text.count("Orts-Hinweis:") == 1
    assert "Orts-Hinweis: D:/d/z" in text
    assert [(z["pfad"], z["regel"]) for z in fake.protokoll] == [
        ("D:/d/z", "laufwerk-als-ordner")], fake.protokoll


# ------------------------------------------------------------------ Beispiel 1

def test_start_text_je_ereignis(monkeypatch, tmp_path):
    fake = _fake_orte(tmp_path, "Orte: C:/neu \u00b7 \u00fc")
    monkeypatch.setitem(sys.modules, "orte", fake)
    monkeypatch.setenv("KS_SELBSTLAUF_STILL", "1")
    start = _modul("_ks_orte_start", START_SCRIPT)
    for ereignis in ("SessionStart", "SubagentStart"):
        payload = {"hook_event_name": ereignis, "cwd": str(REPO),
                   "session_id": "sess-1", "agent_id": "helfer-2"}
        rc, roh = _hole_ausgabe(monkeypatch, start, payload)
        assert rc == 0
        assert roh.decode("ascii"), "ASCII-JSON"
        nutz = json.loads(roh.decode("utf-8"))
        assert list(nutz) == ["hookSpecificOutput"]
        h = nutz["hookSpecificOutput"]
        assert h["hookEventName"] == ereignis
        assert h["additionalContext"] == "Orte: C:/neu \u00b7 \u00fc"
    # anderes Ereignis, kaputte Eingabe, Fehler der Orts-Liste: stumm, exit 0
    for payload in ({"hook_event_name": "PreToolUse"}, {"hook_event_name": "PostToolUse"}):
        rc, roh = _hole_ausgabe(monkeypatch, start, payload)
        assert rc == 0 and roh == b""
    rc, roh = _hole_ausgabe(monkeypatch, start, b"{kaputt")
    assert rc == 0 and roh == b""
    fake.start_text = lambda: (_ for _ in ()).throw(RuntimeError("Liste kaputt"))
    rc, roh = _hole_ausgabe(monkeypatch, start,
                            {"hook_event_name": "SessionStart", "cwd": str(REPO)})
    assert rc == 0 and roh == b""


# ------------------------------------------------------------------ Direktstart + Verdrahtung

def test_direktstart_gibt_hinweis_aus(tmp_path):
    """python scripts/hooks/checks/orte_hinweis.py mit abweichender Probe gibt den Hinweis aus."""
    ort = tmp_path / "ort"
    (ort / "Bau_System").mkdir(parents=True)
    neu = ort / "neu_5416_direkt"
    ziel = neu / "x.txt"
    assert not neu.exists(), "Testziel direkt unter <Ort> darf nicht vorhanden sein"
    payload = {"tool_name": "Write", "tool_input": {"file_path": str(ziel), "content": "x"},
               "cwd": str(REPO), "session_id": "sess-direkt"}
    env = dict(os.environ)
    env["KS_ABLAGE_ORDNER"] = str(tmp_path / "ablage")
    env["KS_SYSTEM_ORT"] = str(ort)
    for name in list(env):
        if name.upper().startswith("KS_ORT_"):
            del env[name]
    p = subprocess.run([sys.executable, str(DIREKT_SCRIPT)],
                       input=json.dumps(payload).encode("utf-8"),
                       capture_output=True, timeout=60, env=env, **verborgen_kwargs())
    assert p.returncode == 0, p.stderr
    assert p.stdout, "abweichende Probe muss einen Hinweis ausgeben"
    text = p.stdout.decode("utf-8")
    assert text.endswith("\n"), "Zeilenende"
    assert text.lstrip().startswith("Orts-Hinweis:"), "reiner Hinweistext, kein JSON"
    assert "Orts-Hinweis:" in text and "neu_5416_direkt" in text, text
    assert "Vorgesehen:" in text and "python scripts/orte.py grund" in text
    assert not neu.exists(), "der Hinweis legt nichts an"
    # Lesender Aufruf bleibt stumm.
    payload["tool_name"] = "Bash"
    payload["tool_input"] = {"command": "ls /c/Windows"}
    p = subprocess.run([sys.executable, str(DIREKT_SCRIPT)],
                       input=json.dumps(payload).encode("utf-8"),
                       capture_output=True, timeout=60, env=env, **verborgen_kwargs())
    assert p.returncode == 0 and p.stdout == b"", p.stderr


def test_start_eintraege_verdrahtet():
    daten = json.loads((REPO / ".claude" / "settings.json").read_text(encoding="utf-8"))
    def eintraege(ereignis):
        return [h for g in daten["hooks"][ereignis]
                for h in g["hooks"] if "orte_start.sh" in h.get("command", "")]
    ss = eintraege("SessionStart")
    assert len(ss) == 1, ss
    assert isinstance(ss[0].get("timeout"), (int, float)) and ss[0]["timeout"] > 0, ss[0]
    gruppen = [g for g in daten["hooks"]["SessionStart"]
               if any("orte_start.sh" in h.get("command", "") for h in g["hooks"])]
    assert len(gruppen) == 1
    assert "startup" in (gruppen[0].get("matcher") or "").split("|"), gruppen[0]
    sa = eintraege("SubagentStart")
    assert len(sa) == 1, sa
    assert isinstance(sa[0].get("timeout"), (int, float)) and sa[0]["timeout"] > 0, sa[0]
    gruppe_sa = [g for g in daten["hooks"]["SubagentStart"]
                 if any("orte_start.sh" in h.get("command", "") for h in g["hooks"])]
    assert len(gruppe_sa) == 1 and "matcher" not in gruppe_sa[0]
    assert START_SH.is_file() and START_SCRIPT.is_file()


# ------------------------------------------------------------------ Fehlform nennt den kaputten Pfad

@pytest.mark.skipif(os.name != "nt", reason="Fehl-Faelle loesen Laufwerks-Pfade (C:/, D:/) auf; das kann nur Windows")
def test_fehlform_nennt_den_kaputten_pfad(tmp_path, monkeypatch):
    """Die drei belegten Fehl-Faelle mit der echten scripts/orte.py: der erste Satz nennt genau
    den beanstandeten Pfad (nicht einen guten Pfad im selben Befehl, nie die Adresse samt
    Zugangsdaten), und der Merkzettel traegt denselben Pfad mit der Fehlform als `regel`."""
    import orte as echte_orte

    monkeypatch.setattr(echte_orte, "_ist_windows", lambda: True)

    echt_isdir = os.path.isdir

    def _isdir(pfad):
        if str(pfad).replace("/", "\\").upper().rstrip("\\") in ("C:", "D:"):
            return True
        return echt_isdir(pfad)

    echt_lexists = os.path.lexists

    def _lexists(pfad):
        s = str(pfad).replace("\\", "/").rstrip("/").casefold()
        if s.startswith(("c:/", "d:/")):
            return False
        return echt_lexists(pfad)

    monkeypatch.setattr(os.path, "isdir", _isdir)
    monkeypatch.setattr(os.path, "lexists", _lexists)
    monkeypatch.setenv("KS_ABLAGE_ORDNER", str(tmp_path / "ablage"))
    liste = _kleine_liste(tmp_path)
    monkeypatch.setattr(echte_orte, "laden", lambda pfad=None: liste)
    original_beurteile = echte_orte.beurteile
    monkeypatch.setattr(echte_orte, "beurteile",
                        lambda pfad, *, liste=None: original_beurteile(pfad, liste=liste or _kleine_liste(tmp_path)))
    monkeypatch.setitem(sys.modules, "orte", echte_orte)
    modul = _modul("_ks_orte_hinweis_fehlpfad", DIREKT_SCRIPT)
    wt = str(REPO)
    programm_pfad = echte_orte._anfuegen("/d/new_audit", wt) or "/d/new_audit"

    satz_laufwerk = ("Orts-Hinweis: %s legt einen Ordner an, der nur wie ein Laufwerksbuchstabe "
                     "hei\u00dft. Abhilfe: das Laufwerk als D:/\u2026 schreiben.")
    satz_schraeg = ("Orts-Hinweis: Die R\u00fcckw\u00e4rts-Schr\u00e4gstriche gehen verloren, der Befehl "
                    "arbeitet mit einem zusammengeklebten Namen: %s. Abhilfe: Pfad in "
                    "Anf\u00fchrungszeichen setzen oder Vorw\u00e4rts-Schr\u00e4gstriche nehmen.")
    faelle = [
        ("cat D:/existing.txt; python -c \"import os;os.makedirs('/d/new_audit')\"",
         "laufwerk-als-ordner", satz_laufwerk, programm_pfad,
         ["D:/existing.txt", "existing.txt"]),
        ("cp D:/00_AI_Projekte/gut.txt C:\\Users\\h\\AppData\\Local\\x.txt",
         "schraegstrich-verloren", satz_schraeg,
         os.path.normpath(os.path.join(wt, "C\uf03aUsershAppDataLocalx.txt")),
         ["gut.txt", "D:/00_AI_Projekte/gut.txt"]),
        ("curl https://user:token@host/a -o C:\\Users\\h\\AppData\\a",
         "schraegstrich-verloren", satz_schraeg,
         os.path.normpath(os.path.join(wt, "C\uf03aUsershAppDataa")),
         ["https://", "user:token@host", "token@host", "@host/a"]),
    ]
    alle_texte, alle_zeilen = [], []
    for nummer, (befehl, regel, satz, pfad, verboten) in enumerate(faelle, 1):
        text = modul.hinweis("Bash", {"command": befehl}, wt,
                             session_id="s-fehl-%d" % nummer, agent_id=None)
        assert text is not None, befehl
        assert text.count("Orts-Hinweis:") == 1, (befehl, text)
        assert text.startswith(satz % pfad), (befehl, text)
        assert 'python scripts/orte.py grund "%s"' % pfad in text, text
        for wort in verboten:
            assert wort not in text, (befehl, wort, text)
        zeilen = echte_orte.protokoll_lesen()
        assert len(zeilen) == nummer, zeilen
        zeile = zeilen[-1]
        assert zeile["art"] == "warnung" and zeile["pfad"] == pfad, zeile
        assert zeile["regel"] == regel and zeile["werkzeug"] == "Bash", zeile
        assert zeile["sitzung"] == "s-fehl-%d" % nummer and zeile["helfer"] is None, zeile
        alle_texte.append(text)
        alle_zeilen.append(json.dumps(zeile))
    for verboten in ("existing.txt", "gut.txt", "https://", "token@host", "@host/a"):
        assert all(verboten not in t for t in alle_texte), verboten
        assert all(verboten not in z for z in alle_zeilen), verboten
    assert "D:/existing.txt" not in "".join(alle_texte) + "".join(alle_zeilen)
    assert "D:/00_AI_Projekte/gut.txt" not in "".join(alle_texte) + "".join(alle_zeilen)


# ------------------------------------------------------------------ Fehlform-Randfaelle (Runde 6)

def _liste_rand(tmp_path, d_zone, d_eintraege):
    zonen = [
        {"pfad": "C:/", "eintraege": [
            {"name": "Users", "grund": "Benutzer"},
            {"name": "Windows", "grund": "Windows"}]},
    ]
    if d_zone:
        zonen.append({"pfad": "D:/", "eintraege": [
            {"name": name, "grund": "gelistet"} for name in d_eintraege]})
    return {
        "version": 1,
        "zwecke": {
            "temp": str(tmp_path / "temp"), "test": str(tmp_path / "test"),
            "mess": str(tmp_path / "mess"), "sicherung": str(tmp_path / "sicherung"),
            "erzeugt": str(tmp_path / "erzeugt")},
        "zonen": zonen,
    }


@pytest.mark.parametrize("fall, werkzeug, eingabe, d_zone, d_eintraege, d_existiert, erwartet, cwd", [
    # Urteil des Hinweises: gelistet, vorhanden, tiefer -> still; ungeregelt -> Grundregel.
    pytest.param("gelistet", "Bash", {"command": "mkdir D:/w"}, True, ("w",), False, None, None,
                 id="gelistet"),
    pytest.param("vorhanden", "Bash", {"command": "mkdir D:/d"}, True, ("00_AI_Projekte",), True, None, None,
                 id="vorhanden"),
    pytest.param("tiefer-gelistet", "Bash", {"command": "mkdir D:/d/sub"}, True, ("d",), False, None, None,
                 id="tiefer-gelistet"),
    pytest.param("nicht-geregelt", "Bash", {"command": "mkdir D:/d"}, False, (), False,
                 {"regel": "laufwerk", "anzahl": 1, "allgemein": True}, None, id="nicht-geregelt"),
    # neu: warnt, Ziel und Fehlform am selben Pfad bleiben bei einem Hinweis; Write ebenso.
    pytest.param("neu", "Bash", {"command": "mkdir D:/d"}, True, ("00_AI_Projekte",), False,
                 {"regel": "laufwerk", "anzahl": 1}, None, id="neu"),
    pytest.param("neu-write", "Write", {"file_path": "D:/d/x.txt", "content": "x"}, True,
                 ("00_AI_Projekte",), False, {"regel": "laufwerk", "anzahl": 1}, None, id="neu-write"),
    pytest.param("write-tiefer-gelistet", "Write", {"file_path": "D:/w/x.txt", "content": "x"}, True,
                 ("w",), False, None, None, id="write-tiefer-gelistet"),
    pytest.param("schraegstrich", "Bash", {"command": r"mkdir C:\Users\probe\AppData\Local\Temp\a"},
                 False, (), False, "schraeg", None, id="schraegstrich"),
    # mehrere Stellen: zwei verklebte Ziele -> zwei Hinweise.
    pytest.param("mehrere-stellen", "Bash",
                 {"command": r"mkdir C:\Users\probe\AppData\Local\Temp\a C:\Users\probe\AppData\Local\Temp\b"},
                 False, (), False, {"regel": "schraeg", "anzahl": 2}, "", id="mehrere-stellen"),
    # Pfad im grund-Befehl: bei nicht aufgeloesten Teilen der oberste Eintrag, der erste Satz nennt den Pfad.
    pytest.param("grund-unaufgeloest", "Bash", {"command": "mkdir D:/d/${NAME}"}, True,
                 ("00_AI_Projekte",), False,
                 {"regel": "laufwerk", "pfad": "D:/d/${}", "grund": "D:/d"}, None,
                 id="grund-unaufgeloest"),
    pytest.param("grund-klammer", "Bash", {"command": "mkdir -p D:/d/{a,b}"}, True,
                 ("00_AI_Projekte",), False,
                 {"regel": "laufwerk", "pfad": "D:/d/{a,b}", "grund": "D:/d"}, None,
                 id="grund-klammer"),
])
@pytest.mark.skipif(os.name != "nt", reason="Randfaelle loesen Laufwerks-Pfade (C:/, D:/) auf; das kann nur Windows")
def test_fehlform_randfaelle(tmp_path, monkeypatch, fall, werkzeug, eingabe,
                             d_zone, d_eintraege, d_existiert, erwartet, cwd):
    """Echte scripts/orte.py; Laufwerke, Liste und Bestand sind gestellt, unabhaengig vom Rechner.
    `cwd=None` nimmt den Arbeitsordner des Repos, `cwd=""` nimmt keinen Basis-Ordner."""
    import orte as echte_orte

    monkeypatch.setattr(echte_orte, "_ist_windows", lambda: True)

    echt_isdir = os.path.isdir
    echt_lexists = os.path.lexists

    def _isdir(pfad):
        if str(pfad).replace("/", "\\").upper().rstrip("\\") in ("C:", "D:"):
            return True
        return echt_isdir(pfad)

    def _lexists(pfad):
        s = str(pfad).replace("\\", "/").rstrip("/").casefold()
        if s == "d:/d":
            return d_existiert
        if s.startswith(("c:/", "d:/")):
            return False
        return echt_lexists(pfad)

    monkeypatch.setattr(os.path, "isdir", _isdir)
    monkeypatch.setattr(os.path, "lexists", _lexists)
    monkeypatch.setenv("KS_ABLAGE_ORDNER", str(tmp_path / "ablage"))
    liste = _liste_rand(tmp_path, d_zone, d_eintraege)
    monkeypatch.setattr(echte_orte, "laden", lambda pfad=None: liste)
    original_beurteile = echte_orte.beurteile
    monkeypatch.setattr(
        echte_orte, "beurteile",
        lambda pfad, *, liste=None: original_beurteile(
            pfad, liste=liste or _liste_rand(tmp_path, d_zone, d_eintraege)))
    monkeypatch.setitem(sys.modules, "orte", echte_orte)
    modul = _modul("_ks_orte_hinweis_rand", DIREKT_SCRIPT)
    basis = str(REPO) if cwd is None else (None if cwd == "" else cwd)
    text = modul.hinweis(werkzeug, eingabe, basis, session_id="s-rand-" + fall, agent_id=None)
    erwarteter_pfad = None
    if isinstance(erwartet, dict) and "pfad" in erwartet:
        erwarteter_pfad = erwartet["pfad"]
    if erwartet is None:
        assert text is None, (fall, text)
    else:
        soll_regel = erwartet.get("regel") if isinstance(erwartet, dict) else erwartet
        assert text is not None, fall
        if soll_regel == "laufwerk":
            assert "legt einen Ordner an, der nur wie ein Laufwerksbuchstabe" in text, (fall, text)
        elif soll_regel == "schraeg":
            assert "R\u00fcckw\u00e4rts-Schr\u00e4gstriche gehen verloren" in text, (fall, text)
            assert "der Befehl arbeitet mit einem zusammengeklebten Namen" in text, (fall, text)
        if isinstance(erwartet, dict):
            if "anzahl" in erwartet:
                assert text.count("Orts-Hinweis:") == erwartet["anzahl"], (fall, text)
            if erwarteter_pfad is not None:
                assert erwarteter_pfad in text, (fall, erwarteter_pfad, text)
                grund_pfad = erwartet.get("grund", erwarteter_pfad)
                assert 'python scripts/orte.py grund "%s"' % grund_pfad in text, (fall, text)
                if grund_pfad != erwarteter_pfad:
                    assert 'python scripts/orte.py grund "%s"' % erwarteter_pfad not in text, (fall, text)
            zeilen = [z for z in echte_orte.protokoll_lesen()
                      if z.get("sitzung") == "s-rand-" + fall]
            if "anzahl" in erwartet:
                # B13: ungeregeltes Laufwerk hat einen Hinweis, aber keinen Tagesbericht-Vermerk.
                anzahl = 0 if erwartet.get("allgemein") else erwartet["anzahl"]
                assert len(zeilen) == anzahl, (fall, zeilen)
            if erwarteter_pfad is not None:
                assert [z["pfad"] for z in zeilen] == [erwarteter_pfad], (fall, zeilen)
                assert zeilen[0]["regel"] == {"laufwerk": "laufwerk-als-ordner",
                                               "schraeg": "schraegstrich-verloren"}[soll_regel]
        assert "\x00" not in text, (fall, repr(text))


# ------------------------------------------------------------------ Runde 10: Zeitgrenze, Stille, Zitat

def test_protokoll_gemeinsame_zeitgrenze_bei_vielen_treffern(monkeypatch, tmp_path):
    """A: 20 Treffer, je Protokoll-Zeile 0,3 s Wartezeit: hoechstens zwei Schreibversuche,
    Dauer deutlich unter 2 s; der Hinweis bleibt vollstaendig und nennt die Zahl der nicht
    vermerkten Zeilen."""
    import time as _time

    fake = _fake_orte(tmp_path)
    ziele = ["D:/neu_%02d" % i for i in range(20)]
    fake.angelegte_ziele = lambda werkzeug, eingabe, basis: list(ziele)
    fake.beurteile = lambda pfad, *, liste=None: {
        "zone": "D:/", "name": pfad.split("/")[-1], "gelistet": False,
        "grund": None, "existiert": False}
    versuche = []

    def langsam(art, pfad, **felder):
        versuche.append(pfad)
        _time.sleep(0.3)

    fake.protokoll_schreiben = langsam
    monkeypatch.setitem(sys.modules, "orte", fake)
    modul = _modul("_ks_orte_hinweis_zeit", DIREKT_SCRIPT)
    beginn = _time.monotonic()
    text = modul.hinweis("Write", {"file_path": ziele[0], "content": "x"}, str(REPO),
                         session_id="s-zeit", agent_id=None)
    dauer = _time.monotonic() - beginn
    assert text is not None
    assert text.count("Orts-Hinweis:") == 20, "Hinweis selbst bleibt vollstaendig"
    assert 1 <= len(versuche) <= 2, versuche
    assert dauer < 1.5, "Dauer deutlich unter 2 s: %.3f" % dauer
    rest = 20 - len(versuche)
    letzte = text.splitlines()[-1]
    assert "nicht im merkzettel vermerkt" in letzte.lower(), letzte
    assert "%d von %d" % (rest, len(ziele)) in letzte, letzte


def test_ort_nicht_bestimmbar_gemeinsame_grenze_und_einmal_laden(monkeypatch, tmp_path):
    """A (Runde 11): 30 Ziele, `<Ort>` nicht bestimmbar, je Protokoll-Zeile 0,3 s Wartezeit:
    hoechstens zwei Schreibversuche, Dauer deutlich unter 2 s, laden() hoechstens einmal je
    Aufruf; die Pruefung endet still."""
    import time as _time

    fake = _fake_orte(tmp_path)
    ziele = ["D:/neu_%02d" % i for i in range(30)]
    fake.angelegte_ziele = lambda werkzeug, eingabe, basis: list(ziele)
    lade_aufrufe = []

    def laden(pfad=None):
        lade_aufrufe.append(pfad)
        return {"version": 1, "zwecke": {}, "zonen": []}

    class OrteFehler(Exception):
        pass

    def zonen(liste=None, *, ort=None):
        raise OrteFehler("<Ort> nicht bestimmbar")

    versuche = []

    def langsam(art, pfad, **felder):
        versuche.append((art, pfad))
        _time.sleep(0.3)

    def beurteile(pfad, *, liste=None):
        try:
            zonen(liste)
        except OrteFehler as exc:
            langsam("fehler", str(pfad), meldung=str(exc))
        return None

    fake.OrteFehler = OrteFehler
    fake.laden = laden
    fake.zonen = zonen
    fake.beurteile = beurteile
    fake.protokoll_schreiben = langsam
    fake.form_stellen = lambda befehl, werkzeug, cwd=None: []
    monkeypatch.setitem(sys.modules, "orte", fake)
    modul = _modul("_ks_orte_hinweis_ortfehler", DIREKT_SCRIPT)
    beginn = _time.monotonic()
    text = modul.hinweis("Write", {"file_path": ziele[0], "content": "x"}, str(REPO),
                         session_id="s-ort", agent_id=None)
    dauer = _time.monotonic() - beginn
    assert text is None, "Pruefung endet still"
    assert 1 <= len(versuche) <= 2, versuche
    assert [art for art, _ in versuche] == ["fehler"], versuche
    assert dauer < 2.0, "Dauer deutlich unter 2 s: %.3f" % dauer
    assert len(lade_aufrufe) <= 1, lade_aufrufe


def test_start_fehler_bei_unbeschreibbarer_ablage_bleibt_stumm(monkeypatch, tmp_path):
    """B: start_text() wirft und die Ablage ist nicht beschreibbar: stdout und stderr bleiben
    leer, Exit 0 (die Fehler-Notiz laeuft mit umgeleitetem stderr)."""
    import orte as echte_orte

    block = tmp_path / "datei"
    block.write_text("x", encoding="utf-8")
    monkeypatch.setenv("KS_ABLAGE_ORDNER", str(block / "ablage"))
    monkeypatch.setattr(echte_orte, "start_text",
                        lambda: (_ for _ in ()).throw(RuntimeError("Liste kaputt")))
    monkeypatch.setitem(sys.modules, "orte", echte_orte)
    start = _modul("_ks_orte_start_stumm", START_SCRIPT)
    payload = {"hook_event_name": "SessionStart", "cwd": str(REPO), "session_id": "s-fehler"}
    roh = json.dumps(payload).encode("utf-8")
    stdin = io.TextIOWrapper(io.BytesIO(roh), encoding="utf-8")
    ziel = io.BytesIO()
    stdout = io.TextIOWrapper(ziel, encoding="utf-8", write_through=True)
    fehler = io.StringIO()
    monkeypatch.setattr(sys, "stdin", stdin)
    monkeypatch.setattr(sys, "stdout", stdout)
    monkeypatch.setattr(sys, "stderr", fehler)
    rc = start.main()
    stdout.flush()
    assert rc == 0
    assert ziel.getvalue() == b""
    assert fehler.getvalue() == ""


def test_grund_befehl_einfache_anfuehrung_bei_dollar_und_backtick(monkeypatch, tmp_path):
    """F: enthaelt der eingesetzte Pfad `$` oder einen Backtick, steht er im vorgeschlagenen
    grund-Befehl in einfachen statt doppelten Anfuehrungszeichen; ein Apostroph darin wird
    passend zur Shell maskiert (PowerShell verdoppelt, Bash schliesst und oeffnet)."""
    fake = _fake_orte(tmp_path)
    monkeypatch.setitem(sys.modules, "orte", fake)
    modul = _modul("_ks_orte_hinweis_zitat", DIREKT_SCRIPT)
    faelle = [
        ("Write", "D:/$cache/x.txt", "D:/$cache", "$cache"),
        ("Write", "D:/a`b/x.txt", "D:/a`b", "a`b"),
        # Runde 14, A: Apostroph zusammen mit `$`/Backtick und ohne beides.
        ("Write", "D:/a'b$cache/x.txt", "D:/a'b$cache", "a'b$cache"),
        ("Bash", "D:/a'b$cache/x.txt", "D:/a'b$cache", "a'b$cache"),
        ("PowerShell", "D:/a'b$cache/x.txt", "D:/a'b$cache", "a'b$cache"),
        ("Write", "D:/a'b/x.txt", "D:/a'b/x.txt", "a'b"),
    ]
    for werkzeug, pfad, oben, name in faelle:
        fake.protokoll.clear()
        fake.angelegte_ziele = lambda w, e, b, p=pfad: [p]
        fake.beurteile = lambda ziel, *, liste=None, n=name: {
            "zone": "D:/", "name": n, "gelistet": False, "grund": None, "existiert": False}
        if werkzeug in ("Bash", "PowerShell"):
            eingabe = {"command": "mkdir " + pfad}
        else:
            eingabe = {"file_path": pfad, "content": "x"}
        if "$" in oben or "`" in oben:
            if werkzeug == "PowerShell":
                zitat = "'%s'" % oben.replace("'", "''")
            else:
                zitat = "'%s'" % oben.replace("'", "'\\''")
        else:
            zitat = '"%s"' % oben
        text = modul.hinweis(werkzeug, eingabe, str(REPO))
        assert text is not None, pfad
        stelle = 'python scripts/orte.py grund %s "<Grund>"' % zitat
        assert stelle in text, (werkzeug, pfad, text)
        doppelt = 'python scripts/orte.py grund "%s" "<Grund>"' % oben
        if "$" in oben or "`" in oben:
            assert doppelt not in text, (werkzeug, pfad, text)
        if werkzeug == "Bash":
            teile = shlex.split(stelle)
            assert teile[3] == oben, (werkzeug, pfad, teile)
        assert pfad in text, text


def test_zeitgrenze_misst_nur_das_protokoll_schreiben(monkeypatch, tmp_path):
    """A (Runde 12): Auswerten dauert 0,6 s, ein Treffer -> die Zeile wird geschrieben (erste
    Zeile immer versucht), kein Satz ueber nicht vermerkte Zeilen."""
    import time as _time

    fake = _fake_orte(tmp_path)
    fake.angelegte_ziele = lambda werkzeug, eingabe, basis: ["D:/neu_langsam"]

    def langsam_beurteile(pfad, *, liste=None):
        _time.sleep(0.6)
        return {"zone": "D:/", "name": "neu_langsam", "gelistet": False,
                "grund": None, "existiert": False}

    fake.beurteile = langsam_beurteile
    monkeypatch.setitem(sys.modules, "orte", fake)
    modul = _modul("_ks_orte_hinweis_auswertung", DIREKT_SCRIPT)
    text = modul.hinweis("Write", {"file_path": "D:/neu_langsam", "content": "x"},
                         str(REPO), session_id="s-langsam", agent_id=None)
    assert text is not None and text.count("Orts-Hinweis:") == 1, text
    assert len(fake.protokoll) == 1, "erste Zeile wird immer versucht"
    assert fake.protokoll[0]["pfad"] == "D:/neu_langsam"
    assert "Nicht im Merkzettel vermerkt" not in text


def test_protokoll_fehler_zaehlt_als_nicht_vermerkt(monkeypatch, tmp_path):
    """B (Runde 12): False aus protokoll_schreiben zaehlt als nicht vermerkt, None gilt als
    geschrieben; eine werfende Zeile zaehlt ebenfalls als nicht vermerkt."""
    fake = _fake_orte(tmp_path)
    ziele = ["D:/neu_eins", "D:/neu_zwei"]
    fake.angelegte_ziele = lambda werkzeug, eingabe, basis: list(ziele)
    fake.beurteile = lambda pfad, *, liste=None: {
        "zone": "D:/", "name": pfad.split("/")[-1], "gelistet": False,
        "grund": None, "existiert": False}
    monkeypatch.setitem(sys.modules, "orte", fake)
    modul = _modul("_ks_orte_hinweis_schreibfehler", DIREKT_SCRIPT)

    # False bei der ersten Zeile -> genau eine von zwei nicht vermerkt.
    false_aufrufe = []

    def erste_false(art, pfad, **felder):
        false_aufrufe.append(pfad)
        return False if len(false_aufrufe) == 1 else True

    fake.protokoll_schreiben = erste_false
    text = modul.hinweis("Write", {"file_path": ziele[0], "content": "x"}, str(REPO))
    assert text is not None and text.count("Orts-Hinweis:") == 2, text
    letzte = text.splitlines()[-1]
    assert "Nicht im Merkzettel vermerkt" in letzte and "1 von 2" in letzte, letzte

    # None gilt als geschrieben -> kein Satz ueber nicht vermerkte Zeilen.
    fake.protokoll_schreiben = lambda art, pfad, **felder: None
    text = modul.hinweis("Write", {"file_path": ziele[0], "content": "x"}, str(REPO))
    assert text is not None and "Nicht im Merkzettel vermerkt" not in text, text

    # Wirft die erste Zeile, zaehlt sie als nicht vermerkt, die zweite None-Zeile ist geschrieben.
    aufrufe = []

    def erste_kaputt(art, pfad, **felder):
        aufrufe.append(pfad)
        if len(aufrufe) == 1:
            raise RuntimeError("Schreiben kaputt")
        return None

    fake.protokoll_schreiben = erste_kaputt
    text = modul.hinweis("Write", {"file_path": ziele[0], "content": "x"}, str(REPO))
    assert text is not None, text
    letzte = text.splitlines()[-1]
    assert "Nicht im Merkzettel vermerkt" in letzte and "1 von 2" in letzte, letzte
