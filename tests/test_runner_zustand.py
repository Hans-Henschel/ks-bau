"""E5: echter Hauptablauf, OS-Messungen hermetisch an der Systemgrenze."""

import json
from pathlib import Path
import runpy
import subprocess
import sys

import pytest

from scripts import runner_zustand as rz


ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Prueft die Prozess-Grenze mit Attrappen; kein echter Programmstart.",
    zustaendig="Ticket #3127",
)


@pytest.fixture
def stand(monkeypatch):
    daten = {"konto": "probe", "konto_sid": "S-1-5-20", "dienstzahl": 2,
             "programme": {"git": {"pfad": "probe/git", "version": "1.2", "zustand": "ok"}},
             "pakete": {"pytest": "8.2"},
             "schreibsperre": "aktive Probe im Schritt Umgebung pruefen",
             "probe_pfade": {"probe": "vorhanden"}}
    monkeypatch.setattr(rz, "ist", lambda: daten)
    return daten


@pytest.mark.parametrize("weg", ["lokal", "github"])
def test_abweichung_und_zusatz_melden(monkeypatch, tmp_path, capsys, stand, weg):
    soll = dict(stand, konto_sid="S-1-5-19", programme={})
    datei = tmp_path / "soll.md"
    datei.write_text("```runner-zustand\n" + json.dumps({weg: soll}) + "\n```\n", encoding="utf-8")
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    assert rz.main(["abgleich", "--weg", weg, "--soll", str(datei)]) == 0
    text = capsys.readouterr().out
    assert "::warning::Runner-Zustand" in text
    assert "konto_sid" in text and "Zusatz-Programm: git" in text
    bericht = summary.read_text(encoding="utf-8")
    assert "Zusatz-Programm: git" in bericht and "S-1-5-19" in bericht
    assert '"dienstzahl": 2' in bericht


@pytest.mark.parametrize("weg", ["lokal", "github"])
def test_kaputtes_soll_exit_null(monkeypatch, tmp_path, capsys, stand, weg):
    datei = tmp_path / "kaputt.md"
    datei.write_text("```runner-zustand\n{kaputt}\n```\n", encoding="utf-8")
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    assert rz.main(["abgleich", "--weg", weg, "--soll", str(datei)]) == 0
    assert "::warning::Runner-Zustand: eigener Fehler (JSONDecodeError)" in capsys.readouterr().out
    assert "eigener Fehler (JSONDecodeError)" in summary.read_text(encoding="utf-8")


def test_summary_fehler_bleibt_null(monkeypatch, tmp_path, capsys, stand):
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path))
    assert rz.main(["abgleich", "--weg", "lokal", "--soll", "fehlt.md"]) == 0
    assert "::warning::" in capsys.readouterr().out


@pytest.mark.parametrize("argv", [
    ["ist"],
    ["abgleich", "--weg", "lokal", "--soll", "fehlt.md"],
    ["abgleich", "--weg", "github", "--soll", "fehlt.md"],
])
def test_importfehler_bleibt_null(monkeypatch, tmp_path, capsys, argv):
    # Frischer Skript-Namensraum statt reload: bestehende Modulreferenzen bleiben intakt.
    monkeypatch.setitem(sys.modules, "scripts.start_hilfe", None)
    monkeypatch.setattr(sys, "argv", ["runner_zustand.py", *argv])
    monkeypatch.setattr(sys, "path", sys.path.copy())
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    with pytest.raises(SystemExit) as ende:
        runpy.run_path(str(ROOT / "scripts/runner_zustand.py"), run_name="__main__")
    assert ende.value.code == 0
    assert "::warning::Runner-Zustand: eigener Fehler (ModuleNotFoundError)" in capsys.readouterr().out
    assert "eigener Fehler (ModuleNotFoundError)" in summary.read_text(encoding="utf-8")


