"""B8: Worker `scripts/worker_orte_raeumen.py`, Zweig `ps1-kindprozess` (Kindnaht `_kind`, `shutil.which` und
`kern_raeum_orte_eingebaut` ersetzt; nur Test 17 startet ein echtes PowerShell, ausschließlich auf einer tmp_path-Wurzel)."""

# Rückverfolgung: test_b8_worker_ps1_probelauf_argv | Hauptplan 5.5 (file Z. 191) | „Der Wächter hat einen Schalter `--ausfuehren` (wie `-Ausfuehren` im C:-Skript); ohne ihn zählt und meldet er nur.“
# Rückverfolgung: test_b8_worker_ps1_ausfuehren_nur_raeumen_und_kern | Hauptplan 5.1 (file Z. 139) | „`raeumen` (löschen ohne Einzel-Ja, nur mit Hans' Go …) oder `zaehlen` (nur zählen und als Vorschlag melden)“
# Rückverfolgung: test_b8_worker_ps1_kern_wartet_meldet | Hauptplan 5.5 (file Z. 191) | „Scharf wird erst, wenn der Kern-Draft eingebaut ist (D1) … Ohne eingebauten Kern gilt das Löschungs-Tor wörtlich; der Wächter räumt dann nichts“
# Rückverfolgung: test_b8_worker_ps1_probezeilen_nach_melden | scripts/temp_aufraeumen_lib.ps1 Z. 346 (Write-Probe) | „Probe {0}: Einheiten={1} Dateien={2} GB={3:N2} …“ und „Probe SUMME = {0:N2} GB“
# Rückverfolgung: test_b8_worker_ps1_echtzeilen_nach_geraeumt_und_warnung | scripts/temp_aufraeumen_lib.ps1 Z. 495–498 (Invoke-Loeschphase) | „ECHT {0}: Einheiten={1} Dateien geloescht={2} GB={3:N2} fehlgeschlagen={4}“
# Rückverfolgung: test_b8_worker_ps1_kind_exit_und_unlesbare_ausgabe | Vorgabe B3 „Neu 3“ | „Exit 1, wenn … ein Kindprozess mit Exit ≠ 0 endet“ (sinngemäß für die ps1: Exit ≠ 0 oder Ausgabe ohne `Probe SUMME`)
# Rückverfolgung: test_b8_worker_ps1_vorpruefung_ohne_kind | Hauptplan 5.6 / Vorgabe B8 „Neu 2“ Nr. 1 | „Laufwerk der Wurzel ≠ `laufwerk` und „kein PowerShell gefunden“: kein Kindaufruf, Exit 1“ (die ps1 nähme sonst `$env:TEMP`, das beim Benutzer `D:\Temp` ist)
# Rückverfolgung: test_b8_worker_o1_unveraendert_neben_c1 | Vorgabe B3 „Neu 3“ | „Kindprozess `python scripts/orca_ticket.py wegwerf --json [--ausfuehren]`“
# Rückverfolgung: test_b8_beispiel8_ps1_tmp_baum | Hauptplan Beispiel 8 (C:-Teil) | „dann ist nur die ruhende Sitzungseinheit gelöscht, die zweite bleibt (Sitzungsschutz)“

import json
import os
import re
import shutil
import sys
import time
import uuid
from pathlib import Path

import pytest

from scripts import worker_orte_raeumen as wo

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Importiert den Worker, der Kindprozesse startet; die Kindnaht `_kind` ist (außer in Test 17, "
                         "der nur unter tmp_path arbeitet) in jedem Test ersetzt, es läuft kein echter Prozess.",
    zustaendig="ticket-4387 / SYS-ENTRUEMPELN-01-B8",
)

C1_WURZEL = "C:/Users/hansh/AppData/Local/Temp"  # benutzerpfad-ok: Spiegel der festen C1-Wurzel aus scripts/raeum_orte.json
C1_WURZEL_WIN = r"C:\Users\hansh\AppData\Local\Temp"  # benutzerpfad-ok: Spiegel der festen C1-Wurzel aus scripts/raeum_orte.json
FAKE_PWSH = r"C:\fake\PowerShell\7\pwsh.exe"
FAKE_POWERSHELL = r"C:\fake\WindowsPowerShell\v1.0\powershell.exe"
TAG = 86400


