"""Tests fuer scripts/temp_aufraeumen.ps1 + scripts/temp_aufraeumen_lib.ps1 (Ticket #3516, E1): Wegwerf-Baum in tmp_path,
nie das echte %TEMP%.

Die Bibliothek wird von einem Treiber-Skript (vom Test in tmp_path geschrieben) per Dot-Sourcing geladen. Zustandswechsel
zwischen den Funktionsaufrufen (Zeitstempel, Junction, ACL) macht der Test selbst, waehrend der Treiber wartet; das
Produktiv-Skript enthaelt keine Test-Eingriffe. Die Zugriffszeit-Erkennung (Get-ZugriffszeitWert) ersetzt der Treiber.
"""
import os
import re
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest

from start_hilfe import verborgen_kwargs

SKRIPT = Path(__file__).resolve().parent.parent / "scripts" / "temp_aufraeumen.ps1"
LIB = SKRIPT.with_name("temp_aufraeumen_lib.ps1")
PS = shutil.which("pwsh") or shutil.which("powershell")

pytestmark = [
    pytest.mark.skipif(sys.platform != "win32" or PS is None, reason="PowerShell unter Windows noetig"),
    pytest.mark.schwer(
        warum_nicht_leichter="prueft das echte PowerShell-Skript als Kindprozess (Dateisystem, Junction, Prozessliste)",
        zustaendig="#3516 E1"),
]

# Je Testlauf eigene UUIDs: Prozesse anderer Tests/Laeufe (auch parallel) tragen sonst dieselbe UUID in der Kommandozeile
# und schuetzen fremde Einheiten (Ursache des Wackelns, Audit-Einwand 20).
U1, U2, U3, U4, U5 = (str(uuid.uuid4()) for _ in range(5))
TAG = 86400
PYT = "pytest-of-" + os.environ.get("USERNAME", "x")   # Bibliotheks-Vorgabe: pytest-of-$env:USERNAME

TREIBER = r"""
param([string]$Temp, [string]$Log, [string]$VerlaufMuster, [int]$Atime, [string]$Pause, [int]$ProzMax, [string]$Schalter, [switch]$Ausfuehren, [double]$VerlaufMax = 0.5)
$ErrorActionPreference = 'Stop'
. '@@LIB@@'
# Zugriffszeit-Erkennung ersetzt der Test (eigene Funktion der Bibliothek, kein Parameter im Produktiv-Skript)
function Get-ZugriffszeitWert { if ($Atime -lt 0) { return $null }; return $Atime }
if ($Schalter) {
  # Test-Eingriff: Attribut der Temp-Wurzel kippt auf ReparsePoint, sobald die Schalter-Datei existiert; Test-Wurzel (Einheiten-Pruefung) bleibt 'ok'
  $script:SchalterPfad = $Schalter
  function Test-Wurzel { return $true }
  function GA([string]$p) {
    if ((Test-Path -LiteralPath "$script:SchalterPfad") -and ($p -ieq $script:tempRoot)) { return [IO.FileAttributes]::Directory -bor [IO.FileAttributes]::ReparsePoint }
    try { return [IO.File]::GetAttributes($p) } catch { return $null }
  }
}
$zusatz = @{}
if ((Get-Command Initialize-TempAufraeumen).Parameters.ContainsKey('VerlaufMaxAlterSek')) { $zusatz.VerlaufMaxAlterSek = $VerlaufMax }
Initialize-TempAufraeumen -Ausfuehren:$Ausfuehren -TempRoot $Temp -VerlaufWurzeln @($VerlaufMuster) -Protokoll $Log -ProzessMaxAlterSek $ProzMax @zusatz
Invoke-Sammeln
Write-Probe
if (-not $Ausfuehren) { Log 'Probe fertig, nichts geloescht.'; exit 0 }
Start-Loeschphase
if ($Pause) {
  Set-Content -LiteralPath "$Pause.bereit" -Value 'x'
  while (-not (Test-Path -LiteralPath "$Pause.weiter")) { Start-Sleep -Milliseconds 100 }
}
Invoke-Loeschphase
exit 0
"""


def _zeit(pfad, tage):
    t = time.time() - tage * TAG
    os.utime(pfad, (t, t))


def _datei(pfad, tage_w=10, tage_a=None, inhalt="x"):
    pfad = Path(pfad)
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text(inhalt)
    t_w = time.time() - tage_w * TAG
    t_a = time.time() - (tage_w if tage_a is None else tage_a) * TAG
    os.utime(pfad, (t_a, t_w))
    return pfad


def _altern_ordner(wurzel, tage=10):
    """Alle Ordner unter (und inkl.) wurzel auf alt setzen, tiefste zuerst (Dateien setzen die Aufrufer selbst)."""
    ordner = [p for p in Path(wurzel).rglob("*") if p.is_dir() and not p.is_symlink()] + [Path(wurzel)]
    for p in sorted(ordner, key=lambda q: len(str(q)), reverse=True):
        _zeit(p, tage)


def _pwsh_argv():
    argv = [PS, "-NoProfile", "-NonInteractive"]
    if Path(PS).name.lower().startswith("powershell"):
        argv += ["-ExecutionPolicy", "Bypass"]
    return argv


def _lauf(tmp, ausfuehren, atime=2, verlauf=None, temp=None, tausch=None, proz_max=60, schalter=None, verlauf_max=0.5):
    """Treiber-Lauf: laedt die Bibliothek per Dot-Sourcing; mit tausch() haelt er nach Start-Loeschphase an, der Test
    veraendert den Zustand selbst (Zeitstempel, Junction, ACL) und gibt ihn frei. Rueckgabe (Ergebnis, Protokolltext)."""
    treiber = tmp / "treiber.ps1"
    treiber.write_text(TREIBER.replace("@@LIB@@", str(LIB)), encoding="utf-8")
    log = tmp / "logs" / "temp_aufraeumen.log"
    pause = tmp / "pause"
    argv = _pwsh_argv() + ["-File", str(treiber), "-Temp", str(temp or tmp / "Temp"), "-Log", str(log),
                           "-VerlaufMuster", str(verlauf or (tmp / "verlauf" / "*")), "-Atime", str(atime),
                           "-ProzMax", str(proz_max), "-VerlaufMax", str(verlauf_max)]
    if schalter:
        argv += ["-Schalter", str(schalter)]
    if tausch:
        argv += ["-Pause", str(pause)]
    if ausfuehren:
        argv.append("-Ausfuehren")
    kind = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace",
                            **verborgen_kwargs())
    try:
        if tausch:
            ende = time.time() + 60
            while time.time() < ende and kind.poll() is None and not Path(f"{pause}.bereit").exists():
                time.sleep(0.1)
            assert Path(f"{pause}.bereit").exists(), "Treiber wurde nicht bereit"
            try:
                tausch()
            finally:
                Path(f"{pause}.weiter").write_text("x")
        out, _ = kind.communicate(timeout=300)
    finally:
        if kind.poll() is None:
            kind.kill()
    text = log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""
    return SimpleNamespace(returncode=kind.returncode, stdout=out, stderr=""), text