def test_ist_ohne_umgebungswerte(monkeypatch, capsys):
    monkeypatch.setenv("KS_GEHEIME_PROBE", "geheimer-stichprobenwert-3127")
    monkeypatch.setattr(rz, "_abfrage", lambda argv, **kw: ('"probe-konto","S-1-5-20"', "ok") if argv[0] == "whoami" else ("0", "ok"))
    monkeypatch.setattr(rz.shutil, "which", lambda name: None)
    monkeypatch.setattr(rz.importlib.metadata, "version", lambda name: "1.2.3")
    monkeypatch.setattr(rz, "_pfad_zustand", lambda pfad: "vorhanden")
    assert rz.main(["ist"]) == 0
    text = capsys.readouterr().out
    assert "geheimer-stichprobenwert-3127" not in text
    assert "KS_GEHEIME_PROBE" not in text
    daten = json.loads(text)
    assert daten["konto"] == "probe-konto" and "programme" in daten
    assert daten["schreibsperre"] == "aktive Probe im Schritt Umgebung pruefen"


def test_version_abweichung_und_bootstrap():
    assert rz._vergleichen({"version": "1.0"}, {"version": "2.0"})
    assert "Soll unvollstaendig" in rz._vergleichen(rz.NACHTRAGEN, "2.0")[0]
    assert rz._vergleichen({"version": "2.0"}, {"version": "2.0"}) == []


def test_lokalisiertes_konto_sid_und_oem(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(rz.sys, "platform", "win32")
    monkeypatch.setattr(rz.shutil, "which", lambda name: None)
    monkeypatch.setattr(rz.importlib.metadata, "version", lambda name: "1.2.3")
    monkeypatch.setattr(rz, "_pfad_zustand", lambda pfad: "vorhanden")
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)

    def run(argv, **kwargs):
        assert kwargs["errors"] == "strict"
        if argv[0] == "whoami":
            assert argv == ["whoami", "/user", "/fo", "csv", "/nh"]
            assert kwargs["encoding"] == "oem"
            # Feste deutsche OEM-Bytes; kein Zugriff auf das echte OS-Konto.
            text = b'"nt-autorit\x84t\\netzwerkdienst","S-1-5-20"'.decode("cp850")
        else:
            text = "12"
        return subprocess.CompletedProcess(argv, 0, text)

    monkeypatch.setattr(rz.subprocess, "run", run)
    daten = rz.ist()
    assert daten["konto"] == "nt-autorität\\netzwerkdienst"
    assert daten["konto_sid"] == "S-1-5-20"
    assert "\ufffd" not in json.dumps(daten, ensure_ascii=False)
    soll = dict(daten, konto="nt authority\\networkservice")
    datei = tmp_path / "soll.md"
    datei.write_text("```runner-zustand\n" + json.dumps({"lokal": soll}) + "\n```\n", encoding="utf-8")
    assert rz.main(["abgleich", "--weg", "lokal", "--soll", str(datei)]) == 0
    assert "::warning::" not in capsys.readouterr().out
    soll["konto_sid"] = "S-1-5-19"
    assert rz._vergleichen(soll, daten) == ['konto_sid: Soll "S-1-5-19", Ist "S-1-5-20"']


def test_dekodierfehler_kein_ersatzzeichen(monkeypatch):
    def run(*args, **kwargs):
        assert kwargs["errors"] == "strict"
        raise UnicodeDecodeError("utf-8", b"\x84", 0, 1, "invalid start byte")

    monkeypatch.setattr(rz.subprocess, "run", run)
    assert rz._abfrage(["probe"]) == (None, "nicht dekodierbar")


def test_lokaler_sollstand_vollstaendig_bash_bleibt_warnung(monkeypatch, capsys):
    datei = ROOT / "docs/referenz/REFERENZ_Runner-Zustand.md"
    text = datei.read_text(encoding="utf-8")
    daten = json.loads(rz.re.findall(r"^```runner-zustand\s*\n(.*?)^```\s*$", text, rz.re.M | rz.re.S)[0])
    lokal = daten["lokal"]
    assert rz.NACHTRAGEN not in json.dumps(lokal)
    assert rz.NACHTRAGEN in json.dumps(daten["github"])
    assert lokal["konto_sid"] == "S-1-5-20" and lokal["dienstzahl"] == 12
    assert all(set(p) == {"pfad", "version", "zustand"} for p in lokal["programme"].values())
    assert lokal["programme"]["bash"]["zustand"] == "nicht startbar: Exit 1"
    assert "Kontroll-Lauf 46744661847, 2026-12-01" in text
    monkeypatch.setattr(rz, "ist", lambda: dict(lokal, konto="nt-autorität\\netzwerkdienst"))
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    assert rz.main(["abgleich", "--weg", "lokal", "--soll", str(datei)]) == 0
    warnungen = [z for z in capsys.readouterr().out.splitlines() if "::warning::" in z]
    assert warnungen == ["::warning::Runner-Zustand: bash: nicht startbar: Exit 1"]


