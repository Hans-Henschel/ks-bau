"""#575 im Trockenlauf: ein bewusst gesperrtes CLI ist kein fehlendes CLI.

Rot-vor-Gruen: `run_dry()` Schritt D1 ("Binaries vorhanden") meldet `opencode`
als fehlend, obwohl dessen Startdatei bewusst auf `*.gesperrt-575` umbenannt im
PATH liegt (Eindaemmung #575). Damit faerbt `adapter_smoke.py --dry` jeden
Praxis-Lauf rot. Erwartet: gesperrt ist ein gemeldeter Zustand (PASS, Grund
sichtbar), fehlend bleibt rot.

Kein Kindprozess: `_run` (D2-D4) und `_step_bau_verweis` (D6) sind ersetzt; nur
D1 rechnet gegen echte PATH-Ordner (tmp_path) mit einem `which`-Doppel.

#3839: die Sperr-Erkennung hat EINE Quelle (`model_registry._gesperrt_grund`);
`adapter_smoke` greift per Modulzugriff darauf zu. Conftest stubbt sie suite-weit
auf None -- hier wird die echte Funktion zur Import-Zeit festgehalten und im
Test-Rumpf zurueckgesetzt.
"""
import adapter_smoke
import model_registry as mr

_ECHTE_GESPERRT_GRUND = getattr(mr, "_gesperrt_grund", None) or adapter_smoke._gesperrt_grund

# Was ein vollstaendig ausgestattetes Konto findet — opencode fehlt hier absichtlich.
GEFUNDEN = {
    "claude": "C:/fake/claude.cmd",
    "agy": "C:/fake/agy.cmd",
    "pi": "C:/fake/pi.md",
}


def _dry(monkeypatch, tmp_path, which_map, sperrdateien=()):
    """Echter `run_dry`-Weg ueber `main(["--dry"])`, nur Umgebung und Grenzen ersetzt."""
    for name in sperrdateien:
        (tmp_path / name).write_text("", encoding="utf-8")
    monkeypatch.setattr(mr, "_gesperrt_grund", _ECHTE_GESPERRT_GRUND, raising=False)
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.setattr(adapter_smoke, "which", lambda name: which_map.get(name))
    monkeypatch.setattr(adapter_smoke, "_run", lambda argv, timeout: (0, "", "", 0.0))
    monkeypatch.setattr(
        adapter_smoke, "_step_bau_verweis",
        lambda: adapter_smoke.StepResult("D6", "Bau-Verweis").mark("PASS"))
    gesehen = {}

    def merken(results, mode):
        gesehen["results"] = results
        return sum(1 for r in results if r.status == "FAIL")

    monkeypatch.setattr(adapter_smoke, "print_table", merken)
    exit_code = adapter_smoke.main(["--dry"])
    return exit_code, {r.step_id: r for r in gesehen["results"]}


def test_gesperrtes_cli_ist_kein_fehlendes(monkeypatch, tmp_path):
    exit_code, schritte = _dry(
        monkeypatch, tmp_path, GEFUNDEN,
        ("opencode.gesperrt-575", "opencode.cmd.gesperrt-575", "opencode.ps1.gesperrt-575"))
    d1 = schritte["D1"]
    assert d1.status != "FAIL", d1.detail
    assert "nicht auf PATH" not in d1.detail
    text = d1.snippet + " " + d1.detail
    assert "opencode gesperrt" in text                       # laut, nicht still
    assert "#575" in text
    assert exit_code == 0


def test_fehlendes_cli_ohne_sperrdatei_bleibt_rot(monkeypatch, tmp_path):
    exit_code, schritte = _dry(monkeypatch, tmp_path, GEFUNDEN)
    d1 = schritte["D1"]
    assert d1.status == "FAIL"
    assert "nicht auf PATH: opencode" in d1.detail
    assert "gesperrt" not in (d1.snippet + " " + d1.detail)
    assert exit_code == 1


def test_gefundenes_cli_bleibt_gefunden(monkeypatch, tmp_path):
    which_map = dict(GEFUNDEN, opencode="C:/fake/opencode.cmd")
    _, schritte = _dry(monkeypatch, tmp_path, which_map, ("claude.cmd.gesperrt-631",))
    d1 = schritte["D1"]
    assert d1.status == "PASS", d1.detail
    assert "claude gesperrt" not in (d1.snippet + " " + d1.detail)
    assert "C:/fake/claude.cmd" in d1.detail


def test_gesperrt_und_fehlend_zugleich_bleibt_rot(monkeypatch, tmp_path):
    which_map = {"agy": "C:/fake/agy.cmd", "pi": "C:/fake/pi.cmd"}
    exit_code, schritte = _dry(monkeypatch, tmp_path, which_map,
                               ("opencode.cmd.gesperrt-575",))
    d1 = schritte["D1"]
    assert d1.status == "FAIL"
    assert "nicht auf PATH: claude" in d1.detail
    assert "opencode gesperrt (#575)" in d1.snippet          # gesperrtes bleibt sichtbar
    assert exit_code == 1


def test_sperrdatei_ohne_nummer_gilt_nicht(monkeypatch, tmp_path):
    exit_code, schritte = _dry(monkeypatch, tmp_path, GEFUNDEN,
                               ("opencode.gesperrt-x", "opencode.gesperrt-"))
    d1 = schritte["D1"]
    assert d1.status == "FAIL", "nur <name>[.<ext>].gesperrt-<nr> mit Ziffern zaehlt"
    assert "nicht auf PATH: opencode" in d1.detail
    assert exit_code == 1
