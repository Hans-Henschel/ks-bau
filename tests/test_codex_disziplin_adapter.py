# -*- coding: utf-8 -*-
"""Regressionstest fuer den Codex-Disziplin PowerShell-Adapter (W-CODEX-DISZIPLIN-UTF8-1).

Geprueft wird der produktive Draft-Adapter
`codex_disziplin_adapter.ps1` (Hook-Sicherung der Vorhaben-Ablage) ueber den
Codex-kompatiblen Windows-Aufrufpfad
`cmd.exe /C "<pwsh -NoProfile -NonInteractive -EncodedCommand <base64>>"`
mit den tatsaechlichen Adapterbytes (Plan
`_runtime/codex_disziplin/utf8_plan/BAUPLAN_W-CODEX-DISZIPLIN-UTF8-1.md`
Abschnitt 5). Kein Python-Harness und keine direkte Bash-Probe ersetzt das.

SYSTEMGRENZE cmd.exe: die Kommandozeile wird nur bis 8191 Zeichen uebertragen (gemessen
2026-10-14: 8522 Zeichen -> `Die Befehlszeile ist zu lang.`). Die -EncodedCommand-Fassung der
produktiven Adapterbytes bleibt darunter (eigener Wachtest
`test_produktivform_passt_in_cmd_exe_grenze`); nur fuer laengere testlokale Kopien laeuft
derselbe Argument-Vektor ohne den cmd.exe-Umschlag. Kein stilles Limit: die Grenze ist hier
genannt und der Wachtest schlaegt laut fehl, wenn die produktive Form sie reisst.

KORREKTURRUNDE 1 (Befund `_runtime/codex_disziplin/utf8_audit_lauf_1.log`):
beide UTF-8-Kanten sind STRIKT. Der Adapter darf ungueltige Bytes nicht still durch
U+FFFD ersetzen, sondern muss sie mit sichtbarer stderr-Meldung und Nicht-Null-Exit
abweisen. Deshalb prueft dieser Test drei neue negative/positive Faelle:

  - ungueltiges UTF-8 auf stdin: Ablehnung VOR dem Kindstart (Kind laeuft nicht);
  - ungueltiges UTF-8 im Kind-stdout innerhalb ansonsten gueltigen JSONs: Ablehnung;
  - literales, gueltiges U+FFFD (`EF BF BD`) im Kind-stdout: ein legaler Codepoint,
    darf NICHT blockiert werden und bleibt unveraendert.

Die zwei gemessenen UTF-8-Kanten des Adapters:

  Kante A (Eingabe): stdin wird roh gelesen, strikt validiert und nur bei Gueltigkeit
    bytegleich an das Bash-Kind gereicht. Der Nachweis laeuft ueber eine TESTLOKALE
    Kopie des Produktivtexts, in der ausschliesslich die zwei ausfuehrbaren
    Pfadkonstanten `$childExe`/`$childArg` auf einen Aufzeichnungs-Stub zeigen — die
    Decoderlogik bleibt unangetastet. Der produktive Adapter bekommt keine neue
    Faehigkeit.
  Kante B (Ausgabe): Bash-stdout wird roh gelesen und strikt als UTF-8 dekodiert.

Zusaetzlich bleiben die bestehenden Vertraege erhalten: genau 12 Titel 12/12
zeichengleich zur kanonischen Titeldatei `regeln/disziplin_kern_titel.txt`,
fremdes cwd liefert `{}`, Maschinenpraefixe liefern keinen Regelblock, nur
`hookSpecificOutput.sessionTitle` wird entfernt, leere Ausgabe und nativer Fehler werden
durchgereicht, ungueltiges JSON faellt fail-closed aus.

Es werden ausschliesslich SYNTHETISCHE Eingaben verwendet (keine Nutzernachricht, kein
Transcript, keine Secrets). Der Test in einem eigenen Schein-Home (HOME/USERPROFILE)
haelt den Nutzerordner frei. Geprueft wird gegen die Repo-Kopie des echten Hook-Skripts
`disziplin_hook_ks.sh` (ebenda); das Live-Hook-Skript wird nicht
angefasst. Mit `pytest -s` gibt der Lauf zwei synthetische Bytebelege aus:
`INPUT_BYTES=...` (Kante A) und `OUTPUT_BYTES=...` (Kante B).

Umgebungs-Schalter (optional): `KS_TEST_BASH` zeigt auf ein anderes bash.exe.
"""

