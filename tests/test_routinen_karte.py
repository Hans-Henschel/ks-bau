"""E2/E4: echte Orca-Felder; keine Prozesse, keine Uhr und kein Schreiben im Test.

Verify RED faengt vorab: completed mit Exit 1 darf kein Erfolg sein; spaeterer
scheduledFor darf einen fehlenden Termin nicht abdecken. Alter Stand: Modul fehlt.
"""
import importlib
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from start_hilfe import verborgen_kwargs


@pytest.fixture
def karte(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return importlib.import_module("routinen_karte")


def zeit(stunde, minute=0):
    return datetime(2026, 12, 9, stunde, minute, tzinfo=UTC)


def ms(t):
    return int(t.timestamp() * 1000)


def lauf(t, status="completed", start=None, text="ERGEBNIS · probe · Exit 0 · OK"):
    return {"scheduledFor": ms(t), "status": status, "trigger": "scheduled",
            "startedAt": ms(t if start is None else start),
            "outputSnapshot": {"content": text, "truncated": False},
            "precheckResult": {"durationMs": 123, "stdout": "", "error": None}}


def bewerten(k, termine, laeufe, fenster, jetzt, **extra):
    return k.termine_bewerten({"name": "probe", **extra}, termine, laeufe, fenster, jetzt)


def test_ergebnis_exit1_ist_gescheitert(karte):
    r = lauf(zeit(5), text="ERGEBNIS · probe · Exit 1 · FEHLER · Handlungsbedarf ja")
    e = bewerten(karte, [zeit(5)], [r], [], zeit(6))[0]
    assert e["ergebnis"] == "gescheitert"
    assert e["zustand"] == "fehlgeschlagen"
    assert "Handlungsbedarf ja" in e["grund"]


@pytest.mark.parametrize("text,truncated", [("kein Ergebnis", False), ("", True),
    ("ERGEBNIS · probe · Exit 0 · abgekoppelt gestartet · Lauf nicht gespeichert", False),
    ("ERGEBNIS · fremd · Exit 0 · OK", False)])
def test_ergebnis_ohne_zeile_unbekannt(karte, text, truncated):
    r = lauf(zeit(5), text=text)
    r["outputSnapshot"]["truncated"] = truncated
    e = bewerten(karte, [zeit(5)], [r], [], zeit(6))[0]
    assert e["ergebnis"] == "unbekannt"
    assert e["zustand"] == "nicht_messbar"
    assert e["grund"] == "Ergebnis unbekannt"


def test_spaeterer_lauf_deckt_ausfall_nicht(karte):
    e = bewerten(karte, [zeit(10,45), zeit(11,45)], [lauf(zeit(11,45))],
                 [(zeit(9), None)], zeit(12))
    assert [r["zustand"] for r in e] == ["ausgeblieben", "puenktlich"]


def test_app_kurz_offen_nicht_messbar(karte):
    e = bewerten(karte, [zeit(5)], [lauf(zeit(6))], [(zeit(6), zeit(6,1))], zeit(8))[0]
    assert e["zustand"] == "nicht_messbar"
    assert e["ergebnis"] is None
    assert bewerten(karte, [zeit(5)], [], [], zeit(8))[0]["zustand"] == "nicht_messbar"


def test_standby_ueber_termin(karte):
    s = zeit(0) - timedelta(hours=4)
    f = karte.arbeitsfenster(s, [(zeit(4,30), zeit(8))], True)
    assert bewerten(karte, [zeit(5)], [], f, zeit(8,10))[0]["zustand"] == "ausstehend"
    e = bewerten(karte, [zeit(5)], [], f, zeit(9,5))[0]
    assert e["zustand"] == "ausgeblieben"
    assert "nach Standby" in e["grund"]
    f = karte.arbeitsfenster(s, [], False)
    assert bewerten(karte, [zeit(5)], [], f, zeit(9,5))[0]["zustand"] == "nicht_messbar"


def test_mehrfachtermine_im_schlaf(karte):
    ts = [zeit(2,45), zeit(3,45), zeit(4,45)]
    f = karte.arbeitsfenster(zeit(0), [(zeit(2), zeit(5,10))], True)
    assert [e["zustand"] for e in bewerten(karte, ts, [], f, zeit(5,20))] == [
        "nicht_messbar", "nicht_messbar", "ausstehend"]
    assert bewerten(karte, ts, [], f, zeit(6,10))[-1]["zustand"] == "ausgeblieben"


def test_nachgeholt_mit_scheduledFor(karte):
    r = lauf(zeit(5), start=zeit(8))
    e = bewerten(karte, [zeit(5)], [r], [(zeit(8), None)], zeit(8,10))[0]
    assert (e["zustand"], e["start"], e["ergebnis"]) == ("nachgeholt", zeit(8), "gelungen")


def test_uebersprungen_mit_grund(karte):
    r = lauf(zeit(5), "skipped_precheck")
    r["precheckResult"]["error"] = "Precheck timed out after 60s."
    e = bewerten(karte, [zeit(5)], [r], [], zeit(8))[0]
    assert e["zustand"] == "uebersprungen"
    assert e["dauer_ms"] == 123
    assert "timed out" in e["grund"]


def test_lauf_abruf_nach_zeitraum(karte, monkeypatch):
    calls = []
    # Absichtlich nicht nach scheduledFor sortiert: spaet nachgeholte alte Termine.
    rows = [lauf(zeit(0))] + [lauf(zeit(5)) for _ in range(168)]
    def orca(args):
        calls.append(args)
        return 0, json.dumps({"ok": True, "result": {"runs": rows}}), ""
    monkeypatch.setattr(karte, "orca_lauf", orca)
    assert len(karte.laeufe_lesen(zeit(4), zeit(6))) == 168
    assert calls == [["automations", "runs", "--json"]]


def test_fristen_und_historienluecke(karte):
    assert bewerten(karte, [zeit(5)], [], [(zeit(4), None)], zeit(5,10))[0]["zustand"] == "ausstehend"
    assert bewerten(karte, [zeit(5)], [], [(zeit(4), None)], zeit(6))[0]["zustand"] == "ausgeblieben"
    assert bewerten(karte, [zeit(5)], [], [(zeit(4), None)], zeit(6),
                    historie_seit=zeit(5,1))[0]["zustand"] == "nicht_messbar"
    assert bewerten(karte, [zeit(5)], [], [(zeit(6), None)], zeit(7))[0]["zustand"] == "ausgeblieben"


def test_orca_fehler_nie_null(karte, monkeypatch):
    monkeypatch.setattr(karte, "orca_lauf", lambda args: (1, "", "App zu"))
    d = karte.karte_lesen(zeit(8))
    assert d["zustand"] == "nicht_messbar"
    assert "Orca nicht erreichbar" in d["grund"]


@pytest.mark.parametrize("status,zustand", [("running", "laeuft"),
    ("dispatch_failed", "fehlgeschlagen"), ("neues_schema", "nicht_messbar")])
def test_status_und_fehlende_felder(karte, status, zustand):
    r = lauf(zeit(5), status)
    r["error"] = "dispatch error"
    assert bewerten(karte, [zeit(5)], [r], [], zeit(6))[0]["zustand"] == zustand
    r = lauf(zeit(5))
    del r["startedAt"]
    assert bewerten(karte, [zeit(5)], [r], [], zeit(6))[0]["zustand"] == "nicht_messbar"


def test_lebenszeichen_protokoll_und_kernel_rueckfall(karte):
    s = zeit(0)
    daten = {"start": s.isoformat(), "oldest": (s - timedelta(days=1)).isoformat(),
             "events": [{"provider": "Microsoft-Windows-Kernel-Power", "id": id_,
                         "time": t.isoformat(), "data": {}}
                        for id_, t in [(42, zeit(4,30)), (107, zeit(8))]]}
    fenster = karte.lebenszeichen_aus_json(daten)
    assert fenster == [(s, zeit(4,30)), (zeit(8), None)]
    assert fenster.nach_standby
    daten["oldest"] = zeit(1).isoformat()
    assert karte.lebenszeichen_aus_json(daten) == []
    daten["oldest"] = s.isoformat()
    daten["events"] = [{"provider": "Microsoft-Windows-Power-Troubleshooter", "id": 1,
                        "time": zeit(8).isoformat(),
                        "data": {"SleepTime": zeit(4,30).isoformat(),
                                 "WakeTime": zeit(8).isoformat()}}]
    assert karte.lebenszeichen_aus_json(daten) == fenster
    daten["events"].append({"provider": "Microsoft-Windows-Kernel-Power", "id": 506,
                            "time": zeit(9).isoformat(), "data": {}})
    assert karte.lebenszeichen_aus_json(daten) == []


def test_leseschicht_bis_json_einschliesslich_kosten(karte, monkeypatch, capsys):
    # Spec: L0_orca_list.json / L0_orca_runs.json, echte Feldnamen/RPC-Huelle.
    r = lauf(zeit(5))
    r.update(automationId="test-id", usage={"estimatedCostUsd": 0.125})
    automation = {"id": "test-id", "name": "KS-Worker-probe", "enabled": True,
                  "createdAt": ms(zeit(0)), "timezone": "UTC", "rrule": "0 5 * * *",
                  "nextRunAt": ms(zeit(5) + timedelta(days=1)), "missedRunGraceMinutes": 720}
    calls = []
    def orca(args):
        calls.append(args)
        if args == ["status", "--json"]:
            result = {"app": {"running": True, "pid": 123}, "runtime": {"reachable": True}}
        elif args == ["automations", "list", "--json"]:
            result = {"automations": [automation]}
        else:
            assert args == ["automations", "runs", "--json"]
            result = {"runs": [r]}
        return 0, json.dumps({"ok": True, "result": result}), ""
    def powershell(argv, **kwargs):
        from types import SimpleNamespace
        assert kwargs["stdin"] == karte.subprocess.DEVNULL
        assert "Get-WinEvent" in argv[-1] and "Get-Process -Id 123" in argv[-1]
        return SimpleNamespace(returncode=0, stderr="", stdout=json.dumps({
            "start": zeit(0).isoformat(), "oldest": (zeit(0)-timedelta(days=1)).isoformat(),
            "events": []}))
    monkeypatch.setattr(karte, "orca_lauf", orca)
    monkeypatch.setattr(karte.subprocess, "run", powershell)
    d = karte.karte_lesen(zeit(8))
    row = d["routinen"][0]
    assert row["kosten_usd_7d"] == 0.125
    assert row["nachholfrist_min"] == 720
    assert row["nächster_lauf"] == zeit(5) + timedelta(days=1)
    assert row["termine"][0]["zustand"] == "puenktlich"
    assert len(calls) == 3
    assert karte.main(["--json"]) == 0
    assert json.loads(capsys.readouterr().out)["zustand"] == "gelesen"
    r["usage"]["estimatedCostUsd"] = None
    assert karte.karte_lesen(zeit(8))["routinen"][0]["kosten_usd_7d"] is None


def test_historie_abruf_deckung_und_handkosten(karte, monkeypatch):
    alt = lauf(zeit(0), start=zeit(5))
    hand = {"scheduledFor": None, "trigger": "manual", "startedAt": ms(zeit(5)),
            "usage": {"estimatedCostUsd": 0.1}}
    monkeypatch.setattr(karte, "orca_lauf", lambda args: (
        0, json.dumps({"ok": True, "result": {"runs": [alt, hand]}}), ""))
    rows = karte.laeufe_lesen(zeit(4), zeit(6))
    assert len(rows) == 2  # nachgeholt und Handstart: Kosten folgen Start, nicht Soll
    assert rows.historie_seit == zeit(4)
    monkeypatch.setattr(karte, "orca_lauf", lambda args: (
        0, json.dumps({"ok": True, "result": {"runs": []}}), ""))
    assert karte.laeufe_lesen(zeit(4), zeit(6)).historie_seit == zeit(6)


@pytest.mark.parametrize("status", ["completed", "skipped_precheck"])
def test_juengster_nachgeholt_macht_aeltere_nicht_faellig(karte, status):
    # Naechster: test_mehrfachtermine_im_schlaf; neu: juengster hat bereits Lauf.
    ts = [zeit(2, 45), zeit(3, 45), zeit(4, 45)]
    f = karte.arbeitsfenster(zeit(0), [(zeit(2), zeit(5, 10))], True)
    rows = bewerten(karte, ts, [lauf(ts[-1], status, start=zeit(5, 11))], f, zeit(7))
    assert [r["zustand"] for r in rows[:2]] == ["nicht_messbar", "nicht_messbar"]
    assert rows[-1]["zustand"] == ("nachgeholt" if status == "completed" else "uebersprungen")


@pytest.mark.parametrize("kernel", [[42], [107], [42, 107]])
def test_primaeres_schlafpaar_traegt_unvollstaendigen_kernel(karte, kernel):
    # Naechster: test_lebenszeichen_protokoll_und_kernel_rueckfall; neu: Mischquellen.
    events = [{"provider": "Microsoft-Windows-Power-Troubleshooter", "id": 1,
               "time": zeit(8).isoformat(), "data": {
                   "SleepTime": zeit(4, 30).isoformat(), "WakeTime": zeit(8).isoformat()}}]
    events += [{"provider": "Microsoft-Windows-Kernel-Power", "id": i,
                "time": (zeit(4, 30) if i == 42 else zeit(8)).isoformat(), "data": {}}
               for i in kernel]
    assert karte.lebenszeichen_aus_json({"start": zeit(0).isoformat(),
        "oldest": zeit(0).isoformat(), "events": events}) == [
            (zeit(0), zeit(4, 30)), (zeit(8), None)]
    # Primaeres Paar darf einen spaeteren, unbelegten Schlaf nicht verdecken.
    events.append({"provider": "Microsoft-Windows-Kernel-Power", "id": 42,
                   "time": zeit(9).isoformat(), "data": {}})
    assert karte.lebenszeichen_aus_json({"start": zeit(0).isoformat(),
        "oldest": zeit(0).isoformat(), "events": events}) == []


@pytest.mark.parametrize("fehler", ["NoMatchingEventsFound", "AccessDenied"])
def test_powershell_leeres_systemprotokoll_vs_lesefehler(karte, fehler):
    # Naechster: test_leseschicht_bis_json_einschliesslich_kosten mockt PowerShell.
    # Einziger Huelle-Test: echter PS-Text, nur Windows-Lesegrenze ersetzt.
    ps = r'''
function Get-Process { param($Id) @{StartTime=[datetime]'2026-12-09T00:00:00Z'} }
function Get-WinEvent {
 param($FilterHashtable, $LogName, [switch]$Oldest, $MaxEvents)
 if ($FilterHashtable) {
   $err=[System.Management.Automation.ErrorRecord]::new(
     [System.Exception]::new('Test'), '__FEHLER__',
     [System.Management.Automation.ErrorCategory]::ObjectNotFound, $null)
   throw $err
 }
 @{TimeCreated=[datetime]'2026-12-08T00:00:00Z'}
}
'''.replace("__FEHLER__", fehler)
    p = karte.subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
        ps + karte._LEBENSZEICHEN_PS.replace("__PID__", "123")],
        stdin=karte.subprocess.DEVNULL, capture_output=True, text=True, timeout=30,
        **verborgen_kwargs())
    if fehler == "AccessDenied":
        assert p.returncode != 0
    else:
        assert p.returncode == 0, p.stderr
        assert karte.lebenszeichen_aus_json(json.loads(p.stdout)) == [(zeit(0), None)]


