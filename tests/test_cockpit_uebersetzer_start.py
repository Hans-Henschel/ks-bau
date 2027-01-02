"""E4: Start/Monatslog und echte OS-Sperre; nur Prozess-/Adaptergrenze ersetzt.
Vor Bau betroffene Dateien: cockpit_takt_start/uebersetzer_start,
cockpit_uebersetzer/kurz/quellen/erzeuger, deren Tests, SCRIPTS.md,
Inventar tests/fixtures/ks_bau_schnitt_2_2/gruppen.json, Belege E4/E5.
Abhaengigkeiten: start_hilfe, lauf_sperre, Cache/Freigabe, nullable-Schema,
Detailseiten (nur Konsument). Adapter/Frontend/Aufgabe/Regeln-Aenderung: leer.
Gefangene Fehler: fehlender wartender Uebersetzer-Start und zweiter Modelllauf.
"""
import importlib
import subprocess
from pathlib import Path
from types import SimpleNamespace
import xml.etree.ElementTree as ET

import pytest
import cockpit_takt_start
from start_hilfe import verborgen_kwargs


# Naechster: test_ausgelieferte_aufgaben_ergeben_mit_vorgaben_gueltige_vorlagen
# prueft XML/Orts-Platzhalter allgemein, nicht Takt, Aktion und Aufgabenname.
# Rueckverfolgung: dieser Auftrag, 1 | „Die Vorlage startet alle 15 Minuten nur
# scripts/cockpit_uebersetzer_start.py“.
def test_aufgaben_vorlage_cockpit_uebersetzer():
    from scripts import ks_ort_abgleich as oa

    vorlage = Path(__file__).resolve().parents[1] / "docs/worker/cockpit_uebersetzer.task.xml"
    assert vorlage.is_file(), "Aufgaben-Vorlage fuer den Uebersetzer fehlt"
    text = vorlage.read_text(encoding="utf-8")
    assert "@@{" not in text
    ns = {"t": "http://schemas.microsoft.com/windows/2004/02/mit/task"}
    root = ET.fromstring(text)
    assert root.tag == "{" + ns["t"] + "}Task"
    triggers = root.find("t:Triggers", ns)
    assert triggers is not None and len(triggers) == 1
    trigger = triggers[0]
    assert trigger.tag == "{" + ns["t"] + "}TimeTrigger"
    assert trigger.findtext("t:StartBoundary", namespaces=ns) == "2026-12-01T00:13:00"
    assert trigger.findtext("t:Enabled", namespaces=ns) == "true"
    repetition = trigger.find("t:Repetition", ns)
    assert repetition is not None
    assert repetition.findtext("t:Interval", namespaces=ns) == "PT15M"
    assert repetition.find("t:Duration", ns) is None
    assert repetition.findtext("t:StopAtDurationEnd", namespaces=ns) == "false"
    principals = root.find("t:Principals", ns)
    assert principals is not None and len(principals) == 1
    principal = principals[0]
    assert principal.tag == "{" + ns["t"] + "}Principal"
    assert principal.findtext("t:UserId", namespaces=ns) == "KS_CURRENT_USER_PLACEHOLDER"
    assert principal.findtext("t:LogonType", namespaces=ns) == "InteractiveToken"
    assert principal.findtext("t:RunLevel", namespaces=ns) == "LeastPrivilege"
    for key, value in {
        "MultipleInstancesPolicy": "IgnoreNew", "ExecutionTimeLimit": "PT0S",
        "DisallowStartIfOnBatteries": "false", "StopIfGoingOnBatteries": "false",
        "Enabled": "true",
    }.items():
        assert root.findtext(f"t:Settings/t:{key}", namespaces=ns) == value, key
    actions = root.find("t:Actions", ns)
    assert actions is not None and len(actions) == 1
    assert actions.attrib["Context"] == principal.attrib["id"]
    action = actions[0]
    assert action.tag == "{" + ns["t"] + "}Exec"
    assert action.findtext("t:Command", namespaces=ns) == "pythonw.exe"
    assert action.findtext("t:Arguments", namespaces=ns) == r"-B scripts\cockpit_uebersetzer_start.py"
    assert action.findtext("t:WorkingDirectory", namespaces=ns) == (
        r"{KS_SYSTEM_ORT}\Bau_System.fremd\ks-bau\_haupt")
    assert oa.AUFGABEN_NAMEN["cockpit_uebersetzer"] == "KS_cockpit_uebersetzer"
    assert oa.aufgaben_name(vorlage.name) == "KS_cockpit_uebersetzer"