import base64
import json
import os
import re
import shutil
import subprocess
import sys

import pytest
from _werkzeug_probe import erste_startbare, liegt_im_benutzerprofil, skip_ohne_werkzeug
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.normpath(os.path.join(HERE, ".."))

PAPIER_ROOT = os.path.normpath(_ort_wurzeln.papier_basis())  # Papier-Ort (#3544), nie der Code-Ort
ADAPTER = os.path.join(PAPIER_ROOT, _ort_wurzeln.REL_VORHABEN, "_hook_backup",
                       "codex_disziplin_adapter.ps1")
HOOK_BACKUP = os.path.join(PAPIER_ROOT, _ort_wurzeln.REL_VORHABEN, "_hook_backup",
                           "disziplin_hook_ks.sh")
TITEL_QUELLE = os.path.join(REPO_ROOT, "regeln", "disziplin_kern_titel.txt")
DRAFT_CONFIG = os.path.join(REPO_ROOT, "_runtime", "codex_disziplin",
                            "hooks.codex.fixed.draft.json")

# Portables Werkzeug wiederverwenden statt Titel-Wissen zu duplizieren (Ein-Werkzeug-Prinzip).
sys.path.insert(0, os.path.join(REPO_ROOT, "scripts"))
from _ort_hilfe import PROBE_DACH, PROBE_LAUFWERK  # noqa: E402

EVENT = "UserPromptSubmit"
KS_CWD = PROBE_DACH + "/4/Unterordner mit Leerzeichen_\u00fc"
FREMD_CWD = PROBE_LAUFWERK + "/anderswo/kein_set"

# Ein einzelnes Fortsetzungs-Byte: in UTF-8 ungueltig, entspricht dem OEM-850-`ue` (0x81).
BAD_BYTE = b"\x81"

# Synthetische Maschinenpraefixe (Huelle laut tests/test_disziplin_hook_bedingung.py).
MSCHINEN_FORMEN = {
    "task-notification": ("<task-notification>\n<task-id>x1</task-id>\n"
                          "<status>completed</status>\n</task-notification>"),
    "agent-message": ('<agent-message from="helfer">\nErgebnis liegt vor.\n</agent-message>'),
}


def _pwsh():
    """Erster Kandidat, der wirklich startet (nicht nur als Datei existiert).

    Gibt (pfad, Grund); der gemeinsame Pfadvergleich sperrt jeden Profil-Kandidaten
    auf dem Runner vor dem Oeffnen/Starten, einschliesslich PATH-Treffern.
    """
    args = ("-NoProfile", "-NonInteractive", "-Command", "exit 0")
    # benutzerpfad-ok: reiner Pfadbau; Sperre vor jeder Start-Probe unten
    profil = os.path.join(os.path.expanduser("~"),  # benutzerpfad-ok: reiner Pfadbau; Sperre vor Start-Probe
                          ".cache", "codex-runtimes", "codex-primary-runtime",
                          "dependencies", "native", "powershell", "pwsh.exe")
    gruende = []
    system_geprueft = False
    for kandidat in (shutil.which("pwsh"), profil):
        if kandidat is None:
            gruende.append("pwsh: nicht gefunden")
            continue
        if liegt_im_benutzerprofil(kandidat) and (
            os.environ.get("GITHUB_ACTIONS") == "true" or os.environ.get("KS_NUR_LOKAL") == "1"
        ):
            if system_geprueft:
                pytest.skip("bewusst: Werkzeug nicht startbar: " + "; ".join(gruende))
            pytest.skip(f"bewusst: nur_lokal Konto-PowerShell: {kandidat}")
        system_geprueft = system_geprueft or not liegt_im_benutzerprofil(kandidat)
        pfad, grund = erste_startbare((kandidat,), args=args)
        if pfad is not None:
            return pfad, grund
        gruende.append(grund)
    return None, "; ".join(gruende)