@pytest.mark.parametrize("status", ["skipped_precheck", "dispatch_failed"])
@pytest.mark.parametrize("betrag,erwartet", [(0.125, 0.125), (True, None), (None, None)])
def test_kosten_ohne_ki_lauf_und_ungueltige_betraege(karte, monkeypatch, status, betrag, erwartet):
    # Naechster: test_leseschicht_bis_json_einschliesslich_kosten; neu: usage:null.
    r = lauf(zeit(5))
    r.update(automationId="probe", usage={"estimatedCostUsd": betrag})
    ohne_ki = lauf(zeit(6), status)
    ohne_ki.update(automationId="probe", usage=None)
    def quelle(args):
        if args == ["status", "--json"]:
            return {"app": {"running": False}, "runtime": {"reachable": True}}
        if args == ["automations", "list", "--json"]:
            return {"automations": [{"id": "probe", "name": "probe", "enabled": False,
                                     "createdAt": ms(zeit(0))}]}
        return {"runs": [r, ohne_ki]}
    monkeypatch.setattr(karte, "_orca_json", quelle)
    assert karte.karte_lesen(zeit(8))["routinen"][0]["kosten_usd_7d"] == erwartet
    monkeypatch.setattr(karte, "laeufe_lesen", lambda *a: karte.LaufHistorie([ohne_ki], zeit(0)))
    assert karte.karte_lesen(zeit(8))["routinen"][0]["kosten_usd_7d"] == 0