@pytest.fixture
def baum(tmp_path):
    temp = tmp_path / "Temp"
    # claude\<hash>\<uuid>
    for u in (U1, U2, U3, U4):
        _datei(temp / "claude" / "aaaa" / u / "scratch" / "a.txt")
        _datei(temp / "claude" / "aaaa" / u / "b.txt")
    _datei(temp / "claude" / "aaaa" / U5 / "alt.txt")
    _datei(temp / "claude" / "aaaa" / U5 / "jung.txt", tage_w=1)   # juengste Datei < 7 Tage: Einheit bleibt
    for u in (U1, U2, U3, U4, U5):
        _altern_ordner(temp / "claude" / "aaaa" / u)
    # Verlauf: U2 frisch (bleibt), U3 alt (7-Tage-Regel allein)
    _datei(tmp_path / "verlauf" / "proj" / f"{U2}.jsonl", tage_w=1)
    _datei(tmp_path / "verlauf" / "proj" / f"{U3}.jsonl", tage_w=10)
    # opencode
    _datei(temp / "opencode" / "alt.txt", tage_w=10)
    _datei(temp / "opencode" / "sub" / "alt2.txt", tage_w=10)
    _datei(temp / "opencode" / "gelesen.txt", tage_w=10, tage_a=0)   # alt geschrieben, jung gelesen
    _datei(temp / "opencode" / "jung.txt", tage_w=1)
    _altern_ordner(temp / "opencode" / "sub")
    # Temp-Rest
    _datei(temp / "rest_alt" / "f.txt")
    _altern_ordner(temp / "rest_alt")
    _datei(temp / "rest_jung" / "f.txt", tage_w=1)
    _datei(temp / "alt_datei.txt")
    _datei(temp / "jung_datei.txt", tage_w=1)
    # pytest (feste Wurzel pytest-of-<Benutzer>)
    _datei(temp / PYT / "pytest-1" / "x.txt")
    _altern_ordner(temp / PYT / "pytest-1")
    _datei(temp / PYT / "pytest-9" / "x.txt", tage_w=1)
    return tmp_path


def _bleibt(tmp):
    t = tmp / "Temp"
    return [t / "claude" / "aaaa" / U2, t / "claude" / "aaaa" / U4, t / "claude" / "aaaa" / U5,
            t / "opencode" / "gelesen.txt", t / "opencode" / "jung.txt", t / "rest_jung", t / "jung_datei.txt",
            t / PYT / "pytest-9"]


def _geht(tmp):
    t = tmp / "Temp"
    return [t / "claude" / "aaaa" / U1, t / "claude" / "aaaa" / U3, t / "opencode" / "alt.txt",
            t / "opencode" / "sub" / "alt2.txt", t / "rest_alt", t / "alt_datei.txt", t / PYT / "pytest-1"]


def _prozess_mit_uuid(uuid_text):
    return subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)", uuid_text], **verborgen_kwargs())


def _beenden(p):
    p.kill()
    p.wait(timeout=30)   # erst weiter, wenn der Prozess aus der Prozessliste verschwunden ist


def _junction(link, ziel):
    r = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(ziel)], capture_output=True, text=True,
                       errors="replace", **verborgen_kwargs())
    if r.returncode != 0:
        pytest.skip("Junction nicht anlegbar: " + r.stdout + r.stderr)


def test_probe_loescht_nichts_und_zaehlt(baum):
    p = _prozess_mit_uuid(U4)
    try:
        time.sleep(1.0)
        r, log = _lauf(baum, ausfuehren=False)
    finally:
        _beenden(p)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "Probe fertig, nichts geloescht" in log
    for pfad in _bleibt(baum) + _geht(baum):
        assert pfad.exists(), pfad
    assert "Probe E1a-Temp-claude: Einheiten=2 " in log          # U1, U3
    assert "Schutz-Verlauf=1" in log and "Schutz-Prozess=1" in log   # U2 / U4
    assert "Stichprobe Verlauf-Zuordnung" in log


def test_ausfuehren_loescht_nur_das_erlaubte(baum):
    p = _prozess_mit_uuid(U4)
    try:
        time.sleep(1.0)
        r, log = _lauf(baum, ausfuehren=True)
    finally:
        _beenden(p)
    assert r.returncode == 0, r.stdout + r.stderr
    for pfad in _geht(baum):
        assert not pfad.exists(), pfad
    for pfad in _bleibt(baum):
        assert pfad.exists(), pfad
    assert "ECHT E1a-Temp-claude" in log and "Laufwerk frei nachher" in log


def test_zugriffszeit_inaktiv_loescht_in_opencode_nichts(baum):
    r, log = _lauf(baum, ausfuehren=True, atime=1)
    assert r.returncode == 0, r.stdout + r.stderr
    t = baum / "Temp"
    assert (t / "opencode" / "alt.txt").exists() and (t / "opencode" / "sub" / "alt2.txt").exists()
    assert "NICHT aktiv" in log
    assert not (t / "rest_alt").exists()          # andere Wurzeln laufen weiter


def test_zugriffszeit_unlesbar_loescht_in_opencode_nichts(baum):
    r, log = _lauf(baum, ausfuehren=True, atime=-1)   # die ersetzte Funktion liefert $null
    assert r.returncode == 0, r.stdout + r.stderr
    assert (baum / "Temp" / "opencode" / "alt.txt").exists()
    assert "nicht lesbar -> NICHT aktiv" in log


def test_inaktive_zugriffszeit_eigener_zaehler_kein_schutz_fehler(baum):
    """Rueckverfolgung: Audit-Einwand 15 | Runde 5 | eigener Zaehler uebersprungen_zugriffszeit_inaktiv."""
    r, log = _lauf(baum, ausfuehren=False, atime=1)
    assert r.returncode == 0, r.stdout + r.stderr
    zeile = next(z for z in log.splitlines() if "Probe E1b-Temp-opencode" in z)
    assert "Schutz-Fehler=0" in zeile
    assert "uebersprungen_zugriffszeit_inaktiv=4" in zeile   # alt.txt, sub\alt2.txt, gelesen.txt, jung.txt


def test_opencode_leere_alte_ordner_bleiben_bei_inaktiver_zugriffszeit(baum):
    """Rueckverfolgung: Audit-Einwand 3 | Auftrag, Bauen Punkt 1 | "Zugriffszeit inaktiv/unlesbar -> nichts loeschen"."""
    leer = baum / "Temp" / "opencode" / "leer"
    leer.mkdir()
    _altern_ordner(leer)
    r, log = _lauf(baum, ausfuehren=True, atime=3)
    assert r.returncode == 0, r.stdout + r.stderr
    assert leer.exists()
    assert (baum / "Temp" / "opencode" / "sub").exists()


def test_reparse_punkt_wird_nicht_verfolgt(baum):
    extern = baum / "extern"
    _datei(extern / "keep.txt", tage_w=10)
    einheit = baum / "Temp" / "rest_link"
    _datei(einheit / "alt.txt")
    _junction(einheit / "link", extern)
    _altern_ordner(einheit)
    res, log = _lauf(baum, ausfuehren=True)
    assert res.returncode == 0, res.stdout + res.stderr
    assert (extern / "keep.txt").exists()
    assert not (einheit / "alt.txt").exists()


def test_junction_als_wurzel_claude_wird_nicht_verfolgt(tmp_path):
    """Rueckverfolgung: Audit-Einwand 1 | Auftrag, Bauen Punkt 1 | "Reparse-Punkte nie folgen/loeschen"."""
    temp = tmp_path / "Temp"
    temp.mkdir()
    extern = tmp_path / "extern"
    _datei(extern / "aaaa" / U1 / "keep.txt", tage_w=10)
    _altern_ordner(extern / "aaaa" / U1)
    _junction(temp / "claude", extern)
    res, log = _lauf(tmp_path, ausfuehren=True)
    assert res.returncode == 0, res.stdout + res.stderr
    assert (extern / "aaaa" / U1 / "keep.txt").exists()
    assert (extern / "aaaa" / U1).exists()


def test_einheit_nach_dem_sammeln_aufgeweckt_bleibt(baum):
    """Rueckverfolgung: Audit-Einwand 2/13 | Auftrag, Bauen Punkt 1 | "7-Tage-Regel an der juengsten Datei der Einheit"."""
    ziel = baum / "Temp" / "rest_alt" / "f.txt"
    r, log = _lauf(baum, ausfuehren=True, tausch=lambda: os.utime(ziel, None))   # der Test weckt die Einheit selbst
    assert r.returncode == 0, r.stdout + r.stderr
    assert ziel.exists() and ziel.parent.exists()
    assert not (baum / "Temp" / "alt_datei.txt").exists()