def _eintrag(i, mechanik="orca-worktree-rm", stellung="raeumen", laufwerk=None, wurzel=None):
    if mechanik == "ps1-kindprozess":
        return {"id": i, "laufwerk": laufwerk or "C:", "wurzel": wurzel or C1_WURZEL, "einheit": "ordner",
                "mechanik": mechanik, "alter_tage": 7, "schutz": ["S1"], "nie": ["~/.claude/projects"],  # benutzerpfad-ok: Spiegel der festen Schutz-Pfade aus scripts/raeum_orte.json
                "quelle": "Wert · Quelle · Konsequenz", "stellung": stellung,
                "go": "https://x/1" if stellung == "raeumen" else None}
    return {"id": i, "laufwerk": laufwerk or "D:", "wurzel": wurzel or "D:/x/" + i, "einheit": "worktree",
            "mechanik": mechanik, "alter_tage": None, "schutz": ["S1"], "nie": ["a"],
            "quelle": "Wert · Quelle · Konsequenz", "stellung": stellung,
            "go": "https://x/1" if stellung == "raeumen" else None}


def _c1(**kw):
    return _eintrag("C1", mechanik="ps1-kindprozess", **kw)


def _liste(monkeypatch, tmp_path, orte):
    """Echte Lese-Funktion des Workers, auf eine tmp-Datei gelenkt."""
    echt = wo.raeum_liste_lesen
    p = tmp_path / "liste.json"
    p.write_text(json.dumps({"version": 1, "orte": orte}), encoding="utf-8")
    monkeypatch.setattr(wo, "raeum_liste_lesen", lambda *a, **k: echt(p))
    return p


def _gate(monkeypatch, wert):
    monkeypatch.setattr(wo, "kern_raeum_orte_eingebaut", lambda: wert, raising=False)


def _which(monkeypatch, vorhanden=(FAKE_PWSH,)):
    """pwsh zuerst, dann powershell (Vorgabe Neu 2 Nr. 1): `vorhanden` nennt die Pfade, die es gibt."""
    def which(name, *a, **k):
        for pfad in vorhanden:
            if Path(pfad.replace("\\", "/")).stem.lower() == name.lower().removesuffix(".exe"):
                return pfad
        return None
    monkeypatch.setattr(shutil, "which", which)


def _zeile(text, modus="PROBE"):
    return f"2026-12-13 05:00:00 [{modus}] " + text


_PROBE_ZEILEN = (
    "Probe E1a-Temp-claude: Einheiten=3 Dateien=12 GB=0,01 Reparse-uebersprungen=0 zu-jung=1 Schutz-Verlauf=1 Schutz-Prozess=0 Schutz-Fehler=0 opencode-jung=0 uebersprungen_zugriffszeit_inaktiv=0",
    "Probe E1b-Temp-opencode: Einheiten=0 Dateien=0 GB=0,00 Reparse-uebersprungen=0 zu-jung=0 Schutz-Verlauf=0 Schutz-Prozess=0 Schutz-Fehler=0 opencode-jung=4 uebersprungen_zugriffszeit_inaktiv=0",
    "Probe E1c-Temp-rest: Einheiten=5 Dateien=5 GB=1,25 Reparse-uebersprungen=0 zu-jung=0 Schutz-Verlauf=0 Schutz-Prozess=0 Schutz-Fehler=0 opencode-jung=0 uebersprungen_zugriffszeit_inaktiv=0",
    "Probe E1d-pytest: Einheiten=2 Dateien=40 GB=0,10 Reparse-uebersprungen=0 zu-jung=0 Schutz-Verlauf=0 Schutz-Prozess=0 Schutz-Fehler=0 opencode-jung=0 uebersprungen_zugriffszeit_inaktiv=0",
    "Probe SUMME = 1,36 GB")

# Ausgabe eines Probelaufs (ohne -Ausfuehren), Zeilenform wie in scripts/temp_aufraeumen_lib.ps1 (Log + Write-Probe).
PROBE = "\n".join(_zeile(z) for z in (
    ("Start Modus=PROBE Grenze(UTC)=2026-12-06T05:00:00 Temp=C:/x",) + _PROBE_ZEILEN
    + ("Probe fertig, nichts geloescht.",))) + "\n"


