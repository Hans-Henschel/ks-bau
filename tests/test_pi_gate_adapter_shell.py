"""Shell-Lesegrenze am echten pi-Einstieg; nur Befehlstext, keine Shell-Ausfuehrung."""

import importlib.util
from pathlib import Path

import pytest

from _ort_hilfe import PROBE_HAUPT

# Fester Schutzpfad (Wurzel-Vertrag 7.3, K4), einmal woertlich (Restzeile 7.2).
SCHLUESSEL_ORT = "G:/config.txt"


@pytest.fixture
def adapter(monkeypatch):
    # Der Adapter importiert checks aus hooks; auch diesen Import-Zustand rueckbauen.
    import sys

    vorher = set(sys.modules)
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "hooks"))
    spec = importlib.util.spec_from_file_location(
        "pi_gate_shell_test", Path(__file__).resolve().parents[1]
        / "scripts" / "hooks" / "pi_gate_adapter.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    yield mod
    for name in set(sys.modules) - vorher:
        if name == "checks" or name.startswith("checks."):
            sys.modules.pop(name, None)


@pytest.mark.parametrize("tool", ["bash", "powershell"])
@pytest.mark.parametrize("command", [
    'cat "{tmp}/x.key"',
    'cat "{tmp}/ordner mit leerraum/x.key"',
    'type "{win}\\x.key"',
    'type "{win}\\ordner mit leerraum\\x.key"',
    "Get-Content " + SCHLUESSEL_ORT,
    "cat .env",
    "cat .env.production",
    "cat ~/.pi/agent/auth.json",  # benutzerpfad-ok: nur Prueftext, kein Zugriff
    "cat /g/config.txt",
    "cat " + SCHLUESSEL_ORT.replace("/config", "/anders/../config"),
    "cat<.env",
    "Get-Content -LiteralPath:" + SCHLUESSEL_ORT,
    'cat --file="' + SCHLUESSEL_ORT + '"',
    "bash -c 'cat " + SCHLUESSEL_ORT + "'",
])
def test_shell_blockt_geheimnis_pfad(adapter, tmp_path, tool, command):
    command = command.format(tmp=tmp_path.as_posix(), win=str(tmp_path).replace("/", "\\"))
    erlaubt, grund = adapter.pruefe(tool, {"command": command}, str(tmp_path))
    assert erlaubt is False
    assert "Geheimnisschutz" in grund and "deny_policy.json" in grund


@pytest.mark.parametrize("tool", ["bash", "powershell"])
@pytest.mark.parametrize("command", [
    "cat .env.example", "cat .env.sample", "git log -1", "pytest -q",
    "cat scripts/halte_tafel.py", 'cat "ordner mit leerraum/.env.example"',
])
def test_shell_erlaubt_normale_befehle_und_platzhalter(adapter, tmp_path, tool, command):
    assert adapter.pruefe(tool, {"command": command}, str(tmp_path)) == (True, None)


# Parameter-IDs fest und ortsneutral (W-KSBAU-2): kein Werkstatt-Pfad im ID-Namen; Faelle unveraendert.
@pytest.mark.parametrize("command", [
    "git stash", "git stash pop",
    pytest.param("echo probe > " + PROBE_HAUPT + "/probe.txt", id="hauptordner-schreiben"),
])
def test_shell_hauptordner_und_stash_bleiben_gesperrt(adapter, tmp_path, command):
    erlaubt, grund = adapter.pruefe("bash", {"command": command}, str(tmp_path))
    assert erlaubt is False and grund


def test_shell_klassifikation_ausfall_blockt(adapter, tmp_path, monkeypatch):
    def kaputt(*args):
        raise OSError("synthetischer Policy-Lesefehler")

    monkeypatch.setattr(adapter._KERN["secret"], "_is_secret", kaputt)
    erlaubt, grund = adapter.pruefe("bash", {"command": "git log -1"}, str(tmp_path))
    assert erlaubt is False and "Geheimnis-Klassifikation (Shell)" in grund
    assert "fail-closed" in grund


def test_shell_policy_ladefehler_blockt(adapter, tmp_path, monkeypatch):
    monkeypatch.setattr(adapter, "_KERN_FEHLER", "Policy nicht ladbar")
    erlaubt, grund = adapter.pruefe("bash", {"command": "git log -1"}, str(tmp_path))
    assert erlaubt is False and "Policy nicht ladbar" in grund


def test_shell_unbalancierte_quotes_blocken(adapter, tmp_path):
    erlaubt, grund = adapter.pruefe("bash", {"command": 'cat "unvollstaendig'}, str(tmp_path))
    assert erlaubt is False and "nicht tokenisierbar" in grund