@pytest.mark.parametrize("kernel", [[42], [107], [42, 107]])
def test_kernel_zeitversatz_verwirft_primaerpaar_nicht(karte, kernel):
    # Naechster: test_primaeres_schlafpaar_traegt_unvollstaendigen_kernel.
    # Neu: KP42 liegt vor SleepTime, KP107 nach PT1.time (keine Zeit-Toleranz).
    events = [{"provider": "Microsoft-Windows-Power-Troubleshooter", "id": 1,
               "time": zeit(8).isoformat(), "data": {
                   "SleepTime": zeit(4, 30).isoformat(), "WakeTime": zeit(8).isoformat()}}]
    events += [{"provider": "Microsoft-Windows-Kernel-Power", "id": i,
                "time": (zeit(4, 30) - timedelta(seconds=2) if i == 42
                         else zeit(8) + timedelta(seconds=3)).isoformat(), "data": {}}
               for i in kernel]
    f = karte.lebenszeichen_aus_json({"start": zeit(0).isoformat(),
        "oldest": zeit(0).isoformat(), "events": events})
    assert f == [(zeit(0), zeit(4, 30)), (zeit(8), None)]
    assert bewerten(karte, [zeit(5)], [], f, zeit(8, 10))[0]["zustand"] == "ausstehend"
    e = bewerten(karte, [zeit(5)], [], f, zeit(9, 5))[0]
    assert (e["zustand"], e["grund"]) == ("ausgeblieben", "nach Standby")