def _echt_text(fehl_a=0):
    """Ausgabe eines Laufs mit -Ausfuehren: Probe-Zeilen, dann ECHT-Zeilen und die Nachpruefung."""
    echt = (
        f"ECHT E1a-Temp-claude: Einheiten=3 Dateien geloescht=7 GB=0,02 fehlgeschlagen={fehl_a}",
        "ECHT E1b-Temp-opencode: Einheiten=0 Dateien geloescht=0 GB=0,00 fehlgeschlagen=0",
        "ECHT E1c-Temp-rest: Einheiten=5 Dateien geloescht=5 GB=1,25 fehlgeschlagen=0",
        "ECHT E1d-pytest: Einheiten=2 Dateien geloescht=40 GB=0,10 fehlgeschlagen=0",
        ("Nachpruefung vor dem Loeschen: wieder-aktiv(uebersprungen)=0 Reparse-Pfad(uebersprungen)=0 "
         "Schutz/Scan-Fehler(uebersprungen)=0; Loeschen fehlgeschlagen gesamt=0"))
    return "\n".join(_zeile(z, "ECHT") for z in (
        ("Start Modus=ECHT Grenze(UTC)=2026-12-06T05:00:00 Temp=C:/x",) + _PROBE_ZEILEN + echt)) + "\n"


def _o1_json(argv):
    return json.dumps({
        "routine": "orte-raeumen", "ausfuehren": "--ausfuehren" in argv, "eintrag": "O1",
        "geraeumt": [{"nr": 11, "grund": "geraeumt", "detail": "weg"}],
        "uebersprungen": [{"nr": 12, "grund": "ungesichert", "detail": "x.py"}],
        "melden": [{"nr": 13, "grund": "m", "detail": "d"}],
        "warnungen": [{"text": "kind-warnung"}], "zusatzzahl": 0, "kandidaten": 3,
        "kommentar_entwurf": None})


def _ist_ps1(argv):
    return any(str(a).replace("\\", "/").endswith("scripts/temp_aufraeumen.ps1") for a in argv)


def _ist_sperre(argv):
    return any(str(a).replace("\\", "/").endswith("scripts/kommentar_sperre.py") for a in argv)


_SPERRE_OK = (0, json.dumps({"routine": "kommentar-sperre", "ausfuehren": True, "ergebnis": "reicht",
                             "text": "Sperre reicht", "gueltig_bis": "2027-06-28T10:26:17Z"}), "")


class Kind:
    """Naht: ps1-Aufrufe liefern `ps1_antwort` (rc, stdout, stderr), `wegwerf`-Aufrufe den O1-JSON.

    `aufrufe` zählt nur die Räum-Kinder; das Sperren-Kind (FS-6) bekommt eine gesunde Antwort."""

    def __init__(self, ps1_antwort=None):
        self.aufrufe = []
        self.ps1_antwort = ps1_antwort

    def __call__(self, argv):
        if _ist_sperre(argv):
            return _SPERRE_OK
        self.aufrufe.append(list(argv))
        if _ist_ps1(argv):
            if self.ps1_antwort is not None:
                return self.ps1_antwort
            # Naht-Korrektur Runde 2: bei -Ausfuehren liefert die echte ps1 zusätzlich ECHT-Zeilen und die
            # Zeile „Nachpruefung vor dem Loeschen“ (scripts/temp_aufraeumen_lib.ps1 Z. 495–498); Worker-Vertrag:
            # scripts/worker_orte_raeumen.py _ps1_teil (Vorgabe „Neu 2“ Nr. 4). Ohne -Ausfuehren nur Probe-Ausgabe.
            return (0, _echt_text() if "-Ausfuehren" in argv else PROBE, "")
        return 0, _o1_json(argv), ""

    @property
    def ps1(self):
        return [a for a in self.aufrufe if _ist_ps1(a)]

    @property
    def wegwerf(self):
        return [a for a in self.aufrufe if "wegwerf" in a]


@pytest.fixture
def kind(monkeypatch):
    k = Kind()
    monkeypatch.setattr(wo, "_kind", k, raising=False)
    _which(monkeypatch)
    _gate(monkeypatch, True)
    return k


def _lauf(capsys, *args):
    rc = wo.main(list(args))
    return rc, capsys.readouterr()


def _alles(teil):
    return json.dumps(teil, ensure_ascii=False)


def _wert_nach(argv, schalter):
    return argv[argv.index(schalter) + 1]


# --- Worker-Zweig ps1-kindprozess (Naht) -----------------------------------------------------------------------