def test_temp_wurzel_als_junction_bricht_ab(tmp_path):
    """Rueckverfolgung: Audit-Einwand 7 | Auftrag, Bauen Punkt 1 | "Reparse-Punkte nie folgen/loeschen"."""
    extern = tmp_path / "extern"
    _datei(extern / "keep.txt", tage_w=10)
    _datei(extern / "claude" / "aaaa" / U1 / "keep2.txt", tage_w=10)
    link = tmp_path / "TempLink"
    _junction(link, extern)
    res, _log = _lauf(tmp_path, ausfuehren=True, temp=link)
    assert res.returncode != 0
    assert "Reparse" in (res.stdout + res.stderr)
    assert (extern / "keep.txt").exists() and (extern / "claude" / "aaaa" / U1 / "keep2.txt").exists()


def test_eltern_teil_der_temp_wurzel_als_junction_bricht_ab(tmp_path):
    """Rueckverfolgung: Audit-Einwand 7 | Auftrag, Bauen Punkt 1 | "Reparse-Punkte nie folgen/loeschen"."""
    extern = tmp_path / "extern"
    _datei(extern / "Temp" / "alt.txt", tage_w=10)
    link = tmp_path / "ElternLink"
    _junction(link, extern)
    res, _log = _lauf(tmp_path, ausfuehren=True, temp=link / "Temp")
    assert res.returncode != 0
    assert (extern / "Temp" / "alt.txt").exists()


def test_verlauf_nach_dem_sammeln_angefasst_bleibt(baum):
    """Rueckverfolgung: Audit-Einwand 8 | Auftrag, Bauen Punkt 1 | "Sitzungsschutz ... Verlauf in 7 Tagen geaendert"."""
    verlauf = baum / "verlauf" / "proj" / f"{U3}.jsonl"   # U3: Verlauf alt, Einheit wird gesammelt
    r, log = _lauf(baum, ausfuehren=True, tausch=lambda: os.utime(verlauf, None))
    assert r.returncode == 0, r.stdout + r.stderr
    assert (baum / "Temp" / "claude" / "aaaa" / U3).exists()
    assert not (baum / "Temp" / "claude" / "aaaa" / U1).exists()
    assert "Restfenster" in log


def test_prozess_nach_dem_schutz_update_gestartet_bleibt(baum):
    """Rueckverfolgung: Audit-Einwand 8 | Auftrag, Bauen Punkt 1 | "Prozess mit UUID in der Kommandozeile -> bleibt"."""
    proz = []

    def tausch():
        proz.append(_prozess_mit_uuid(U1))   # nach dem Schutz-Update gestartet: nur die Neu-Pruefung je Einheit sieht ihn
        time.sleep(2.5)                      # Schnappschuss aelter als ProzessMaxAlterSek (1 s): wird neu geholt

    try:
        r, log = _lauf(baum, ausfuehren=True, tausch=tausch, proz_max=1)
    finally:
        for p in proz:
            _beenden(p)
    assert r.returncode == 0, r.stdout + r.stderr
    assert (baum / "Temp" / "claude" / "aaaa" / U1).exists()


def test_opencode_ordner_nach_dem_sammeln_zur_junction_ziel_bleibt(baum):
    """Rueckverfolgung: Audit-Einwand 9/11 | Auftrag, Bauen Punkt 1 | "Reparse-Punkte nie folgen/loeschen"."""
    extern = baum / "extern"
    _datei(extern / "alt2.txt", tage_w=10)
    sub = baum / "Temp" / "opencode" / "sub"

    def tausch():
        shutil.rmtree(sub)
        _junction(sub, extern)

    r, log = _lauf(baum, ausfuehren=True, tausch=tausch)
    assert r.returncode == 0, r.stdout + r.stderr
    assert (extern / "alt2.txt").exists()
    assert not (baum / "Temp" / "opencode" / "alt.txt").exists()   # echte alte Datei ohne Junction geht weiter


def test_einheit_nach_dem_sammeln_zur_junction_ziel_und_link_bleiben(baum):
    """Rueckverfolgung: Audit-Einwand 14 | Runde 5 | Ordner-Loeschaufruf je Einheit geht durch Test-Physisch."""
    extern = baum / "extern"
    _datei(extern / "keep.txt", tage_w=10)
    einheit = baum / "Temp" / "rest_alt"

    def tausch():
        shutil.rmtree(einheit)
        _junction(einheit, extern)

    r, log = _lauf(baum, ausfuehren=True, tausch=tausch)
    assert r.returncode == 0, r.stdout + r.stderr
    assert (extern / "keep.txt").exists()
    assert einheit.exists()   # der Junction-Ordner selbst wird nicht geloescht


def test_temp_wurzel_nach_dem_sammeln_zur_junction_nichts_geloescht(baum):
    """Rueckverfolgung: Audit-Einwand 12 | Auftrag, Bauen Punkt 1 | "Reparse-Punkte nie folgen/loeschen"."""
    extern = baum / "extern"
    _datei(extern / "claude" / "aaaa" / U1 / "keep.txt", tage_w=10)
    _datei(extern / "alt_datei.txt", tage_w=10)
    _datei(extern / "opencode" / "alt.txt", tage_w=10)
    echt = baum / "Temp_echt"

    def tausch():
        os.rename(baum / "Temp", echt)
        _junction(baum / "Temp", extern)

    r, log = _lauf(baum, ausfuehren=True, tausch=tausch)
    assert r.returncode == 0, r.stdout + r.stderr
    assert (extern / "claude" / "aaaa" / U1 / "keep.txt").exists()
    assert (extern / "alt_datei.txt").exists() and (extern / "opencode" / "alt.txt").exists()
    assert (echt / "alt_datei.txt").exists() and (echt / "claude" / "aaaa" / U1).exists()   # auch das echte Ziel unberuehrt


@pytest.mark.nur_lokal("ACL-Sperre greift nur ohne Admin-Recht des Kontos")
def test_unlesbare_verlaufsdatei_einheit_bleibt(baum):
    """Rueckverfolgung: Audit-Einwand 10 | Auftrag, Bauen Punkt 1 | "Abfrage nicht moeglich -> nicht loeschen"."""
    verlaufdir = baum / "verlauf" / "proj"
    user = os.environ.get("USERNAME", "")

    wirksam = {}

    def sperren():
        subprocess.run(["icacls", str(verlaufdir), "/deny", f"{user}:(RD)"], capture_output=True, **verborgen_kwargs())
        try:
            os.listdir(verlaufdir)
            wirksam["ja"] = False   # Konto mit Sicherungs-/Admin-Recht: die Sperre greift nicht
        except PermissionError:
            wirksam["ja"] = True

    try:
        # Ordner wird innerhalb des Abstands gesperrt: Neuaufbau vor jeder Einheit erzwingen.
        r, log = _lauf(baum, ausfuehren=True, tausch=sperren, verlauf_max=0)
    finally:   # Ruecknahme der Sperre im Test
        subprocess.run(["icacls", str(verlaufdir), "/remove:d", user], capture_output=True, **verborgen_kwargs())
    assert wirksam.get("ja", False), "ACL-Sperre wirkt fuer dieses Konto nicht - Test nur lokal ohne Admin-Recht"
    assert r.returncode == 0, r.stdout + r.stderr
    t = baum / "Temp" / "claude" / "aaaa"
    assert (t / U1).exists() and (t / U3).exists()   # Verlauf nicht mehr pruefbar -> fail-closed