def test_doppelter_schlafbeginn_ohne_aufwachen_ist_unmessbar(karte):
    # Naechster: test_lebenszeichen_protokoll_und_kernel_rueckfall.
    # Neu: ein zweites KP42 darf den unbelegten ersten Schlaf nicht ersetzen.
    events = [{"provider": "Microsoft-Windows-Kernel-Power", "id": i,
               "time": t.isoformat(), "data": {}}
              for i, t in [(42, zeit(2)), (42, zeit(4)), (107, zeit(8))]]
    assert karte.lebenszeichen_aus_json({"start": zeit(0).isoformat(),
        "oldest": zeit(0).isoformat(), "events": events}) == []


def test_taktaenderung_erzeugt_keine_termine_vor_dtstart(karte, monkeypatch):
    # Naechster: test_leseschicht_bis_json_einschliesslich_kosten.
    # Neu: geaenderter Takt gilt erst ab dtstart, nicht rueckwirkend ab createdAt.
    def quelle(args):
        if args == ["status", "--json"]:
            return {"app": {"running": True}, "runtime": {"reachable": True}}
        return {"automations": [{"id": "probe", "name": "probe", "enabled": True,
            "createdAt": ms(zeit(0)), "dtstart": ms(zeit(4, 30)),
            "timezone": "UTC", "rrule": "0 * * * *"}]}
    monkeypatch.setattr(karte, "_orca_json", quelle)
    monkeypatch.setattr(karte, "laeufe_lesen", lambda *a: karte.LaufHistorie([], zeit(0)))
    monkeypatch.setattr(karte, "app_fenster_lesen", lambda s: ([(zeit(0), None)], None))
    rows = karte.karte_lesen(zeit(8))["routinen"][0]["termine"]
    assert [r["termin"] for r in rows] == [zeit(h) for h in range(5, 9)]
    assert all(r["termin"] >= zeit(4, 30) for r in rows)