@pytest.mark.parametrize("vorhanden,mit_bypass", [((FAKE_PWSH,), False), ((FAKE_POWERSHELL,), True)])
def test_b8_worker_ps1_probelauf_argv(monkeypatch, tmp_path, capsys, kind, vorhanden, mit_bypass):
    # Fehler: der Warn-Zweig ruft kein Kind (alter Stand), oder der Probelauf trägt -Ausfuehren, ruft den
    # orca-Weg `wegwerf` auf, übergibt kein -TempRoot aus der Liste (die ps1 nähme `$env:TEMP`) oder nutzt eine Shell.
    # Fängt nicht: die Wirkung der echten ps1 (Test 17).
    _which(monkeypatch, vorhanden)
    _liste(monkeypatch, tmp_path, [_c1()])
    rc, ausgabe = _lauf(capsys, "--json")
    assert rc == 0 and len(kind.aufrufe) == 1
    argv = kind.aufrufe[0]
    assert argv[0] == vorhanden[0]
    assert argv[1:3] == ["-NoProfile", "-NonInteractive"]
    assert ("-ExecutionPolicy" in argv) is mit_bypass
    if mit_bypass:
        assert _wert_nach(argv, "-ExecutionPolicy") == "Bypass"
    datei = _wert_nach(argv, "-File")
    assert Path(datei.replace("\\", "/")).name == "temp_aufraeumen.ps1"
    assert Path(datei.replace("\\", "/")).parent.name == "scripts"
    assert _wert_nach(argv, "-TempRoot") == C1_WURZEL_WIN
    assert "-Ausfuehren" not in argv and "wegwerf" not in argv and "--ausfuehren" not in argv
    assert json.loads(ausgabe.out)["ausfuehren"] is False


@pytest.mark.parametrize("flag", [True, False])
@pytest.mark.parametrize("stellung", ["raeumen", "zaehlen"])
@pytest.mark.parametrize("gate", [True, False])
def test_b8_worker_ps1_ausfuehren_nur_raeumen_und_kern(monkeypatch, tmp_path, capsys, kind, flag, stellung, gate):
    # Fehler: Löschen (-Ausfuehren) bei `zaehlen`, ohne `--ausfuehren` oder ohne eingebauten Kern.
    _gate(monkeypatch, gate)
    _liste(monkeypatch, tmp_path, [_c1(stellung=stellung)])
    rc, _ = _lauf(capsys, "--json", *(["--ausfuehren"] if flag else []))
    assert rc == 0 and len(kind.ps1) == 1
    erwartet = flag and stellung == "raeumen" and gate
    assert ("-Ausfuehren" in kind.ps1[0]) is erwartet


def test_b8_worker_ps1_kern_wartet_meldet(monkeypatch, tmp_path, capsys, kind):
    # Fehler: ohne eingebauten Kern wird gelöscht, oder der Lauf bleibt still (keine Meldung „kern-wartet“).
    _gate(monkeypatch, False)
    _liste(monkeypatch, tmp_path, [_c1()])
    rc, ausgabe = _lauf(capsys, "--json", "--ausfuehren")
    teil = json.loads(ausgabe.out)
    assert rc == 0
    assert len(kind.ps1) == 1 and "-Ausfuehren" not in kind.ps1[0]
    gruende = [(e["ort"], e["grund"]) for e in teil["uebersprungen"]]
    assert ("C1", "kern-wartet") in gruende
    assert teil["geraeumt"] == []


def test_b8_worker_ps1_probezeilen_nach_melden(monkeypatch, tmp_path, capsys, kind):
    # Fehler: Probelauf-Zeilen der ps1 gehen verloren, landen unter `geraeumt` oder GB wird in eine Zahl gewandelt.
    _liste(monkeypatch, tmp_path, [_c1()])
    rc, ausgabe = _lauf(capsys, "--json")
    teil = json.loads(ausgabe.out)
    assert rc == 0
    assert teil["geraeumt"] == []
    melden = {e["grund"]: e for e in teil["melden"]}
    assert set(melden) == {"E1a-Temp-claude", "E1b-Temp-opencode", "E1c-Temp-rest", "E1d-pytest"}
    assert len(teil["melden"]) == 4
    for e in teil["melden"]:
        assert e["ort"] == "C1" and e["nr"] == "C1"
    assert melden["E1a-Temp-claude"]["detail"] == "Einheiten=3 Dateien=12 GB=0,01"
    assert melden["E1c-Temp-rest"]["detail"] == "Einheiten=5 Dateien=5 GB=1,25"
    assert teil["warnungen"] == []
    assert "C1" in teil["eintraege"]