def test_produktiv_skripte_ohne_test_eingriffe():
    """Rueckverfolgung: Audit-Einwand 13 | Runde 5 | keine Test-Parameter, kein icacls, kein -ZugriffszeitWert."""
    for pfad in (SKRIPT, LIB):
        text = pfad.read_text(encoding="utf-8")
        assert not re.search(r"\$Test[A-Z]|-Test[A-Z]", text), pfad
        assert "icacls" not in text.lower(), pfad
        assert "ZugriffszeitWert" not in text.replace("Get-ZugriffszeitWert", ""), pfad
    assert "function " not in SKRIPT.read_text(encoding="utf-8")   # Hauptskript ruft nur auf


def test_hauptskript_probe_ruft_bibliothek(baum):
    """Das echte Hauptskript (Dot-Sourcing der Bibliothek) laeuft als Probe gegen den Wegwerf-Baum."""
    log = baum / "logs" / "haupt.log"
    argv = _pwsh_argv() + ["-File", str(SKRIPT), "-TempRoot", str(baum / "Temp"), "-Protokoll", str(log),
                           "-VerlaufWurzeln", str(baum / "verlauf" / "*")]
    r = subprocess.run(argv, capture_output=True, text=True, timeout=300, **verborgen_kwargs())
    assert r.returncode == 0, r.stdout + r.stderr
    assert "Probe fertig, nichts geloescht" in log.read_text(encoding="utf-8", errors="replace")
    for pfad in _geht(baum):
        assert pfad.exists(), pfad


def test_verbotene_wurzel_bricht_ab(tmp_path):
    verboten = Path(os.path.expanduser("~")) / ".claude" / "projects" / "ks_test_nicht_vorhanden"  # benutzerpfad-ok: geprüft wird gerade die Sperre echter Verlaufs-Wurzeln; der Ordner wird nie angelegt
    assert not verboten.exists()
    r, _log = _lauf(tmp_path, ausfuehren=True, temp=verboten)
    assert r.returncode != 0
    assert "verbotene Wurzel" in (r.stdout + r.stderr)
    assert not verboten.exists()


def test_hauptskript_ohne_protokoll_legt_vorgabe_log_an(baum):
    """Rueckverfolgung: Audit-Einwand 16 | Runde 6 | Vorgabe -Protokoll = <USERPROFILE>/logs/temp_aufraeumen.log (kein TAB)."""
    profil = baum / "profil"
    profil.mkdir()
    env = dict(os.environ, USERPROFILE=str(profil), APPDATA=str(baum / "appdata"))
    argv = _pwsh_argv() + ["-File", str(SKRIPT), "-TempRoot", str(baum / "Temp"),
                           "-VerlaufWurzeln", str(baum / "verlauf" / "*")]
    r = subprocess.run(argv, capture_output=True, text=True, errors="replace", timeout=300, env=env, **verborgen_kwargs())
    assert r.returncode == 0, r.stdout + r.stderr
    log = profil / "logs" / "temp_aufraeumen.log"
    assert log.exists(), r.stdout
    assert "Probe fertig, nichts geloescht" in log.read_text(encoding="utf-8", errors="replace")
    assert "	" not in SKRIPT.read_text(encoding="utf-8")


def test_wurzel_attribut_waehrend_der_einheit_umgeschaltet_nichts_geloescht(baum):
    """Rueckverfolgung: Audit-Einwand 17 | Runde 6 | Test-Physisch liest Attribute der Temp-Wurzel bei jedem Aufruf frisch."""
    schalter = baum / "wurzel_kippt"

    def kippen():
        schalter.write_text("x")

    r, log = _lauf(baum, ausfuehren=True, tausch=kippen, schalter=schalter)
    assert r.returncode == 0, r.stdout + r.stderr
    for pfad in _geht(baum):
        assert pfad.exists(), pfad