# Naechster: test_aufgaben_vorlage_cockpit_uebersetzer prueft XML vor,
# nicht nach der Ortsersetzung und nicht den unveraenderten Kopf-Kommentar.
# Rueckverfolgung: Runde 4, a | Platzhalter nur im XML-Wert, nicht im Kommentar.
def test_anlege_schritte_ueberstehen_ortsersetzung():
    from scripts import ks_ort_abgleich as oa

    text = (Path(__file__).resolve().parents[1] /
            "docs/worker/cockpit_uebersetzer.task.xml").read_text(encoding="utf-8")
    kommentar = text.split("<!--", 1)[1].split("-->", 1)[0]
    assert "--" not in kommentar
    # Dieselbe Ersetzung wie aufgaben_dateien(); keine Rechnerwerte laden.
    ersetzt = text.replace(oa.PLATZHALTER_ORT, oa.xml_escape(oa.ort_win(r"X:\a--b")))
    root = ET.fromstring(ersetzt)
    assert ersetzt.split("<!--", 1)[1].split("-->", 1)[0] == kommentar
    assert oa.PLATZHALTER_ORT not in kommentar
    assert "$ort = '{KS_' + 'SYSTEM_ORT}'" in kommentar
    ns = {"t": "http://schemas.microsoft.com/windows/2004/02/mit/task"}
    assert root.findtext("t:Actions/t:Exec/t:WorkingDirectory", namespaces=ns) == (
        r"X:\a--b\Bau_System.fremd\ks-bau\_haupt")


# Naechster: test_aufgaben_vorlage_cockpit_uebersetzer prueft Soll-XML,
# nicht die vollstaendige Pruefanleitung fuer die angemeldete Aufgabe.
# Rueckverfolgung: Runde 4, b | Abgleich vergleicht jedes gesetzte Feld.
def test_anlege_abgleich_nennt_alle_felder():
    text = (Path(__file__).resolve().parents[1] /
            "docs/worker/cockpit_uebersetzer.task.xml").read_text(encoding="utf-8")
    abgleich = text.split("  3. Abgleich", 1)[1].split("-->", 1)[0]
    assert "Get-ScheduledTask" in abgleich
    assert "Export-ScheduledTask" not in abgleich
    for ausdruck in (
        "@($angemeldet.Triggers).Count", "@($angemeldet.Actions).Count",
        "$trigger.Enabled", "$trigger.StartBoundary", "$trigger.Repetition.Interval",
        "$trigger.Repetition.Duration", "$trigger.Repetition.StopAtDurationEnd",
        "$angemeldet.Settings.Enabled", "$angemeldet.Settings.MultipleInstances",
        "$angemeldet.Settings.ExecutionTimeLimit",
        "$angemeldet.Settings.DisallowStartIfOnBatteries",
        "$angemeldet.Settings.StopIfGoingOnBatteries",
        "$angemeldet.Principal.LogonType", "$angemeldet.Principal.RunLevel",
        "$angemeldet.Principal.UserId", "$aktion.Execute", "$aktion.Arguments",
        "$aktion.WorkingDirectory", "$task.Task.Principals.Principal.UserId",
        "[Security.Principal.NTAccount]", "Translate([Security.Principal.SecurityIdentifier])",
        "'PT15M'", "'PT0S'", "'IgnoreNew'", "'Interactive'", "'Limited'",
        "Aufgabe entspricht der Vorlage", 'throw "Aufgabe weicht ab: $feld"',
    ):
        assert ausdruck in abgleich, ausdruck
    assert "$ist[$feld] -cne $soll[$feld]" in abgleich
    # Nur Erwaehnen reicht nicht: jedes Ist-Feld braucht einen Soll-Vergleich.
    import re
    felder = {
        "Trigger.Enabled", "StartBoundary", "Repetition.Interval",
        "Repetition.Duration", "Repetition.StopAtDurationEnd", "Settings.Enabled",
        "MultipleInstances", "ExecutionTimeLimit", "DisallowStartIfOnBatteries",
        "StopIfGoingOnBatteries", "LogonType", "RunLevel", "UserId", "Execute",
        "Arguments", "WorkingDirectory", "Description",
    }
    for name in ("soll", "ist"):
        block = abgleich.split(f"${name} = @{{", 1)[1].split("\n    }", 1)[0]
        assert set(re.findall(r"^\s*'?([\w.]+)'? =", block, re.M)) == felder
    for zeile in (
        "Description = [string]$task.Task.RegistrationInfo.Description",
        "Description = [string]$angemeldet.Description",
        "'Trigger.Enabled' = $true", "'Settings.Enabled' = $true",
        "'Repetition.Duration' = ''", "'Repetition.StopAtDurationEnd' = $false",
        "DisallowStartIfOnBatteries = $false", "StopIfGoingOnBatteries = $false",
    ):
        assert zeile in abgleich, zeile