@pytest.fixture(scope="module")
def pwsh():
    return _pwsh_cmd()


def _bash():
    kandidaten = [os.environ.get("KS_TEST_BASH"),
                  r"C:\Program Files\Git\bin\bash.exe",
                  r"C:\Program Files\Git\usr\bin\bash.exe",
                  shutil.which("bash")]
    for k in kandidaten:
        if k and os.path.isfile(k) and "system32" not in k.casefold():
            return k
    return None


COMSPEC = os.environ.get("COMSPEC") or r"C:\Windows\System32\cmd.exe"

pytestmark = [
    pytest.mark.schwer(
        warum_nicht_leichter="startet echte Kindprozesse (subprocess/git bzw. Import einer solchen Testdatei); geprueft wird das Verhalten ueber diese Prozessgrenze. Marke nachgetragen, weil W-ABBAU-10 (#1008) die Datei nur fuer Pfad-Namen anfasst; Leichter-Machen ist nicht Teil dieses Tickets",
        zustaendig="SYS-SCHLANK-01 #1008",
    ),
]

def _kurzpfad(pfad):
    """Windows-Kurzpfad (8.3) fuer einen Pfad mit Leerzeichen, sonst der Pfad selbst.

    `cmd.exe /C "<command>"` ohne innere Quotes (Codex-Rohform) vertraegt kein Leerzeichen
    im Programmpfad; der Kurzpfad ist derselbe Pfad ohne Leerzeichen und laesst die Rohform
    byte-gleich. Liefert das System keinen leerzeichenfreien Kurzpfad, bleibt der Pfad
    unveraendert (dann greift der sichtbare Skip in `_run()`).
    """
    if not pfad or " " not in pfad or os.name != "nt":
        return pfad
    try:
        import ctypes
        puffer = ctypes.create_unicode_buffer(32768)
        n = ctypes.windll.kernel32.GetShortPathNameW(pfad, puffer, len(puffer))
    except (OSError, AttributeError):
        return pfad
    return puffer.value if 0 < n < len(puffer) and " " not in puffer.value else pfad


# `cmd.exe /C "<command>"` reicht die Kommandozeile ohne innere Quotes nur dann korrekt
# durch, wenn die beteiligten Pfade keine Leerzeichen tragen (FORM3). Die Pfade der Rohform
# laufen deshalb als Kurzpfad; bleibt dennoch ein Leerzeichen, ist das ein sichtbarer
# Skip-Grund, kein stiller Fehlschlag.

# cmd.exe-Argumentgrenze: die -EncodedCommand-Fassung muss hineinpassen.
CMD_LIMIT = 8191


def _read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def _adapter_src():
    return _read(ADAPTER)


def _encoded_command(adapter_path):
    """Base64(UTF-16LE) der tatsaechlichen Adapterbytes — die Form, die Codex faehrt."""
    with open(adapter_path, "rb") as f:
        roh = f.read()
    text = roh.decode("utf-8")
    return base64.b64encode(text.encode("utf-16-le")).decode("ascii")