def test_b8_worker_ps1_echtzeilen_nach_geraeumt_und_warnung(monkeypatch, tmp_path, capsys):
    # Fehler: ECHT-Zeilen werden nicht als `geraeumt` gemeldet, oder `fehlgeschlagen>0` bleibt ohne Warnung
    # (oder bricht den Lauf mit Exit 1 ab).
    k = Kind((0, _echt_text(fehl_a=2), ""))
    monkeypatch.setattr(wo, "_kind", k, raising=False)
    _which(monkeypatch)
    _gate(monkeypatch, True)
    _liste(monkeypatch, tmp_path, [_c1()])
    rc, ausgabe = _lauf(capsys, "--json", "--ausfuehren")
    teil = json.loads(ausgabe.out)
    assert rc == 0 and "-Ausfuehren" in k.ps1[0]
    geraeumt = {e["grund"]: e for e in teil["geraeumt"]}
    assert set(geraeumt) == {"E1a-Temp-claude", "E1b-Temp-opencode", "E1c-Temp-rest", "E1d-pytest"}
    for e in teil["geraeumt"]:
        assert e["ort"] == "C1" and e["nr"] == "C1"
    detail = geraeumt["E1a-Temp-claude"]["detail"]
    assert re.search(r"\b7\b", detail) and "0,02" in detail
    ws = [w for w in teil["warnungen"] if isinstance(w, dict) and w.get("ort") == "C1"]
    assert len(ws) == 1 and "fehlgeschlagen" in _alles(ws[0])


@pytest.mark.parametrize("antwort,text", [
    ((2, "", "boom-stderr"), "Kind-Exit 2"),
    ((0, "\n".join(PROBE.splitlines()[:3]) + "\n", "stumm-stderr"), "unlesbare Kind-Ausgabe"),
    ((0, "", ""), "unlesbare Kind-Ausgabe"),
])
def test_b8_worker_ps1_kind_exit_und_unlesbare_ausgabe(monkeypatch, tmp_path, capsys, antwort, text):
    # Fehler: Kind-Exit ≠ 0 oder eine Ausgabe ohne `Probe SUMME` (abgebrochener Scan) wird als Erfolg gezählt;
    # oder der Fehler bei C1 stoppt O1.
    k = Kind(antwort)
    monkeypatch.setattr(wo, "_kind", k, raising=False)
    _which(monkeypatch)
    _gate(monkeypatch, True)
    _liste(monkeypatch, tmp_path, [_c1(), _eintrag("O1")])
    rc, ausgabe = _lauf(capsys, "--json")
    teil = json.loads(ausgabe.out)
    assert rc == 1
    assert text in _alles(teil["warnungen"])
    if antwort[2]:
        assert antwort[2] in _alles(teil["warnungen"])
    assert len(k.wegwerf) == 1                      # O1 lief trotzdem weiter
    assert set(teil["eintraege"]) == {"C1", "O1"}
    assert teil["melden"] and all(e["ort"] == "O1" for e in teil["melden"])   # von C1 keine halbe Zählung


@pytest.mark.parametrize("fall", ["falsches-laufwerk", "kein-powershell"])
def test_b8_worker_ps1_vorpruefung_ohne_kind(monkeypatch, tmp_path, capsys, kind, fall):
    # Fehler: der Worker ruft die ps1 für eine Wurzel auf einem anderen Laufwerk als `laufwerk` oder ohne
    # auffindbares PowerShell (Löschen auf dem falschen Laufwerk; stiller Ausfall).
    if fall == "falsches-laufwerk":
        c1 = _c1(wurzel="D:/Temp")                  # Liste sagt C:, die Wurzel liegt auf D:
    else:
        c1 = _c1()
        _which(monkeypatch, ())                     # weder pwsh noch powershell
    _liste(monkeypatch, tmp_path, [c1, _eintrag("O1")])
    rc, ausgabe = _lauf(capsys, "--json", "--ausfuehren")
    teil = json.loads(ausgabe.out)
    assert rc == 1
    assert kind.ps1 == []                           # kein Kindaufruf für C1
    assert len(kind.wegwerf) == 1                   # Rest läuft weiter
    assert "C1" in teil["eintraege"] and teil["eintraege"]["C1"]["warnungen"]
    assert any(isinstance(w, dict) and w.get("ort") == "C1" for w in teil["warnungen"])
    assert "O1" in teil["eintraege"]