def test_normaler_lauf_zaehlt_keinen_reparse_uebersprung(baum):
    """Rueckverfolgung: Audit-Einwand 18 | Runde 7 | fehlender Pfad (Einzeldatei nach dem Loeschen) ist kein Reparse."""
    r, log = _lauf(baum, ausfuehren=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert not (baum / "Temp" / "alt_datei.txt").exists()
    assert "Reparse-Pfad(uebersprungen)=0" in log
    assert "fehlgeschlagen gesamt=0" in log


def test_gesperrter_ordner_zaehlt_fehlgeschlagen_mit_protokollzeile(baum):
    """Rueckverfolgung: Audit-Einwand 19 | Runde 7 | Rueckgabe von DelDir/DelFile wird ausgewertet."""
    ordner = baum / "Temp" / "rest_alt"
    halter = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"], cwd=ordner, **verborgen_kwargs())
    try:
        time.sleep(1.0)
        r, log = _lauf(baum, ausfuehren=True)
    finally:
        _beenden(halter)
    assert r.returncode == 0, r.stdout + r.stderr
    assert not (ordner / "f.txt").exists()   # Datei war frei, nur der Ordner ist durch den Prozess gehalten
    assert "fehlgeschlagen gesamt=1" in log
    zeilen = [z for z in log.splitlines() if "FEHLGESCHLAGEN" in z]
    assert len(zeilen) == 1 and str(ordner) in zeilen[0], zeilen
    assert "Reparse-Pfad(uebersprungen)=0" in log


# B14: echte Bibliothek, ausschliesslich Wegwerf-Baum. V1: PowerShell ist die
# Systemgrenze; V6: begrenzter Lauf genau dieser zwei Testdateien laut Auftrag.
def _schutz_baum(tmp):
    for u in (U1, U2, U3):
        _datei(tmp / "Temp" / "claude" / "p" / u / "alt.txt")
        _altern_ordner(tmp / "Temp" / "claude" / "p" / u)
    _datei(tmp / "verlauf" / "p" / f"{U1}.jsonl")
    return tmp / "Temp" / "claude" / "p"


def _ps(p):
    return "'" + str(p).replace("'", "''") + "'"


def _schutz_lauf(tmp, *, nach="", vor="", abstand=0.25, wurzeln=None, setup=""):
    """Zwei echte Haltestellen im Test-Treiber: vor und nach Start-Loeschphase.

    Auf altem Stand neuen Parameter nicht binden: RED soll den Schutzfehler,
    nicht einen unbekannten Parameter zeigen. Kein Produktiv-Fallback.
    """
    log = tmp / "schutz.log"
    skript = tmp / "schutz.ps1"
    roots = wurzeln or [tmp / "verlauf" / "*"]
    skript.write_text("\n".join([
        "$ErrorActionPreference = 'Stop'", f". {_ps(LIB)}", setup,
        "$cfg = @{ Ausfuehren = $true; TempRoot = " + _ps(tmp / "Temp")
        + "; Protokoll = " + _ps(log) + "; VerlaufWurzeln = @(" + ",".join(map(_ps, roots)) + ") }",
        ("if ((Get-Command Initialize-TempAufraeumen).Parameters.ContainsKey('VerlaufMaxAlterSek')) { $cfg.VerlaufMaxAlterSek = "
         + str(abstand) + " }") if abstand is not None else "",
        "Initialize-TempAufraeumen @cfg", "Invoke-Sammeln", vor,
        "Start-Loeschphase", "try {", nach, "Invoke-Loeschphase", "} finally {",
        "if (Get-Command Stop-VerlaufMeldedienst -ErrorAction SilentlyContinue) { Stop-VerlaufMeldedienst }", "}",
    ]), encoding="utf-8-sig")
    r = subprocess.run(_pwsh_argv() + ["-File", str(skript)], capture_output=True,
                       stdin=subprocess.DEVNULL, text=True, errors="replace", timeout=300,
                       **verborgen_kwargs())
    assert r.returncode == 0, r.stdout + r.stderr
    return log.read_text(encoding="utf-8-sig", errors="replace")


def test_laufwerks_wurzel_als_verlauf_ziel_behaelt_backslash(tmp_path):
    """Rueckverfolgung: Audit 58e1aa7c8540, Fund cr-58e1aa7c8540-8b9ae3f-1 | „Zeigt eine Verlaufs-Wurzel per Verweis auf eine Laufwerks-Wurzel, werden aktive Sitzungen nicht erkannt.“

    Naechster: test_doppelte_wurzeln_nur_einmal_abgefragt;
    nur hier Laufwerks-Wurzel statt Unterordner als aufgeloestes Ziel.
    Faengt die Pfad-Bildung, nicht eine echte Junction auf ein Laufwerk.
    """
    skript = tmp_path / "wurzel.ps1"
    skript.write_text(
        f"$ErrorActionPreference = 'Stop'\n. {_ps(LIB)}\n" + r'''
foreach ($paar in @(
    @('X:', 'X:\'), @('x:', 'x:\'), @('X:\', 'X:\'),
    @('X:\projekt', 'X:\projekt'), @('X:projekt', 'X:projekt'),
    @('\\server\freigabe', '\\server\freigabe'), @('projekt', 'projekt'), @('', '')
)) {
    if ([KsVerlaufIndex]::RootPath($paar[0]) -cne $paar[1]) {
        throw "Verlauf-Wurzel falsch: $($paar[0])"
    }
}
''', encoding="utf-8-sig")
    r = subprocess.run(_pwsh_argv() + ["-File", str(skript)], stdin=subprocess.DEVNULL,
                       capture_output=True, text=True, errors="replace", timeout=60,
                       **verborgen_kwargs())
    assert r.returncode == 0, r.stdout + r.stderr


def test_beim_sammeln_verschwundener_ordner_blockiert_die_nacht_nicht(tmp_path):
    """Rueckverfolgung: Audit 58e1aa7c8540, Hinweis zu Zeile 397 | „Verschwindet schon während des langen Sammelns ein Projekt-Ordner, bleiben in dieser Nacht alle E1a-Einheiten stehen.“

    Naechster: test_verschwundener_ordner_schuetzt_alles;
    nur hier verschwindet der Ordner VOR statt NACH Start-Loeschphase.
    Faengt den blockierten Lauf und prueft zugleich den aktiven Sitzungsschutz.
    """
    s = _schutz_baum(tmp_path)
    aktiv = tmp_path / "verlauf" / "aktiv" / (U2 + ".jsonl")
    _datei(aktiv)
    log = _schutz_lauf(tmp_path, abstand=0, vor=(
        f"[IO.Directory]::Move({_ps(tmp_path / 'verlauf' / 'p')}, {_ps(tmp_path / 'weg')}); "
        f"[IO.File]::WriteAllText({_ps(aktiv)}, 'aktiv')"))
    assert not (s / U1).exists(), log
    assert not (s / U3).exists(), log
    assert (s / U2 / "alt.txt").exists(), log
    assert "alle restlichen Einheiten geschuetzt" not in log, log


def _alle_bleiben(sitzungen):
    assert all((sitzungen / u / "alt.txt").exists() for u in (U1, U2, U3))


def test_doppelte_wurzeln_nur_einmal_abgefragt(tmp_path):
    """Rueckverfolgung: Bauplan B14, Tests zuerst, T1 | „mehrere Junction-Wurzeln auf denselben Ordner: eine eindeutige Wurzel, je Neuaufbau eine Abfrage je Ordner (heute kein Zähler).“

    Naechster: test_reparse_punkt_wird_nicht_verfolgt; nur hier Verlauf-Aliase und Abfragezahl.
    """
    _schutz_baum(tmp_path)
    _junction(tmp_path / "alias", tmp_path / "verlauf")
    log = _schutz_lauf(tmp_path, abstand=10000, wurzeln=[tmp_path / "verlauf" / "*", tmp_path / "alias" / "*"])
    zeilen = [z for z in log.splitlines() if "Verlauf-Neuaufbau:" in z]
    assert len(zeilen) == 1, log
    assert all("Wurzeln=1 Ordner-Abfragen=1" in z for z in zeilen), log


def test_neuer_projekt_ordner_in_der_loeschphase_schuetzt(tmp_path):
    """Rueckverfolgung: Bauplan B14, Tests zuerst, T2 | „nach Beginn der Löschphase neuer Projekt-Ordner mit frischer `<uuid>.jsonl`, 1 s warten (länger als der Abstand im Wegwerf-Baum), Vorgabewert: Einheit bleibt (echter Schutz-Grund).“

    Naechster: test_verlauf_nach_dem_sammeln_angefasst_bleibt; nur hier neuer Projektordner.
    """
    s = _schutz_baum(tmp_path)
    neu = tmp_path / "verlauf" / "neu"
    log = _schutz_lauf(tmp_path, nach=f"[void][IO.Directory]::CreateDirectory({_ps(neu)}); [IO.File]::WriteAllText({_ps(neu / (U2 + '.jsonl'))}, 'neu'); Start-Sleep -Seconds 1")
    assert (s / U2 / "alt.txt").exists(), log
    assert not (s / U3).exists(), "Schutz muss Verlauf sehen, nicht pauschal alles sperren"


def test_neuaufbau_folgt_dem_abstand(tmp_path):
    """Rueckverfolgung: Bauplan B14, Tests zuerst, T3 | „mehrere Einheiten, `VerlaufMaxAlterSek` groß: ein Neuaufbau in der Löschphase; mit 0: je Einheit einer (heute kein Zähler).“

    Naechster: test_normaler_lauf_zaehlt_keinen_reparse_uebersprung; nur hier Neuaufbauzahl.
    """
    for wert, erwartet in [(10000, 1), (0, 4)]:
        tmp = tmp_path / str(wert)
        _schutz_baum(tmp)
        log = _schutz_lauf(tmp, abstand=wert)
        # Start-Loeschphase baut einmal auf; Wert 0 zusaetzlich vor jeder der drei Einheiten.
        assert f"Verlauf E1a: Neuaufbauten={erwartet} " in log, log


def test_zu_alte_auskunft_nach_langsamem_aufbau_loescht_nicht(tmp_path):
    """Rueckverfolgung: Bauplan B14, Tests zuerst, T23 | „immer zu altes Alter: alle Einheiten bleiben, ZuAlt zählt sie, höchstens 3 Aufbauten je Einheit.“

    Faengt: Entscheide mit zu alter Auskunft; nicht die Dauer auf dem echten Rechner.
    Naechster: test_neuaufbau_folgt_dem_abstand; nur hier bleibt die Auskunft
    auch nach dem Neuaufbau zu alt. V3/V4: nur die Altersmessung ersetzen,
    echter Aufbau, Schutzentscheid und Loeschpfad laufen im Wegwerf-Baum.
    """
    for wert in (0, 0.25):
        tmp = tmp_path / str(wert)
        s = _schutz_baum(tmp)
        log = _schutz_lauf(tmp, abstand=wert, nach="function Get-VerlaufAlter { return [double]::PositiveInfinity }")
        _alle_bleiben(s)
        m = re.search(
            r"Verlauf E1a: Neuaufbauten=(\d+) LaengsteAufbaudauerSek=[\d.,]+ "
            r"GroesstesAlterSek=([\d.,]+) GroessterAbstandSek=([\d.,]+) ZuAlt=(\d+)", log)
        assert m, log
        # Audit 58e1aa7c8540: Vorgabe ist hoechstens drei Aufbauten je Einheit,
        # nicht genau drei oder konkrete interne Messwerte; Schutz bleibt Pflicht.
        assert 1 <= int(m[1]) <= 1 + 3 * 3, log
        assert int(m[4]) == 3, log


def test_neue_verlaufsdatei_in_bekanntem_ordner_schuetzt(tmp_path):
    """Rueckverfolgung: Bauplan B14, Tests zuerst, T4 | „neue `<uuid>.jsonl` in bekanntem Ordner (Wert 0)“

    Naechster: test_verlauf_nach_dem_sammeln_angefasst_bleibt; nur hier neue statt vorhandene Datei.
    """
    s = _schutz_baum(tmp_path)
    _schutz_lauf(tmp_path, abstand=0, nach=f"[IO.File]::WriteAllText({_ps(tmp_path / 'verlauf' / 'p' / (U2 + '.jsonl'))}, 'neu')")
    assert (s / U2 / "alt.txt").exists()


def test_anhaengen_an_bekannte_datei_schuetzt_ohne_neuaufbau(tmp_path):
    """Rueckverfolgung: Bauplan B14, Tests zuerst, T5 | „Anhängen an bekannte Datei, Wert groß: belegt das Frischlesen ohne Neuaufbau.“

    Naechster: test_verlauf_nach_dem_sammeln_angefasst_bleibt; nur hier grosser Abstand und echtes Anhaengen.
    """
    s = _schutz_baum(tmp_path)
    log = _schutz_lauf(tmp_path, abstand=10000, nach=f"[IO.File]::AppendAllText({_ps(tmp_path / 'verlauf' / 'p' / (U1 + '.jsonl'))}, 'neu')")
    assert (s / U1 / "alt.txt").exists()
    assert "Verlauf E1a: Neuaufbauten=1 " in log, log


def test_verschwundener_ordner_schuetzt_alles(tmp_path):
    """Rueckverfolgung: Bauplan B14, Tests zuerst, T6 | „Ordner verschwindet (Wert 0): alles bleibt; wäre ohne Bauschritt 5 rot“

    Naechster: test_unlesbare_verlaufsdatei_einheit_bleibt; nur hier verschwundener Projektordner.
    """
    s = _schutz_baum(tmp_path)
    _schutz_lauf(tmp_path, abstand=0, nach=f"[IO.Directory]::Move({_ps(tmp_path / 'verlauf' / 'p')}, {_ps(tmp_path / 'weg')})")
    _alle_bleiben(s)


def test_verschwundene_verlaufsdatei_schuetzt(tmp_path):
    """Rueckverfolgung: Bauplan B14, Tests zuerst, T7 | „bekannte alte Datei wird gelöscht: Einheit bleibt.“

    Naechster: test_verlauf_nach_dem_sammeln_angefasst_bleibt; nur hier verschwundene Datei.
    """
    s = _schutz_baum(tmp_path)
    _schutz_lauf(tmp_path, abstand=10000, nach=f"[IO.File]::Delete({_ps(tmp_path / 'verlauf' / 'p' / (U1 + '.jsonl'))})")
    assert (s / U1 / "alt.txt").exists()


@pytest.mark.parametrize("frisch", ["p", "zweites"])
def test_gleiche_uuid_in_zwei_ordnern_schuetzt(tmp_path, frisch):
    """Rueckverfolgung: Audit Runde 2, tests/test_temp_aufraeumen.py:720 | „Zwei Fundstellen derselben UUID, von denen erst nach dem Sammeln eine frisch wird“

    Naechster: test_verlauf_nach_dem_sammeln_angefasst_bleibt;
    nur hier zwei bekannte Fundstellen, abwechselnd erst nach Loeschstart frisch.
    Faengt eine uebersehene zweite Fundstelle beim Frischlesen, nicht neue Dateien.
    """
    s = _schutz_baum(tmp_path)
    _datei(tmp_path / "verlauf" / "zweites" / (U1 + ".jsonl"))
    # Beide Dateien sind beim Sammeln und beim Index-Aufbau alt. Erst danach
    # wird eine frisch; beide Varianten verhindern einen Schutz nur der ersten.
    log = _schutz_lauf(tmp_path, abstand=10000, vor=(
        "if ($script:posten['E1a-Temp-claude'].Count -ne 3) { "
        "throw 'Sitzung muss nach dem Sammeln Loeschkandidat sein' }"), nach=(
        f"[IO.File]::AppendAllText({_ps(tmp_path / 'verlauf' / frisch / (U1 + '.jsonl'))}, 'aktiv')"))
    assert (s / U1 / "alt.txt").exists(), log
    assert not (s / U2).exists(), log
    assert not (s / U3).exists(), log


@pytest.mark.nur_lokal("ACL-Sperre greift nur ohne Admin-Recht des Kontos")
def test_profil_mit_gesperrtem_home_wird_nicht_uebersehen(tmp_path):
    """Rueckverfolgung: Audit 3a9b60d81c0b, Fund cr-3a9b60d81c0b-8b7305f-1 | „findet ein Profil nicht, wenn das Auflisten von <Profil>\\home gesperrt ist; es entsteht kein Eintrag in Errors“

    Naechster: test_unlesbare_wurzel_schuetzt_alles; nur hier ist der feste
    Zwischenordner home gesperrt, waehrend home/projects lesbar bleibt.
    Faengt still uebersehene Profile, nicht Netzlaufwerke.
    """
    s = _schutz_baum(tmp_path)
    profiles = tmp_path / "profile"
    home = profiles / "eins" / "home"
    _datei(home / "projects" / "p" / (U1 + ".jsonl"), tage_w=0)
    _datei(profiles / "zwei" / "home" / "projects" / "p" / (U2 + ".jsonl"), tage_w=0)
    try:
        log = _schutz_lauf(tmp_path, wurzeln=[profiles / "*" / "home" / "projects" / "*"],
                           setup=_acl(home, True))
        with pytest.raises(PermissionError):
            os.listdir(home)
        assert (s / U1 / "alt.txt").exists(), log
        assert (s / U2 / "alt.txt").exists(), log
        assert not (s / U3).exists(), log
    finally:
        _acl_zurueck(home)


def test_muster_mit_stern_in_der_mitte_findet_alle_profile(tmp_path):
    """Rueckverfolgung: Audit 3a9b60d81c0b, Fund cr-3a9b60d81c0b-8b7305f-1 | „die Platzhalter-Stufe selbst aufzählen, home\\projects je Profil direkt prüfen, Zugriffsfehler nach Errors schreiben“

    Naechster: test_fehlende_wurzel_wird_uebergangen; nur hier mehrere Profile
    unter einem mittleren Stern, eines ohne home/projects.
    Faengt falsche Muster-Aufloesung, nicht Netzlaufwerke.
    """
    s = _schutz_baum(tmp_path)
    profiles = tmp_path / "profile"
    for name, uid in (("eins", U1), ("zwei", U2)):
        _datei(profiles / name / "home" / "projects" / "p" / (uid + ".jsonl"), tage_w=0)
    (profiles / "ohne").mkdir()
    log = _schutz_lauf(tmp_path, wurzeln=[profiles / "*" / "home" / "projects" / "*"])
    assert (s / U1 / "alt.txt").exists(), log
    assert (s / U2 / "alt.txt").exists(), log
    assert not (s / U3).exists(), log


def _acl(pfad, sperren):
    user = os.environ["USERNAME"]
    args = ["/deny", f"{user}:(RD)"] if sperren else ["/remove:d", user]
    return "& icacls " + _ps(pfad) + " " + " ".join(map(_ps, args)) + " | Out-Null; if ($LASTEXITCODE -ne 0) { throw 'ACL fehlgeschlagen' }"


@pytest.mark.nur_lokal("ACL-Sperre greift nur ohne Admin-Recht des Kontos")
def test_unlesbare_wurzel_schuetzt_alles(tmp_path):
    """Rueckverfolgung: Bauplan B14, Tests zuerst, T9 | „Wurzel unlesbar (nur lokal ohne Admin-Recht)“

    Naechster: test_unlesbare_verlaufsdatei_einheit_bleibt; nur hier Wurzel statt Projekt gesperrt.
    """
    s = _schutz_baum(tmp_path)
    root = tmp_path / "verlauf"
    try:
        _schutz_lauf(tmp_path, abstand=0, nach=_acl(root, True))
        with pytest.raises(PermissionError):
            os.listdir(root)
    finally:
        subprocess.run(["icacls", str(root), "/remove:d", os.environ["USERNAME"]], stdin=subprocess.DEVNULL, capture_output=True, timeout=30, **verborgen_kwargs())
    _alle_bleiben(s)


def test_fehlende_wurzel_wird_uebergangen(tmp_path):
    """Rueckverfolgung: Bauplan B14, Tests zuerst, T10 | „fehlende Wurzel.“

    Naechster: test_ausfuehren_loescht_nur_das_erlaubte; nur hier von Anfang an fehlende Wurzel.
    """
    s = _schutz_baum(tmp_path)
    _schutz_lauf(tmp_path, wurzeln=[tmp_path / "fehlt" / "*"])
    assert all(not (s / u).exists() for u in (U1, U2, U3))


@pytest.mark.nur_lokal("ACL-Sperre greift nur ohne Admin-Recht des Kontos")
def test_fehler_beim_start_der_loeschphase_bleibt(tmp_path):
    """Rueckverfolgung: Bauplan B14, Tests zuerst, T11 | „Ordner beim Start der Löschphase unlesbar, danach wieder lesbar: alles bleibt (Test-Treiber braucht eine zweite Haltestelle).“

    Naechster: test_unlesbare_verlaufsdatei_einheit_bleibt; nur hier Fehler beim Phasenstart mit anschliessender Erholung.
    """
    s = _schutz_baum(tmp_path)
    root = tmp_path / "verlauf" / "p"
    try:
        log = _schutz_lauf(tmp_path, abstand=0, vor=_acl(root, True), nach=_acl(root, False))
    finally:
        subprocess.run(["icacls", str(root), "/remove:d", os.environ["USERNAME"]], stdin=subprocess.DEVNULL, capture_output=True, timeout=30, **verborgen_kwargs())
    assert "nicht lesbar" in log or "fehlgeschlagen" in log, "ACL-Sperre muss wirksam sein"
    _alle_bleiben(s)


def test_abstand_aus_aufbaudauern(tmp_path):
    """Rueckverfolgung: Bauplan B14, Tests zuerst, T12 | „Abstand ohne Stoppuhr, `Get-VerlaufAbstand` mit Wert und Dauern: (0,5; 0,2) → 0,5 · Ausreißer (0,5; 0,38, 0,38, 5,0, 0,38, 0,38) → 0,57, auch wenn 5,0 zuletzt steht · Wachstum (0,5; 1,7 fünfmal) → 2,55 · nur die letzten 5 zählen (0,5; 0,1, dann 1,7 fünfmal) → 2,55 · (0; beliebig) → 0.“

    Naechster: keiner (Suche Get-VerlaufAbstand in dieser Datei); neue Berechnungsfunktion.
    """
    skript = tmp_path / "abstand.ps1"
    skript.write_text(f"$ErrorActionPreference = 'Stop'\n. {_ps(LIB)}\n" + "\n".join(
        f"if ([Math]::Abs((Get-VerlaufAbstand -Wert {wert} -Dauern @({','.join(map(str, dauern))})) - {erwartet}) -gt 0.000001) {{ throw 'Abstand falsch' }}"
        for wert, dauern, erwartet in [(.5, [.2], .5), (.5, [.38, .38, 5, .38, .38], .57), (.5, [.38, .38, .38, .38, 5], .57), (.5, [1.7]*5, 2.55), (.5, [.1]+[1.7]*5, 2.55), (0, [5], 0)]), encoding="utf-8-sig")
    # PowerShell-Fehlerausgaben koennen UTF-8 statt der Windows-Codepage tragen;
    # auch RED muss den eigentlichen fehlenden Befehl statt eines Decoderfehlers zeigen.
    r = subprocess.run(_pwsh_argv() + ["-File", str(skript)], stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=60, **verborgen_kwargs())
    assert r.returncode == 0, r.stdout + r.stderr


def test_protokollzeile_neuaufbau_am_ende_von_e1a(tmp_path):
    """Rueckverfolgung: Bauplan B14, Tests zuerst, T13 | „Protokoll: am Ende von E1a die Zeile mit Neuaufbauten, längster Dauer und größtem Alter beim Entscheid.“

    Naechster: test_normaler_lauf_zaehlt_keinen_reparse_uebersprung; nur hier Aufbaumesswerte und Position im Protokoll.
    """
    _schutz_baum(tmp_path)
    log = _schutz_lauf(tmp_path, abstand=10000)
    m = re.search(r"Verlauf E1a: Neuaufbauten=(\d+) LaengsteAufbaudauerSek=([\d.,]+) GroesstesAlterSek=([\d.,]+)", log)
    assert m, log
    assert int(m[1]) == 1
    assert float(m[2].replace(',', '.')) >= 0 and float(m[3].replace(',', '.')) >= 0
    assert log.index(m[0]) > log.index("ECHT E1a-Temp-claude:")
    assert log.index(m[0]) < log.index("ECHT E1b-Temp-opencode:")


def test_entfernter_doppelter_verlauf_verweis_schuetzt_alle_restlichen(tmp_path):
    """Rueckverfolgung: Bauplan B14, T14 | „zwei Verweis-Profile auf denselben Ordner, eines während der Löschphase entfernt; alles bleibt.“

    Naechster: test_reparse_punkt_wird_nicht_verfolgt; nur hier verschwindender doppelter Verlauf-Alias.
    """
    s = _schutz_baum(tmp_path)
    _junction(tmp_path / "alias", tmp_path / "verlauf")
    _schutz_lauf(tmp_path, abstand=0, wurzeln=[tmp_path / "verlauf" / "*", tmp_path / "alias" / "*"], nach=f"[IO.Directory]::Delete({_ps(tmp_path / 'alias')})")
    _alle_bleiben(s)


def test_umgebogener_verlauf_verweis_schuetzt_alle_restlichen(tmp_path):
    """Rueckverfolgung: Bauplan B14, T15 | „Verweis auf ein Ziel mit gleichen Ordnernamen umgebogen; alles bleibt.“

    Naechster: test_einheit_nach_dem_sammeln_zur_junction_ziel_und_link_bleiben; nur hier Verlauf statt Temp-Ziel umgebogen.
    """
    s = _schutz_baum(tmp_path)
    (tmp_path / "anderes" / "p").mkdir(parents=True)
    _junction(tmp_path / "alias", tmp_path / "verlauf")
    alias = _ps(tmp_path / "alias")
    _schutz_lauf(tmp_path, abstand=0, wurzeln=[tmp_path / "alias" / "*"], nach=f"[IO.Directory]::Delete({alias}); & cmd /c mklink /J {alias} {_ps(tmp_path / 'anderes')} | Out-Null; if ($LASTEXITCODE -ne 0) {{ throw 'Junction fehlgeschlagen' }}")
    _alle_bleiben(s)


def test_neue_verlaufsdatei_loest_sofort_neuaufbau_aus(tmp_path):
    """Rueckverfolgung: Bauplan B14 T16 | neue Verlaufsdatei in bekanntem Ordner löst sofort einen Neuaufbau aus; Einheit bleibt.

    Naechster: test_neue_verlaufsdatei_in_bekanntem_ordner_schuetzt;
    nur hier grosser Abstand: ohne Meldedienst wird die frische Datei uebersehen.
    """
    s = _schutz_baum(tmp_path)
    # Die Sekunde prueft das vereinbarte Sofort-Fenster, nicht Prozess-Bereitschaft (H2).
    log = _schutz_lauf(tmp_path, abstand=10000, nach=f"[IO.File]::WriteAllText({_ps(tmp_path / 'verlauf' / 'p' / (U2 + '.jsonl'))}, 'neu'); Start-Sleep -Seconds 1")
    assert (s / U2 / 'alt.txt').exists(), log
    assert not (s / U3).exists(), log
    assert 'Verlauf E1a: Neuaufbauten=2 ' in log, log


@pytest.mark.nur_lokal("ACL-Sperre greift nur ohne Admin-Recht des Kontos")
def test_kurzer_wurzelfehler_schuetzt_nur_bis_zum_naechsten_aufbau(tmp_path):
    """Rueckverfolgung: Bauplan B14 T17 | kurzer Lesefehler schützt nur bis zum nächsten fehlerfreien Aufbau.

    Naechster: test_fehler_beim_start_der_loeschphase_bleibt;
    nur hier Fehler nach Start und Erholung ohne dauerhaften Wurzelverlust.
    """
    s = _schutz_baum(tmp_path)
    root = tmp_path / "verlauf"
    nach = _acl(root, True) + r'''
try {
  [void][IO.Directory]::GetDirectories(ROOT)
  throw 'ACL-Sperre ist nicht wirksam'
} catch [UnauthorizedAccessException] { }
Update-Verlauf
if ((Get-Schutzgrund 'UUID') -ne 'fehler') { throw 'Lesefehler schuetzt nicht' }
# Auch den echten Loeschpfad unter der temporaeren Stoerung fahren.
Invoke-Loeschphase
foreach ($id in @('UUID1', 'UUID', 'UUID3')) {
  if (-not [IO.File]::Exists((Join-Path $script:tempRoot "claude/p/$id/alt.txt"))) {
    throw 'Waehrend des Wurzelfehlers wurde geloescht'
  }
}
'''.replace('ROOT', _ps(root)).replace('UUID1', U1).replace('UUID3', U3).replace('UUID', U2) + _acl(root, False)
    try:
        log = _schutz_lauf(tmp_path, abstand=0, nach=nach)
    finally:
        _acl_zurueck(root)
    assert not (s / U2).exists(), log
    assert 'Wurzel fehlt' not in log and 'Endpfad geaendert' not in log, log
    assert 'Verlauf-Abfrage fehlgeschlagen' in log, log


def test_verlauf_muster_ohne_stern_bricht_ab(tmp_path):
    """Rueckverfolgung: Bauplan B14 T18 | Verlaufs-Muster ohne Stern am Ende bricht beim Start ab.

    Naechster: test_fehlende_wurzel_wird_uebergangen;
    nur hier unzulaessiges Muster statt fehlender gueltiger Wurzel.
    """
    s = _schutz_baum(tmp_path)
    with pytest.raises(AssertionError, match='Verlaufs-Muster'):
        _schutz_lauf(tmp_path, wurzeln=[tmp_path / 'verlauf' / 'D--*'])
    _alle_bleiben(s)


def test_neuaufbau_zeile_wird_nicht_wiederholt(tmp_path):
    """Rueckverfolgung: Bauplan B14 T19 | Neuaufbau-Zeile nur beim ersten Mal und bei geänderten Zahlen.

    Naechster: test_neuaufbau_folgt_dem_abstand;
    nur hier Unterdrueckung gleicher Einzelzeilen bei unveraendertem Summenzaehler.
    """
    _schutz_baum(tmp_path)
    log = _schutz_lauf(tmp_path, abstand=0)
    assert log.count('Verlauf-Neuaufbau:') == 1, log
    assert 'Verlauf E1a: Neuaufbauten=4 ' in log, log


def test_meldedienst_ignoriert_dateien_in_der_wurzel(tmp_path):
    """Rueckverfolgung: Bauplan B14 T16 (Filter) | Eine Datei direkt in der Wurzel ist kein Projekt.

    Naechster: test_anhaengen_an_bekannte_datei_schuetzt_ohne_neuaufbau;
    nur hier Loeschen/Umbenennen einer Wurzeldatei statt Schreiben einer Verlaufsdatei.
    """
    _schutz_baum(tmp_path)
    datei = tmp_path / 'verlauf' / 'notiz.txt'
    ziel = datei.with_name('umbenannt.txt')
    _datei(datei)
    # Die Sekunde prueft das vereinbarte Ereignis-Fenster (H2), keine Bereitschaft.
    log = _schutz_lauf(tmp_path, abstand=10000, nach=(
        f"[IO.File]::Move({_ps(datei)}, {_ps(ziel)}); "
        f"[IO.File]::Delete({_ps(ziel)}); Start-Sleep -Seconds 1"))
    assert 'Verlauf E1a: Neuaufbauten=1 ' in log, log


def _acl_zurueck(root):
    subprocess.run(['icacls', str(root), '/remove:d', os.environ['USERNAME']],
                   stdin=subprocess.DEVNULL, capture_output=True, timeout=30, **verborgen_kwargs())


@pytest.mark.nur_lokal('ACL-Sperre greift nur ohne Admin-Recht des Kontos')
def test_gesperrter_ordner_schuetzt_mit_betriebsvorgabe(tmp_path):
    """Rueckverfolgung: Bauplan B14 T20 | Ordner nach Start der Löschphase gesperrt, Vorgabewert: alles bleibt.

    Naechster: test_unlesbare_wurzel_schuetzt_alles;
    nur hier Projekt-Rechteaenderung mit echtem Vorgabewert.
    """
    s = _schutz_baum(tmp_path)
    root = tmp_path / 'verlauf' / 'p'
    try:
        # Die Sekunde ist das Schutz-Fenster laut Auftrag (H2), kein Bereitschafts-Warten.
        _schutz_lauf(tmp_path, abstand=None, nach=_acl(root, True) + '; Start-Sleep -Seconds 1')
        with pytest.raises(PermissionError):
            os.listdir(root)
    finally:
        _acl_zurueck(root)
    _alle_bleiben(s)


def test_ausfall_des_meldediensts_faellt_auf_abstand_zurueck(tmp_path):
    """Rueckverfolgung: Bauplan B14 T21 | Dienst nicht startbar: Einheit bleibt, Protokoll nennt den Ausfall einmal.

    Naechster: test_neue_verlaufsdatei_in_bekanntem_ordner_schuetzt;
    nur hier Startfehler des Meldediensts und einmalige Ausfallmeldung.
    """
    s = _schutz_baum(tmp_path)
    log = _schutz_lauf(tmp_path, abstand=0,
        setup="function Start-VerlaufMeldedienst { throw 'Test-Startfehler' }",
        nach=f"[IO.File]::WriteAllText({_ps(tmp_path / 'verlauf' / 'p' / (U2 + '.jsonl'))}, 'neu')")
    assert (s / U2 / 'alt.txt').exists(), log
    assert not (s / U3).exists(), log
    assert log.count('Verlauf-Meldedienst nicht startbar:') == 1, log


@pytest.mark.nur_lokal('ACL-Sperre greift nur ohne Admin-Recht des Kontos')
def test_fehler_in_einem_faden_schuetzt_alles(tmp_path):
    """Rueckverfolgung: Bauplan B14 T22 | einer von mehreren Ordnern gesperrt: alles bleibt.

    Naechster: test_unlesbare_wurzel_schuetzt_alles;
    nur hier Fehler eines Projekt-Fadens zwischen erfolgreichen Ordnern.
    """
    s = _schutz_baum(tmp_path)
    for i in range(12):
        _datei(tmp_path / 'verlauf' / ('p' + str(i)) / (U1 + '.jsonl'))
    root = tmp_path / 'verlauf' / 'p5'
    try:
        _schutz_lauf(tmp_path, abstand=0, nach=_acl(root, True))
        with pytest.raises(PermissionError):
            os.listdir(root)
    finally:
        _acl_zurueck(root)
    _alle_bleiben(s)