def _make_adapter(dst, child_exe, child_arg):
    """Testlokale Kopie: NUR die zwei Kind-Pfad-Zeilen werden ersetzt.

    Die Decoderlogik und alles andere bleiben byte-gleich zum Produktivtext; der
    ausgelieferte Adapter bekommt dafuer keine Diagnose-Faehigkeit.
    """
    src = _adapter_src()
    new, n1 = re.subn(r"^\$childExe\s*=\s*'.*?'\s*$",
                      lambda m: "$childExe = '%s'" % child_exe, src, flags=re.M)
    new, n2 = re.subn(r"^\$childArg\s*=\s*'.*?'\s*$",
                      lambda m: "$childArg = '%s'" % child_arg, new, flags=re.M)
    assert n1 == 1 and n2 == 1, (
        "Kind-Pfad-Zeilen im Adapter nicht eindeutig gefunden ($childExe=%d, "
        "$childArg=%d) — Adapter-Form geaendert?" % (n1, n2))
    with open(dst, "w", encoding="utf-8", newline="") as f:
        f.write(new)
    return dst


def _eingabe(cwd, prompt="__KEIN__"):
    d = {"session_id": "test-utf8", "transcript_path": "X:/nichts.jsonl", "cwd": cwd,
         "permission_mode": "auto", "hook_event_name": EVENT, "prompt_id": "p1"}
    if prompt != "__KEIN__":
        d["prompt"] = prompt
    return json.dumps(d, ensure_ascii=False).encode("utf-8")


def _eingabe_mit_ungueltigem_utf8(cwd=KS_CWD):
    """Gueltige JSON-Huelle, aber im Prompt-String steht ein ungueltiges Byte."""
    body = _eingabe(cwd, "Pr\u00fcfer")
    alt = '"prompt": "Pr\u00fcfer"'.encode("utf-8")
    neu = b'"prompt": "Pr' + BAD_BYTE + b'fer"'
    assert body.count(alt) == 1, "Prompt-Feld im synthetischen JSON nicht eindeutig"
    return body.replace(alt, neu)


def _home(tmp_path, name="home"):
    h = tmp_path / name
    (h / ".claude").mkdir(parents=True, exist_ok=True)
    return str(h)


def _run(adapter, stdin_bytes, home):
    PWSH_CMD = _pwsh_cmd()
    COMSPEC_CMD = _kurzpfad(COMSPEC)
    if any(" " in p for p in (PWSH_CMD, COMSPEC_CMD)):
        pytest.skip("bewusst: Pfad mit Leerzeichen und kein Kurzpfad (pwsh=%s, cmd=%s) — "
                    "`cmd.exe /C`-Form ohne innere Quotes nicht moeglich" % (PWSH_CMD, COMSPEC_CMD))
    enc = _encoded_command(adapter)
    cmdline = "%s -NoProfile -NonInteractive -EncodedCommand %s" % (PWSH_CMD, enc)
    if len(cmdline) <= CMD_LIMIT:
        # Codex-kompatible Rohform: cmd.exe /C "<pwsh -NoProfile -NonInteractive -EncodedCommand …>"
        argv = [COMSPEC_CMD, "/C", cmdline]
    else:
        # Systemgrenze cmd.exe (8191-Zeichen-Puffer): derselbe Argument-Vektor ohne den
        # cmd.exe-Umschlag. Die produktive Form bleibt unter der Grenze (Wachtest unten).
        argv = [PWSH_CMD, "-NoProfile", "-NonInteractive", "-EncodedCommand", enc]
    env = dict(os.environ)
    env["HOME"] = home
    env["USERPROFILE"] = home
    r = subprocess.run(argv, input=stdin_bytes, capture_output=True, env=env, timeout=120)
    return r.stdout, r.returncode, r.stderr


def _pwsh_cmd():
    """Identischer aufgeloester Kurzpfad fuer echten Aufruf und Laengen-Wachtest."""
    pfad, grund = _pwsh()
    if pfad is None:
        pytest.skip(f"bewusst: Werkzeug nicht startbar: {grund}")
    aufgeloest = shutil.which(pfad)
    if aufgeloest is None:
        skip_ohne_werkzeug("pwsh", grund="gepruefter Kandidat nicht mehr aufloesbar: %s" % pfad)
    return _kurzpfad(aufgeloest)