def test_b8_worker_o1_unveraendert_neben_c1(monkeypatch, tmp_path, capsys, kind):
    # Fehler: C1 löst einen zweiten `wegwerf`-Aufruf aus, oder der O1-Aufruf ändert seine Form.
    _liste(monkeypatch, tmp_path, [_eintrag("O1"), _c1()])
    rc, _ = _lauf(capsys, "--json", "--ausfuehren")
    assert rc == 0
    assert len(kind.aufrufe) == 2 and len(kind.wegwerf) == 1 and len(kind.ps1) == 1
    argv = kind.wegwerf[0]
    assert argv[0] == sys.executable
    assert Path(argv[1]).name == "orca_ticket.py" and Path(argv[1]).parent.name == "scripts"
    assert argv[2:] == ["wegwerf", "--json", "--ausfuehren"]
    assert "wegwerf" not in kind.ps1[0]


# --- Beispiel 8, C:-Teil: echter PowerShell-Lauf, nur unter tmp_path ------------------------------------------

PS = shutil.which("pwsh") or shutil.which("powershell")


def _baum(tmp_path, uuid_ruhend, uuid_aktiv):
    """Temp-Wurzel mit zwei Sitzungseinheiten (alle Dateien 10 Tage alt); die aktive hat eine frische Verlaufsdatei."""
    temp = tmp_path / "Temp"
    alt = time.time() - 10 * TAG
    for u in (uuid_ruhend, uuid_aktiv):
        ordner = temp / "claude" / "hash1" / u
        (ordner / "unter").mkdir(parents=True)
        for datei in (ordner / "a.txt", ordner / "unter" / "b.txt"):
            datei.write_text("x")
            os.utime(datei, (alt, alt))
    for p in sorted([q for q in temp.rglob("*") if q.is_dir()] + [temp], key=lambda q: len(str(q)), reverse=True):
        os.utime(p, (alt, alt))
    verlauf = tmp_path / "verlauf" / "projekt"
    verlauf.mkdir(parents=True)
    (verlauf / f"{uuid_aktiv}.jsonl").write_text("{}")   # jünger als 7 Tage
    return temp


@pytest.mark.skipif(sys.platform != "win32" or PS is None, reason="PowerShell unter Windows noetig")
@pytest.mark.parametrize("ausfuehren", [False, True])
def test_b8_beispiel8_ps1_tmp_baum(monkeypatch, tmp_path, capsys, ausfuehren):
    # Fehler: der ps1-Zweig verwirft den Sitzungsschutz (aktive Einheit wird gelöscht) oder löscht im Probelauf.
    # Fängt nicht: den echten Temp-Ordner (nie berührt) und die loose-Datei-Zählung (gehört zu B3/E1).
    u_ruhend, u_aktiv = str(uuid.uuid4()), str(uuid.uuid4())
    temp = _baum(tmp_path, u_ruhend, u_aktiv)
    log = tmp_path / "logs" / "temp_aufraeumen.log"
    c1 = _c1(laufwerk=temp.drive.upper(), wurzel=temp.as_posix())
    _liste(monkeypatch, tmp_path, [c1])
    _gate(monkeypatch, True)
    echt = wo._kind
    aufrufe = []

    def kind(argv):
        if _ist_sperre(argv):
            return _SPERRE_OK       # FS-6: kein GitHub-Zugriff aus dem Test
        # Test-Naht (nicht Produktiv-Code): Verlauf-Wurzel und Protokoll auf tmp_path lenken.
        argv = list(argv) + ["-VerlaufWurzeln", str(tmp_path / "verlauf" / "*"), "-Protokoll", str(log)]
        aufrufe.append(argv)
        return echt(argv)

    monkeypatch.setattr(wo, "_kind", kind)
    rc, ausgabe = _lauf(capsys, "--json", *(["--ausfuehren"] if ausfuehren else []))
    assert rc == 0, ausgabe.out + ausgabe.err
    assert len(aufrufe) == 1 and _wert_nach(aufrufe[0], "-TempRoot") == str(temp).replace("/", "\\")
    assert ("-Ausfuehren" in aufrufe[0]) is ausfuehren
    ruhend = temp / "claude" / "hash1" / u_ruhend
    aktiv = temp / "claude" / "hash1" / u_aktiv
    assert aktiv.is_dir() and (aktiv / "unter" / "b.txt").exists()      # Sitzungsschutz in beiden Läufen
    teil = json.loads(ausgabe.out)
    if ausfuehren:
        assert not ruhend.exists()
        assert any(e["grund"] == "E1a-Temp-claude" and e["ort"] == "C1" for e in teil["geraeumt"])
    else:
        assert ruhend.is_dir() and (ruhend / "a.txt").exists()
        assert teil["geraeumt"] == []
        assert any(e["grund"] == "E1a-Temp-claude" and "Einheiten=1 " in e["detail"] for e in teil["melden"])
    assert log.exists()