def test_probe_startfehler_timeout_und_version(monkeypatch):
    monkeypatch.setattr(rz.shutil, "which", lambda name: "probe/exe")

    def timeout(argv, **kwargs):
        assert kwargs["timeout"] == 30
        assert kwargs["stdin"] == subprocess.DEVNULL
        raise subprocess.TimeoutExpired(argv, 30)

    monkeypatch.setattr(rz.subprocess, "run", timeout)
    assert rz._programm("git", ("--version",))["zustand"] == "Zeitgrenze 30 s"
    monkeypatch.setattr(rz.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, "git version 2.3.4 private-ausgabe"))
    daten = rz._programm("git", ("--version",))
    assert daten["version"] == "2.3.4" and "private-ausgabe" not in json.dumps(daten)
    monkeypatch.setattr(rz.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, "v24.18.0"))
    assert rz._programm("node", ("--version",))["version"] == "24.18.0"


def test_bootstrap_datei_beide_wege():
    text = (ROOT / "docs/referenz/REFERENZ_Runner-Zustand.md").read_text(encoding="utf-8")
    daten = json.loads(rz.re.findall(r"^```runner-zustand\s*\n(.*?)^```\s*$", text, rz.re.M | rz.re.S)[0])
    assert set(daten) == {"lokal", "github"}
    for weg in daten.values():
        assert set(weg) == {"konto", "konto_sid", "dienstzahl", "programme", "pakete", "schreibsperre", "probe_pfade"}
        assert {"python", "git", "gh", "powershell"} <= weg["programme"].keys()
        assert weg["schreibsperre"] == "aktive Probe im Schritt Umgebung pruefen"


@pytest.mark.parametrize("weg", ["lokal", "github"])
def test_schreibsperre_kein_bootstrap_messfeld(monkeypatch, capsys, stand, weg):
    # Echter Abgleich gegen die Referenz; andere Bootstrap-Warnungen bleiben erlaubt.
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    assert rz.main(["abgleich", "--weg", weg, "--soll",
                    str(ROOT / "docs/referenz/REFERENZ_Runner-Zustand.md")]) == 0
    warnungen = [z for z in capsys.readouterr().out.splitlines() if "::warning::" in z]
    assert not any("schreibsperre" in z for z in warnungen)
    assert rz._vergleichen({"schreibsperre": rz.NACHTRAGEN}, stand) == []


# ---------------------------------------------------------------- Ort-Einstellung (#3544, 2.2-A)

def test_ort_probe_pfad_folgt_system_ort(monkeypatch, tmp_path, capsys):
    """Faengt: der Beobachter probt weiter den festen Werkstatt-Ort."""
    monkeypatch.setenv("KS_SYSTEM_ORT", str(tmp_path))
    monkeypatch.setattr(rz, "_abfrage", lambda argv, **kw: ('"k","S-1-5-20"', "ok")
                        if argv[0] == "whoami" else ("0", "ok"))
    monkeypatch.setattr(rz.shutil, "which", lambda name: None)
    monkeypatch.setattr(rz.importlib.metadata, "version", lambda name: "1")
    assert rz.main(["ist"]) == 0
    daten = json.loads(capsys.readouterr().out)
    assert daten["probe_pfade"] == {str(tmp_path).replace("\\", "/"): "vorhanden"}


def test_ort_abgleich_misst_den_soll_pfad(monkeypatch, tmp_path, capsys, stand):
    """Faengt: ein im Soll benannter Pfad wird nicht mehr gemessen ('fehlt im Ist'), wenn der
    Job-Checkout an einem anderen Ort liegt."""
    soll = dict(stand, probe_pfade={str(tmp_path): "vorhanden"})
    datei = tmp_path / "soll.md"
    datei.write_text("```runner-zustand\n" + json.dumps({"lokal": soll}) + "\n```\n", encoding="utf-8")
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    assert rz.main(["abgleich", "--weg", "lokal", "--soll", str(datei)]) == 0
    assert "::warning::" not in capsys.readouterr().out