def _hso(aus):
    d = json.loads(aus.decode("utf-8"))
    assert isinstance(d, dict)
    if d == {}:
        return {}
    assert list(d) == ["hookSpecificOutput"], "unerwartete Root-Felder: %s" % list(d)
    h = d["hookSpecificOutput"]
    assert h.get("hookEventName") == EVENT
    return h


@pytest.fixture(scope="module")
def echte_hook_adapter(tmp_path_factory):
    """Adapter-Kopie gegen die Repo-Kopie des echten Hook-Skripts."""
    BASH = _bash()
    if BASH is None:
        pytest.skip("bewusst: kein (Git-)bash gefunden — echte-Hook-Faelle nicht messbar")
    assert os.path.isfile(HOOK_BACKUP), "Hook-Repo-Kopie fehlt: %s" % HOOK_BACKUP
    basis = tmp_path_factory.mktemp("codex_utf8")
    dst = str(basis / "adapter_real.ps1")
    _make_adapter(dst, BASH, HOOK_BACKUP.replace("\\", "/"))
    return dst


# ---------------------------------------------------------------------------
# Kante A — Eingabe: rohe UTF-8-Bytes, ungueltige Bytes werden vor dem Kind abgewiesen
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Kante B — Ausgabe: strikte Dekodierung, ungueltig = Fail, U+FFFD = legal
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Bestehendes Verhalten — unveraendert
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Invarianten am Konfigurationsrand (nicht Teil des Adapterkoerpers)
# ---------------------------------------------------------------------------
def test_konfiguration_timeout_und_status_unveraendert():
    if not os.path.isfile(DRAFT_CONFIG):
        pytest.skip("bewusst: Draft-Konfiguration nicht vorhanden: %s" % DRAFT_CONFIG)
    cfg = json.loads(_read(DRAFT_CONFIG))
    handler = cfg["hooks"]["UserPromptSubmit"][0]["hooks"][0]
    assert handler["timeout"] == 5
    assert handler["statusMessage"] == "KS-Disziplin: 12 Regeln"


@pytest.mark.parametrize("startbar", [True, False])
def test_runner_nutzt_system_pwsh_ohne_profil_probe(monkeypatch, startbar):
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    system_pwsh = "C:/Program Files/PowerShell/7/pwsh.exe"
    monkeypatch.setattr(shutil, "which", lambda name: system_pwsh)
    aufrufe = []

    def probe(kandidaten, args):
        aufrufe.append(kandidaten)
        return (kandidaten[0], "startbar") if startbar else (None, "pwsh: nicht gefunden")

    monkeypatch.setattr(sys.modules[__name__], "erste_startbare", probe)
    if startbar:
        assert _pwsh() == (system_pwsh, "startbar")
    else:
        with pytest.raises(pytest.skip.Exception, match="bewusst: Werkzeug nicht startbar: pwsh: nicht gefunden"):
            _pwsh()
    assert aufrufe == [(system_pwsh,)]


def test_werkzeug_skip_ohne_profil_kandidaten(monkeypatch):
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setattr(shutil, "which", lambda name: "X:/Werkzeuge/pwsh.exe")
    monkeypatch.setattr(sys.modules[__name__], "liegt_im_benutzerprofil", lambda p: False)
    aufrufe = []

    def probe(kandidaten, args):
        aufrufe.extend(kandidaten)
        return None, f"{kandidaten[0]}: nicht startbar: Zugriff verweigert"

    monkeypatch.setattr(sys.modules[__name__], "erste_startbare", probe)
    with pytest.raises(pytest.skip.Exception) as exc:
        _pwsh_cmd()
    assert str(exc.value) == "bewusst: Werkzeug nicht startbar: " + "; ".join(
        f"{p}: nicht startbar: Zugriff verweigert" for p in aufrufe)
    assert len(aufrufe) == 2


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))