@pytest.mark.parametrize("code", [0, 7])
@pytest.mark.parametrize("wirt", ["python.exe", "pythonw.exe"])
def test_starter_wartet_und_schreibt_monatsdatei(tmp_path, monkeypatch, code, wirt):
    starter = importlib.import_module("cockpit_uebersetzer_start")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("KS_COCKPIT_ORDNER", "ausgabe")
    (tmp_path / "python.exe").touch()
    monkeypatch.setattr(starter.sys, "executable", str(tmp_path / wirt))
    aufrufe = []
    def run(argv, **kw):
        aufrufe.append(argv)
        assert argv == [str(tmp_path / "python.exe"),
                        str(Path(starter.__file__).resolve().parent / "cockpit_uebersetzer.py"), "lauf"]
        assert kw["env"]["KS_COCKPIT_ORDNER"] == str((tmp_path / "ausgabe").resolve())
        assert kw["cwd"] == Path(starter.__file__).resolve().parents[1]
        assert kw["stdin"] == subprocess.DEVNULL and kw["check"] is False
        assert kw["stderr"] is kw["stdout"]
        for k, v in verborgen_kwargs().items():
            assert kw[k] == v
        assert "timeout" not in kw  # W15: Ende ueber Lebenszeichen des Kindes.
        assert "START" in Path(kw["stdout"].name).read_text(encoding="utf-8")
        kw["stdout"].write(b"kind-ausgabe\n")
        return SimpleNamespace(returncode=code)
    monkeypatch.setattr(cockpit_takt_start.subprocess, "run", run)
    assert starter.main([]) == code
    assert starter.main([]) == code
    (datei,) = (tmp_path / "ausgabe").glob("uebersetzer_ausgabe_????-??.log")
    zeilen = datei.read_text(encoding="utf-8").splitlines()
    assert len(aufrufe) == 2
    assert len(zeilen) == 6 and zeilen[1] == zeilen[4] == "kind-ausgabe"
    assert zeilen[2].endswith(f"ENDE exit={code}") and zeilen[5].endswith(f"ENDE exit={code}")


def test_zweiter_start_ohne_zweiten_lauf(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    import builtins
    import cockpit_erzeuger as ce
    from test_cockpit_uebersetzer import Welt, freigabe_schreiben
    starter = importlib.import_module("cockpit_uebersetzer_start")
    welt = Welt(tmp_path, monkeypatch)
    freigabe_schreiben(welt.freigabe, "handgriff")
    welt.quellen(hand=["Dienst neu starten alpha"])
    drin, frei, wartet = Event(), Event(), Event()
    def adapter(argv):
        drin.set()
        # Test-Deckel 10 s: nur Haengerdiagnose, keine Produkt-Zeitgrenze.
        assert frei.wait(10), "erster Adapter wurde nicht freigegeben"
        return welt.adapter(argv)
    monkeypatch.setattr(welt.ue, "adapter_starten", adapter)
    def meldung(*args, **kw):
        if "wartet auf Sperre uebersetzer.lock" in str(args):
            wartet.set()
        builtins.print(*args, **kw)
    monkeypatch.setattr(ce, "print", meldung, raising=False)
    monkeypatch.setattr(ce, "SPERR_MELDUNG_S", 0)
    # Kindprozess-Attrappe faehrt den echten Uebersetzer samt echter OS-Sperre.
    monkeypatch.setattr(cockpit_takt_start.subprocess, "run",
                        lambda argv, **kw: SimpleNamespace(returncode=welt.ue.main(argv[2:])))
    with ThreadPoolExecutor(max_workers=2) as pool:
        erster = pool.submit(starter.main, [])
        try:
            assert drin.wait(10), "erster Lauf startet nicht"
            zweiter = pool.submit(starter.main, [])
            assert wartet.wait(10), "zweiter Lauf meldet die Sperre nicht"
        finally:
            frei.set()
        assert erster.result(timeout=10) == zweiter.result(timeout=10) == 0
    assert len(welt.aufrufe) == 1
    assert [z["aufrufe"] for z in welt.zeilen()] == [1, 0]
    assert not any(z["fehler"] for z in welt.zeilen())
