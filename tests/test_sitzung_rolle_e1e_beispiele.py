"""E1e (#4910): Beispiel-Tests B3, B6 bis B10 (Plan E1e, Block "Beispiele zur Abnahme").

Entstehen VOR dem Bau und beschreiben das Soll: die alten Rollenwerte `mini`/`chef` fallen, ein lauter Waechter
meldet eine alte Rollen-Zeile ("Mini:"/"Chef:") statt sie still zu lesen. Auf dem Stand vor dem Bau sind alle rot.
Der Bauer behandelt die Datei als schreibgeschuetzt (Abweichung nur mit Begruendungszeile im Test).

Alles unter tmp_path, kein Netz, kein Modell, keine echte Orca-App (Fake-Naehte der Bestandstests). Die Pi-Beispiele
brauchen node: fehlt es, scheitert der Test laut (kein skip).
Faengt nicht: andere Rechner (Mini-PC, Razer), die echte Orca-App, die echten Auftragsdateien.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import nachzug
import sitzung_rolle as sr
from start_hilfe import verborgen_kwargs
from test_orca_ticket import (  # Fake-Naehte und Hilfen der Bestandstests
    FERN_ORCA_3202, Fake, FakeAuf, FakeSelbst, orca_calls, ot, selbst_vormerken)
from test_pi_sitzung import _fahre
from test_ticket_wieder import NR as WIEDER_NR, Welt as WiederWelt, _modul as wieder_modul

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Hook-Vertrag (Anlasser-Skript, stdin, stdout als JSON) und Pi-Erweiterung (Node) liegen "
                         "an Prozessgrenzen",
    zustaendig="SYS-WORKER-01 #4910",
)

ROOT = Path(__file__).resolve().parents[1]
BASH = shutil.which("bash")
ZEILE_MINI = "Rollen-Zeile veraltet: \u201aMini:\u2018 \u2192 \u201aPlaner:\u2018"
ZEILE_CHEF = "Rollen-Zeile veraltet: \u201aChef:\u2018 \u2192 \u201aManager:\u2018"


@pytest.fixture
def auf_welt(tmp_path, monkeypatch):
    return FakeAuf(tmp_path, monkeypatch)


@pytest.fixture
def selbst_welt(tmp_path, monkeypatch):
    return FakeSelbst(tmp_path, monkeypatch)


@pytest.fixture
def fern_welt(auf_welt, tmp_path, monkeypatch):
    """Wie `fern_3202` in test_orca_ticket: nur die Prozessgrenze (Orca-Programm) und die Pause sind ersetzt."""
    programm = tmp_path / "fern_orca.py"
    programm.write_text(FERN_ORCA_3202, encoding="utf-8")
    spur = tmp_path / "fern_spur.jsonl"
    monkeypatch.setenv("FERN_SPUR", str(spur))
    monkeypatch.setenv("FERN_ZAEHLER", str(tmp_path / "zaehler"))
    monkeypatch.setenv("FERN_MODUS", "ok")
    monkeypatch.setenv("FERN_KIND", "ok")
    monkeypatch.setenv("FERN_STARTER", auf_welt.starter_wt)
    monkeypatch.setenv("FERN_STARTER_PFAD", str(auf_welt.caller))
    monkeypatch.setenv("FERN_STARTER_WT", auf_welt.starter_wt)
    monkeypatch.setattr(ot, "ORCA_BEFEHL", (sys.executable, str(programm)))

    def prozess(argv, cwd, erlaubt=(0,), **kw):
        p = subprocess.run(argv, cwd=tmp_path, capture_output=True, text=True, encoding="utf-8", check=False,
                           stdin=subprocess.DEVNULL, timeout=30, **verborgen_kwargs())
        if p.returncode not in erlaubt:
            raise ot.Abbruch(p.stderr + p.stdout)
        return p
    monkeypatch.setattr(auf_welt, "prozess", prozess, raising=False)
    monkeypatch.setattr(auf_welt, "orca", ot.Naht.orca.__get__(auf_welt))
    monkeypatch.setattr(ot.time, "sleep", lambda sekunden: None)
    return auf_welt, spur


@pytest.fixture
def wieder_welt(tmp_path, monkeypatch):
    """Wie `welt` in test_ticket_wieder: gh und git ersetzt, Ticket-Ordner unter tmp_path."""
    ts = wieder_modul()
    ordner = tmp_path / "ticket"
    ordner.mkdir()
    w = WiederWelt(ts, ordner)
    monkeypatch.setattr(ts, "_gh", w.gh)
    monkeypatch.setattr(ts, "_wieder_git", w.git)
    monkeypatch.setattr(ts.halte_tafel, "tafel_lesen", lambda zeit=None: w.tafel)
    monkeypatch.setattr(ts, "_ticket_nr_aus_ordner", lambda cwd: WIEDER_NR)
    w.rolle("ticket")
    return w


def _auftrag(ordner, anfang):
    (Path(ordner) / "Auftrag.md").write_text(
        "# Auftrag zu Ticket #9: T\n\n## Rolle\n%s Test #9\n\n## Ziel\nx\n" % anfang, encoding="utf-8")


def _hook(tmp_path, schalter, eingabe, anfang):
    """`bash scripts/hooks/nachzug_melder.sh [schalter]` wie der Harness: stdin = Hook-Eingabe, CLAUDE_PROJECT_DIR.
    Kein Versand (Fake-Orca), Merk-Ordner unter tmp_path. Rueckgabe: (Prozess, Merk-Ordner)."""
    assert BASH, "bash fehlt: der echte Hook-Aufruf kann nicht geprueft werden"
    (tmp_path / ".git").mkdir(exist_ok=True)
    _auftrag(tmp_path, anfang)
    fake = tmp_path / "fake_orca.py"
    fake.write_text("pass\n", encoding="utf-8")
    merk = tmp_path / "merk"
    env = dict(os.environ, CLAUDE_PROJECT_DIR=ROOT.as_posix(), PYTHONIOENCODING="utf-8",
               KS_ORCA_BIN=json.dumps([sys.executable, str(fake)]), **{nachzug.MERK_ORDNER_ENV: str(merk)})
    env.pop(nachzug.STILL_ENV, None)
    argv = [BASH, str(ROOT / "scripts" / "hooks" / "nachzug_melder.sh")] + ([schalter] if schalter else [])
    p = subprocess.run(argv, input=json.dumps(eingabe).encode("utf-8"), capture_output=True, env=env,
                       timeout=60, cwd=str(tmp_path), **verborgen_kwargs())
    assert p.returncode == 0, p.stderr
    return p, merk


# --------------------------------------------------------------------------------------------------- B3

def test_beispiel_3_alter_schalter_endet_laut(auf_welt, capsys):
    """B3. Faengt: `--rolle mini` wird still angenommen (Alias am Schalter); ein Ordner entsteht trotz Fehler.
    Die echte Grenze ist `ot.main` (argparse) mit Fake-Naht: ein echter Prozess-Lauf wuerde auf dem alten Stand
    wirklich einen Ordner anlegen. Faengt nicht: den echten Prozess-Aufruf."""
    w = auf_welt
    with pytest.raises(SystemExit) as exc:
        ot.main(["auf", "2700", "--rolle", "mini"], naht=w)
    assert exc.value.code == 2
    err = capsys.readouterr().err
    assert "invalid choice" in err
    assert all(wort in err for wort in ("manager", "planer", "ticket"))
    assert not (w.basis_dir / "2700").exists()
    assert w.log == [] and w.calls == [] and w.effects == []
    # Gegenprobe: der neue Wert legt die Datei mit "Planer: ..." an.
    assert ot.main(["auf", "2700", "--rolle", "planer"], naht=w) == 0
    text = (w.basis_dir / "2700" / "Auftrag.md").read_text(encoding="utf-8")
    assert "## Rolle\nPlaner: " in text


# --------------------------------------------------------------------------------------------------- B6

def test_beispiel_6_pi_lehnt_mini_ab(tmp_path):
    """B6. Faengt: das Pi-Werkzeug nimmt `mini` weiter an (ROLLE_ALIAS) oder meldet den alten Fehlertext.
    Faengt nicht: die echte Pi-GUI (Mock-Fixtures)."""
    assert shutil.which("node"), "node fehlt: das Pi-Werkzeug (JavaScript) kann nicht geprueft werden"
    alt = _fahre(tmp_path / "a", "start", ticket=900, rolle="mini", modell="mock/mock-a")
    assert not alt["r"]["ok"], alt["r"]
    assert "rolle ist Pflicht: planer oder ticket" in alt["r"]["fehler"]
    assert alt["startThread"] == 0 and alt["addWorkspace"] == 0
    neu = _fahre(tmp_path / "b", "start", ticket=900, rolle="planer", modell="mock/mock-a")
    assert neu["r"]["ok"], neu["r"]
    assert neu["r"]["details"]["rolle"] == "planer"
    assert "Rolle `ks-steuer`" in neu["startEingabe"]["inp"]["prompt"]
    assert neu["startThread"] == 1


# --------------------------------------------------------------------------------------------------- B7

def test_beispiel_7_alte_wechsel_datei_endet_im_fehler(selbst_welt, monkeypatch):
    """B7. Faengt: eine alte Wechsel-Datei (`"rolle": "mini"`, Zustand anmeldung) startet die Nachfolge still als
    Planer. Faengt nicht: einen echten Warte-Prozess (Fake-Naht)."""
    w = selbst_welt
    w.role = "mini"                      # selbst_vormerken schreibt den Wert unveraendert in die Datei
    w.folge = [("done", "a")] * 7
    daten = selbst_vormerken(w)
    assert ot.selbst_lesen(w.merker)["rolle"] == "mini"
    assert ot.selbst_lesen(w.merker)["zustand"] == "anmeldung"
    starts = []
    monkeypatch.setattr(ot, "sitzung_launchen", lambda *a, **k: starts.append(k) or None)
    w.pid = 202
    rc = ot.main(["neustart", w.nr, "--selbst-lauf", str(w.merker), "--zeichen", daten["zeichen"]], naht=w)
    assert rc == 1
    assert starts == []
    assert not orca_calls(w, "agent", "launch")
    danach = ot.selbst_lesen(w.merker)
    assert danach["zustand"] == "fehler"
    grund = str(danach.get("grund"))
    assert "mini" in grund and "manager, planer, ticket" in grund, grund


# --------------------------------------------------------------------------------------------------- B8

def test_beispiel_8_mini_pc_und_chef_bot_bleiben(fern_welt):
    """B8. Faengt: der Abbau reisst `--rechner mini` (Mini-PC) oder den Bot-Namen `chef` mit weg, weil dasselbe
    Wort auch als Rollenwert fiel. Faengt nicht: den echten Mini-PC oder die Orca-Routinen."""
    # Mini-PC: `auf 2700 --rechner mini` laeuft wie vorher (Terminal am Mini-Klon, Anlage meldet Erfolg).
    w, spur = fern_welt
    assert ot.main(["auf", "2700", "--rechner", "mini"], naht=w) == 0
    calls = [json.loads(z) for z in spur.read_text(encoding="utf-8").splitlines()]
    create = next(c for c in calls if c[:2] == ["terminal", "create"])
    assert create[create.index("--environment") + 1] == "mini"
    assert create[create.index("--worktree") + 1] == "path:D:/ks/Bau_System"
    # Chef-Bot: eine Routine mit `bot="chef"` behaelt ihren Bot-Namen in der Karte.
    import cockpit_quellen as cq
    plan = dict(zeitzone="Europe/Berlin", routinen=[dict(routine="probe", cron="0 11 * * *", bot="chef",
                                                         aktiv=True)], wachen=[])
    karte = dict(zustand="nicht_messbar", grund="Orca nicht erreichbar", erreichbar=False, routinen=None,
                 ausserhalb=dict(routinen=[]))
    zeilen = cq._routinen_karte(karte, plan)[0]["alle_routinen"]
    assert [z["bot"] for z in zeilen if z["name"] == "probe"] == ["chef"]
    # Nur als Rollenwert fallen die Woerter:
    with pytest.raises(ValueError):
        sr.rolle_normalisieren("chef")
    with pytest.raises(ValueError):
        sr.rolle_normalisieren("mini")


# --------------------------------------------------------------------------------------------------- B9

def test_beispiel_9_stop_hook_bleibt_stumm_bei_alter_zeile(tmp_path):
    """B9. Faengt: "Mini:" wird im Stop-Hook weiter als Planer gelesen (Ruhe-Datei entsteht), oder "Planer:"
    wird nicht mehr gelesen. Der Stop-Hook bleibt stdout-leer (Vertrag), auch bei der alten Zeile.
    Faengt nicht: wie Claude Code den Hook im echten Zug behandelt."""
    zustaende = {}
    for anfang in ("Mini:", "Planer:"):
        ordner = tmp_path / anfang.rstrip(":")
        ordner.mkdir()
        eingabe = dict(session_id="e1e-b9", turn_id="t1", hook_event_name="Stop", cwd=str(ordner),
                       stop_hook_active=False, background_tasks=[])
        p, merk = _hook(ordner, "--stop", eingabe, anfang)
        assert p.stdout == b"", p.stdout
        zustaende[anfang] = [json.loads(f.read_text(encoding="utf-8")) for f in merk.glob("*.ruhe.json")]
    assert zustaende["Mini:"] == [], zustaende["Mini:"]                 # alte Zeile: stumm, keine Ruhe-Datei
    assert zustaende["Planer:"] and zustaende["Planer:"][0]["zustand"] == "ruhig"


# -------------------------------------------------------------------------------------------------- B10

def test_beispiel_10_waechter_meldet_alte_zeile(tmp_path, monkeypatch, capsys, wieder_welt):
    """B10. Faengt: "Mini:" wird still als Planer gelesen oder nach dem Abbau still verschluckt; die Zeile fehlt im
    Eingabe-Hook, in `wieder` oder in `ruhen`; die Sitzung behaelt Delegator-Funktionen mit der alten Rolle.
    Faengt nicht: ob die Sitzung die Zeile an Hans weiterreicht."""
    # --- Funktionen aus dem Plan (Blatt-Modul): erkennen, nie uebersetzen.
    assert sr.VERALTET_ANFAENGE == (("Chef:", "Manager:"), ("Mini:", "Planer:"))
    text = "# A\n\n## Rolle\nMini: x\n"
    assert sr.rolle_veraltet_aus_auftragstext(text) == ("Mini:", "Planer:")
    assert sr.rolle_veraltet_aus_auftragstext("## Rolle\r\nChef: x\r\n") == ("Chef:", "Manager:")
    assert sr.rolle_veraltet_aus_auftragstext("## Rolle\nPlaner: x\n") is None
    assert sr.rolle_aus_auftragstext(text) is None                    # kein Alias: nie eine Rolle raten
    zeile = sr.veraltet_zeile("Mini:", "Planer:", "X/Auftrag.md")
    assert ZEILE_MINI in zeile and "X/Auftrag.md" in zeile and "sed -b -i" in zeile

    # --- Eingabe-Hook (UserPromptSubmit, echter Anlasser): additionalContext traegt die Zeile.
    eingabe = dict(session_id="e1e-b10", hook_event_name="UserPromptSubmit", cwd=str(tmp_path), prompt="weiter")
    p, merk = _hook(tmp_path, None, eingabe, "Mini:")
    kontext = json.loads(p.stdout.decode("utf-8"))["hookSpecificOutput"]["additionalContext"]
    assert ZEILE_MINI in kontext
    # Gegenprobe: mit "Planer:" gibt es diese Zeile nicht.
    gut = tmp_path / "gut"
    gut.mkdir()
    p2, _ = _hook(gut, None, dict(eingabe, cwd=str(gut)), "Planer:")
    assert "Rollen-Zeile veraltet" not in p2.stdout.decode("utf-8")

    # --- Keine Delegator-Funktion: Rolle None, nicht aktiv, keine Ruhe-Meldung.
    assert nachzug._rolle(str(tmp_path)) is None and nachzug._aktiv(str(tmp_path)) is False

    # --- `ticket_sitzung.py wieder` nennt dieselbe Zeile statt "Rolle nicht eingetragen".
    (wieder_welt.ordner / "Auftrag.md").write_text(
        "# Auftrag zu Ticket #%s: T\n\n## Rolle\nMini: Du fuehrst ... \n\n## Ziel\nx\n" % WIEDER_NR, encoding="utf-8")
    ausgabe = wieder_welt.lauf(capsys, "--kurz")[1]
    assert ZEILE_MINI in ausgabe and "Rolle nicht eingetragen" not in ausgabe

    # --- `orca_ticket.py ruhen` bricht ab und nennt dieselbe Zeile (Naht-Fake wie test_t7 in test_orca_ticket).
    f = Fake(tmp_path / "ruhen", monkeypatch)
    for name in ("_ruhe_ticket", "ruhen_ohne_ordner"):
        monkeypatch.setattr(ot, name, lambda *a, **k: (_ for _ in ()).throw(ot.Abbruch("ROLLEN-PRUEFUNG-BESTANDEN")))
    _auftrag(f.caller, "Mini:")
    monkeypatch.chdir(f.caller)
    capsys.readouterr()
    rc = ot.main(["ruhen", "--ticket", "2118", "--hans-wort", "ja"], naht=f)
    err = capsys.readouterr().err
    assert rc == 1 and "ROLLEN-PRUEFUNG-BESTANDEN" not in err
    assert "nur Manager oder Planer" in err and ZEILE_MINI in err
