"""Offline-Vertrag der Sensor-Einrichtung (OhmGraphite): Skript, Vorlage, Ansicht."""

import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1] / "tools" / "monitoring"
SKRIPT = ROOT / "sensoren" / "einrichten.ps1"
NUR_WINDOWS = pytest.mark.skipif(sys.platform != "win32", reason="braucht Windows PowerShell")
ANSICHT = ROOT / "grafana/dashboards/ks_waerme_und_leistung.json"


def powershell(*argumente, env=None):
    return subprocess.run(
        [shutil.which("powershell"), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", *argumente],
        check=False, capture_output=True, text=True, errors="replace", env=env,
    )


@NUR_WINDOWS
def test_t6043_1_falsche_pruefsumme_bricht_ab(tmp_path):
    """Faengt: ein fremdes Paket wird ausgepackt."""
    paket = tmp_path / "fremd.zip"
    with zipfile.ZipFile(paket, "w") as archiv:
        archiv.writestr("OhmGraphite.exe", "kein Programm")
    programme = tmp_path / "programme"
    programme.mkdir()
    env = {k: v for k, v in os.environ.items() if k.lower() not in ("programfiles", "psmodulepath")}
    env["ProgramFiles"] = str(programme)
    # Wie aus PowerShell 7 heraus gestartet: kein Modulordner von Windows PowerShell im Pfad,
    # dafuer ein gleichnamiges Modul nur fuer PowerShell 7, das Get-FileHash verdeckt.
    modul = tmp_path / "module" / "Microsoft.PowerShell.Utility"
    modul.mkdir(parents=True)
    (modul / "Microsoft.PowerShell.Utility.psd1").write_text(
        "@{ ModuleVersion='7.0.0.0'; PowerShellVersion='7.0'; "
        "CompatiblePSEditions=@('Core'); CmdletsToExport=@('Get-FileHash') }",
        encoding="ascii",
    )
    env["PSModulePath"] = str(modul.parent)
    lauf = powershell("-File", str(SKRIPT), "-Paket", str(paket), env=env)
    assert lauf.returncode != 0
    assert "Pruefsumme" in lauf.stdout + lauf.stderr
    assert list(programme.iterdir()) == []


def konfig_text(lausch_name, adresse):
    befehl = (
        f". '{SKRIPT}'; "
        f"Get-KonfigText -LauschName '{lausch_name}' -SammelstellenAdresse '{adresse}'"
    )
    return powershell("-Command", befehl)


@NUR_WINDOWS
def test_t6043_2_lauschname_braucht_sammelstelle():
    """Faengt: offener Port ohne Absender-Grenze."""
    ohne = konfig_text("rechner-zwei", "")
    assert ohne.returncode != 0
    assert "SammelstellenAdresse" in ohne.stderr
    assert "prometheus_port" not in ohne.stdout

    # Umgekehrt: Sammelstelle ohne LauschName ergaebe eine von aussen unerreichbare Quelle.
    umgekehrt = konfig_text("localhost", "192.0.2.10")
    assert umgekehrt.returncode != 0
    assert "LauschName" in umgekehrt.stderr
    assert "prometheus_port" not in umgekehrt.stdout

    # "Any" wuerde die Firewall-Regel fuer jeden Absender oeffnen.
    jeder = konfig_text("rechner-zwei", "Any")
    assert jeder.returncode != 0
    assert "SammelstellenAdresse" in jeder.stderr
    assert "prometheus_port" not in jeder.stdout

    for lausch_name, adresse in (("rechner-zwei", "192.0.2.10"), ("localhost", "")):
        lauf = konfig_text(lausch_name, adresse)
        assert lauf.returncode == 0, lauf.stderr
        for zeile in (
            'key="type" value="prometheus"',
            f'key="prometheus_host" value="{lausch_name}"',
            'key="prometheus_port" value="4445"',
            'key="/storage/enabled" value="false"',
            'key="/network/enabled" value="false"',
        ):
            assert zeile in lauf.stdout


def entfernen_mit_attrappen(ordner, dienst_pfad):
    """Ruft Remove-DienstUndRegel ohne Rechte auf; alle Dienst- und Firewall-Befehle sind Attrappen."""
    befehl = (
        f". '{SKRIPT}'; "
        "function Get-Service { if (-not $global:weg) { 'dienst' } }; "
        f"function Get-CimInstance {{ [pscustomobject]@{{ PathName = '\"{dienst_pfad}\" -servicename x' }} }}; "
        "function sc.exe { \"LOESCH sc.exe $args\"; $global:weg = $true }; "
        "function Get-NetFirewallRule { [pscustomobject]@{ Group = 'KS-Sensoren' } }; "
        "function Remove-NetFirewallRule { [Console]::WriteLine('LOESCH firewall') }; "
        f"try {{ Remove-DienstUndRegel -Ordner '{ordner}' }} catch {{ \"ABBRUCH $($_.Exception.Message)\" }}"
    )
    lauf = powershell("-Command", befehl)
    assert lauf.returncode == 0, lauf.stderr
    return lauf.stdout


@NUR_WINDOWS
def test_t6043_7_fremder_dienst_bleibt(tmp_path):
    """Faengt: -Entfernen loescht einen Dienst, den das Skript nie angelegt hat."""
    ordner = tmp_path / "KS-Sensoren"
    fremd = entfernen_mit_attrappen(ordner, tmp_path / "fremd" / "OhmGraphite.exe")
    assert "bleibt unberuehrt" in fremd
    assert "LOESCH sc.exe" not in fremd
    assert "LOESCH firewall" in fremd

    eigen = entfernen_mit_attrappen(ordner, ordner / "OhmGraphite.exe")
    assert "ABBRUCH" not in eigen
    assert "LOESCH sc.exe delete" in eigen
    assert "LOESCH firewall" in eigen


def test_t6043_4_vorlage_sensor_jobs():
    """Faengt: ein Job fehlt oder zeigt auf den falschen Port."""
    prom = yaml.safe_load((ROOT / "prometheus/prometheus.yml.vorlage").read_text(encoding="utf-8"))
    jobs = {job["job_name"]: job for job in prom["scrape_configs"]}
    assert list(jobs) == ["prometheus", "otelcol", "windows", "windows_mini", "sensoren", "sensoren_mini"]
    assert prom["rule_files"] == ["@@KS_REPO@@/tools/monitoring/prometheus/ks_gruppen.rules.yml"]
    zweiter = jobs["windows_mini"]["static_configs"][0]["targets"][0].split(":")[0]
    assert jobs["sensoren"]["static_configs"][0]["targets"] == ["localhost:4445"]
    assert jobs["sensoren_mini"]["static_configs"][0]["targets"] == [f"{zweiter}:4445"]
    for name in ("sensoren", "sensoren_mini"):
        assert jobs[name]["metric_relabel_configs"] == [{
            "source_labels": ["__name__"],
            "regex": "ohm_.*|process_cpu_seconds_total|process_working_set_bytes",
            "action": "keep",
        }]


def test_t6043_6_selbstpruefung_und_ansicht_gleiche_fuehler(tmp_path):
    """Faengt: Selbstpruefung meldet Erfolg, die Ansicht bleibt leer (andere Fuehler-Namen)."""
    namen = {"Core (Tctl/Tdie)", "Core (Tctl)", "Core (Tdie)", "CPU Package"}

    def fehlende(name):
        messwerte = tmp_path / "metrics.txt"
        messwerte.write_text(
            f'ohm_cpu_celsius{{hardware="CPU",sensor="{name}",hw_instance="0"}} 41\n'
            'ohm_cpu_watts{hardware="CPU",sensor="Package",hw_instance="0"} 30\n',
            encoding="ascii",
        )
        lauf = powershell("-Command", f". '{SKRIPT}'; Get-FehlendeWerte -Text (Get-Content -Raw '{messwerte}')")
        assert lauf.returncode == 0, lauf.stderr
        return lauf.stdout.split()

    if sys.platform == "win32":
        assert fehlende("CCD1 (Tdie)") == ["CPU-Temperatur"]
        for name in sorted(namen):
            assert fehlende(name) == [], name

    ansicht = json.loads(ANSICHT.read_text(encoding="utf-8"))
    ausdruecke = [t["expr"] for p in ansicht["panels"] for t in p.get("targets", []) if "ohm_cpu_celsius" in t["expr"]]
    assert len(ausdruecke) == 2
    for ausdruck in ausdruecke:
        assert ausdruck.startswith("max by (job, instance) ("), ausdruck
        auswahl = re.search(r'sensor=~"([^"]*)"', ausdruck).group(1)
        assert set(auswahl.replace("\\", "").split("|")) == namen


def test_t6043_5_ansicht_cpu_nur_groesser_null():
    """Faengt: eine 0 ohne Rechte erscheint als Messwert."""
    ansicht = json.loads(ANSICHT.read_text(encoding="utf-8"))
    assert ansicht["uid"] == "ks-waerme-leistung"
    assert all(p["datasource"]["uid"] == "ks-prometheus" for p in ansicht["panels"] if p["type"] != "row")
    ausdruecke = [t["expr"] for p in ansicht["panels"] for t in p.get("targets", [])]
    cpu = [a for a in ausdruecke if "ohm_cpu_" in a]
    assert all(a.endswith("> 0") for a in cpu), cpu
    for job in ("sensoren", "sensoren_mini"):
        for einheit in ("celsius", "watts"):
            assert any(f"ohm_cpu_{einheit}{{" in a and f'job="{job}"' in a for a in cpu), (job, einheit)