def test_orca_error_ist_fehlgeschlagen(karte):
    # Naechster: test_status_und_fehlende_felder; neu: expliziter Orca-Status error.
    r = lauf(zeit(5), "error")
    r["error"] = "Bot failed"
    e = bewerten(karte, [zeit(5)], [r], [], zeit(6))[0]
    assert (e["zustand"], e["grund"]) == ("fehlgeschlagen", "Bot failed")


def test_ungueltiger_cron_bleibt_routinenlokal(karte, monkeypatch):
    # Naechster: test_orca_fehler_nie_null; neu: kaputte rrule neben guter Routine.
    def quelle(args):
        if args == ["status", "--json"]:
            return {"app": {"running": False}, "runtime": {"reachable": True}}
        if args == ["automations", "list", "--json"]:
            return {"automations": [{"id": n, "name": n, "enabled": True,
                "createdAt": ms(zeit(0)), "timezone": "UTC", "rrule": cron} for n, cron in [
                    ("kaputt", "FREQ=DAILY"), ("gut", "0 5 * * *")]]}
        return {"runs": [lauf(zeit(0))]}
    monkeypatch.setattr(karte, "_orca_json", quelle)
    rows = karte.karte_lesen(zeit(8))["routinen"]
    assert rows[0]["zustand"] == "nicht_messbar"
    assert rows[0]["grund"]
    assert rows[1]["name"] == "gut" and len(rows[1]["termine"]) == 1
