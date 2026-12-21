"""Umzugs-Probe (W-KSBAU-8, Etappe 8.9, Abnahme A9, Ticket #3608).

Ein Wegwerf-Mini-System in tmp_path: Hauptordner mit .git, Hook und Vorlagen, zwei Arbeitsordner, zwei weitere
Eintraege (ausserhalb des Orts, halb kaputt = die "fremden" Verweise), eine Fremd-Probe mit eigenem Werkstueck-Eintrag
und ein erfundener Claude-Projekte-Ordner. Kein echtes System, kein Home, kein schtasks, kein Dienst (Export-Regel).
Die Skripte unter Test sind die des Repos (`--repo`).
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
from types import SimpleNamespace

import pytest

from scripts.start_hilfe import verborgen_kwargs
from scripts import ks_claude_verlauf as cv
from scripts import ks_ort_git as og
from scripts import ks_umzugs_probe as up

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Kopie, git-Schreiben in der Kopie, Hook-Lauf, Kindprozesse und Umgebungs-Bau laufen echt; Attrappen belegten das Zusammenspiel nicht",
    zustaendig="ticket-3608",
)

REPO = os.path.dirname(os.path.dirname(os.path.abspath(up.__file__)))
SKRIPT = os.path.join(REPO, "scripts", "ks_umzugs_probe.py")
_ID = ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]
ALLE_ZEILEN = ["S", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "10b", "O"]


def git(cwd, *args):
    # 120 s: bestehende Git-Testgrenze (ks_ort_git); ein Haenger wird rot.
    p = subprocess.run(["git", *_ID, *args], cwd=str(cwd), capture_output=True, text=True, env=og.git_umgebung(),
                       timeout=120, stdin=subprocess.DEVNULL, **verborgen_kwargs())
    assert p.returncode == 0, (args, p.stderr)
    return p


def baum_hash(ordner, ohne=()):
    h = {}
    for w, d, fs in os.walk(ordner):
        d[:] = [x for x in d if x not in ohne]
        for f in fs:
            p = os.path.join(w, f)
            with open(p, "rb") as fh:
                h[os.path.relpath(p, ordner)] = hashlib.sha256(fh.read()).hexdigest()
    return h


def baue_system(wurzel, vorlagen=None):
    """Echt-Stand der Mini-Welt; Rueckgabe: dict mit den Pfaden.

    V7 (Nachtrag Luecke 6 U1 #5029): die Wecker-Vorlagen kommen aus docs/worker, wo es liegt (kalter-stern);
    im Export ohne Papier-Ordner aus tests/fixtures/worker_vorlagen/docs/worker. `vorlagen` setzt die Quelle ausdruecklich.
    """
    if vorlagen is None:
        echt = os.path.join(REPO, "docs", "worker")
        vorlagen = echt if os.path.isdir(echt) else os.path.join(REPO, "tests", "fixtures", "worker_vorlagen", "docs", "worker")
    ort = wurzel / "orig_ort"
    haupt = ort / "Bau_System"
    haupt.mkdir(parents=True)
    git(haupt, "init", "-q", "-b", "main")
    (haupt / "scripts" / "githooks").mkdir(parents=True)
    (haupt / "scripts" / "githooks" / "commit-msg").write_text("#!/bin/sh\necho HOOK-LIEF >&2\nexit 0\n", newline="\n")
    (haupt / "scripts" / "hooks").mkdir()
    (haupt / "scripts" / "hooks" / "codex_user_einstieg.py").write_text("print('einstieg')\n")
    shutil.copytree(vorlagen, haupt / "docs" / "worker",
                    ignore=shutil.ignore_patterns("*.md"))
    (haupt / "a.txt").write_text("x")
    git(haupt, "add", "-A")
    git(haupt, "commit", "-q", "-m", "start")
    dach = ort / "Bau_System.worktrees"
    dach.mkdir()
    arbeit = []
    for n in ("a", "b"):
        git(haupt, "worktree", "add", "-q", str(dach / n), "-b", "t_" + n)
        arbeit.append(dach / n)
    extern = wurzel / "ausserhalb"
    extern.mkdir()
    git(haupt, "worktree", "add", "-q", str(extern / "c"), "-b", "t_c")          # Eintrag ausserhalb des Orts
    git(haupt, "worktree", "add", "-q", str(dach / "d"), "-b", "t_d")
    shutil.rmtree(dach / "d")                                                    # Eintrag mit fehlendem Ordner (prunable)
    git(haupt, "config", "core.hooksPath", (haupt / "scripts" / "githooks").as_posix())   # heute absolut, wie im Echt-System
    fremd = ort / "Bau_System.fremd" / "PROJ" / "_haupt"
    fremd.mkdir(parents=True)
    git(fremd, "init", "-q", "-b", "main")
    (fremd / "f.txt").write_text("f")
    git(fremd, "add", "-A")
    git(fremd, "commit", "-q", "-m", "f")
    git(fremd, "worktree", "add", "-q", str(fremd.parent / "w1"), "-b", "fw1")
    claude = wurzel / "claude"
    verlauf = claude / cv.kodiere(str(arbeit[0]))
    verlauf.mkdir(parents=True)
    (verlauf / "s.jsonl").write_bytes(b'{"cwd": "alt"}\n')
    # wiederherstellbare Zwischenspeicher im Hauptordner (untracked, nach dem Commit): die Probe-Kopie nimmt sie nicht mit
    (haupt / ".pytest_cache").mkdir()
    (haupt / ".pytest_cache" / "v").write_text("x")
    (haupt / "scripts" / "__pycache__").mkdir()
    (haupt / "scripts" / "__pycache__" / "m.pyc").write_bytes(b"\0")
    return {"ort": ort, "haupt": haupt, "arbeit": arbeit, "fremd": fremd, "extern_c": extern / "c", "claude": claude, "dach": dach}


def probe_args(s, w, extra=()):
    a = ["probe", "--wegwerf-ort", w, "--quelle-haupt", s["haupt"], "--alt-ort", s["ort"], "--repo", REPO,
         "--fremd-probe", s["fremd"], "--claude-projekte", s["claude"], "--venv-weg", "venv", "--json"]
    for x in s["arbeit"]:
        a += ["--arbeitsordner", x]
    return [str(x) for x in a + list(extra)]


def lauf(*args, **kw):
    return subprocess.run([sys.executable, SKRIPT, *map(str, args)], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", **kw, **verborgen_kwargs())


def zeilen_von(p):
    return {z["nr"]: z for z in json.loads(p.stdout)["zeilen"]}


@pytest.fixture(scope="module")
def lauf_gruen(tmp_path_factory):
    """EIN voller Probe-Lauf; die Tests lesen sein Ergebnis."""
    wurzel = tmp_path_factory.mktemp("probe_welt")
    s = baue_system(wurzel)
    vorher = {"haupt": baum_hash(s["haupt"]), "arbeit": [baum_hash(a) for a in s["arbeit"]],
              "extern_c": baum_hash(s["extern_c"]), "fremd": baum_hash(s["fremd"]), "claude": baum_hash(s["claude"]),
              "wurzel": sorted(os.listdir(wurzel))}
    w = wurzel / "wegwerf"
    p = lauf(*probe_args(s, w))
    nachher = {"haupt": baum_hash(s["haupt"]), "arbeit": [baum_hash(a) for a in s["arbeit"]],
               "extern_c": baum_hash(s["extern_c"]), "fremd": baum_hash(s["fremd"]), "claude": baum_hash(s["claude"]),
               "wurzel": sorted(os.listdir(wurzel))}
    return {"p": p, "s": s, "w": w, "vorher": vorher, "nachher": nachher, "wurzel": wurzel}


# --- Kopie, Sicherheits-Schritt, Original unberuehrt ------------------------------------------------


# --- Sicherheits-Schritt: ohne ihn kein git-Schreiben ----------------------------------------------


# --- Wegwerf-Ort, Ort-Pruefung ---------------------------------------------------------------------


def test_kopie_ueberschreibt_nie(tmp_path):
    (tmp_path / "ziel").mkdir()
    with pytest.raises(up.ProbeFehler, match="existiert schon"):
        up.kopiere_baum(str(tmp_path), str(tmp_path / "ziel"), str(tmp_path))
    with pytest.raises(up.ProbeFehler, match="nicht im Wegwerf-Ort"):
        up.kopiere_baum(str(tmp_path), str(tmp_path.parent / "draussen"), str(tmp_path))


# --- nachpruefen (nur lesend) -------------------------------------------------------------------

def _registriert(lauf_gruen, tmp_path, arbeits_alt=False):
    """Eine `schtasks /query /xml`-artige Ausgabe (UTF-16-Kopf, Zusatzfelder) aus der erzeugten Datei."""
    t = (lauf_gruen["w"] / "_probe" / "abgleich" / "aufgaben" / "pr-tag.task.xml").read_text(encoding="utf-8")
    t = t.replace('encoding="UTF-8"', 'encoding="UTF-16"')
    if arbeits_alt:
        t = t.replace(str(lauf_gruen["w"]).replace("/", "\\"), str(lauf_gruen["s"]["ort"]).replace("/", "\\"))
    f = tmp_path / ("registriert_alt.xml" if arbeits_alt else "registriert.xml")
    f.write_text(t, encoding="utf-8")
    return f


def _nach_args(lauf_gruen, *extra):
    return ["nachpruefen", "--wegwerf-ort", lauf_gruen["w"], "--prometheus-url", "http://127.0.0.1:1/", "--benutzer-zaehler", "aus",
            "--json", *extra]


def test_nachpruefen_ohne_vorherige_probe_bricht_laut_ab(tmp_path):
    p = lauf("nachpruefen", "--wegwerf-ort", tmp_path)
    assert p.returncode == 2 and "erst `probe`" in p.stderr


# --- Zeile (9): nur "ja" bei vollstaendiger Messung (Audit Bau 3, Gegenprobe des Pruefers) ----------------------

def _art9(name, status="gemessen", geprueft=3, treffer=0, k2_fehlt=0):
    return dict(art=name, status=status, geprueft=geprueft, treffer=treffer, k2_fehlt=k2_fehlt)


def _alle_gemessen():
    return [_art9(n) for n in up.ZEILE_9_ARTEN]


def test_zeile_9_ja_nur_bei_voller_messung():
    z = up.zeile_9_nachpruefen(_alle_gemessen())
    assert z["status"] == "ja" and z["zahl"] == 0


def test_zeile_9_nicht_messbar_mit_k2_fehlt_ist_nicht_ja():
    # Gegenprobe des Pruefers: fuenf Arten nicht messbar, geprueft 0, k2_fehlt 1 -> frueher faelschlich "ja"
    arten = [_art9(n, status="nicht messbar (Benutzer-PATH nicht lesbar)", geprueft=0, k2_fehlt=1) for n in up.ZEILE_9_ARTEN]
    z = up.zeile_9_nachpruefen(arten)
    assert z["status"] == "offen" and "benutzer_path" in z["text"] and "K2 fehlt" in z["text"]


def test_zeile_9_k2_fehlt_bei_gemessener_art_ist_nicht_ja():
    arten = _alle_gemessen()
    arten[2] = _art9("programm_orte", k2_fehlt=2)
    assert up.zeile_9_nachpruefen(arten)["status"] == "offen"


def test_zeile_9_fehlende_art_ist_nicht_ja():
    assert up.zeile_9_nachpruefen(_alle_gemessen()[:-1])["status"] == "offen"


def test_zeile_9_treffer_ist_nein_mit_zahl():
    arten = _alle_gemessen()
    arten[0] = _art9("benutzer_path", treffer=2)
    z = up.zeile_9_nachpruefen(arten)
    assert z["status"] == "nein" and z["zahl"] == 2


def test_zeile_9_ausgewiesen_leer_zaehlt_als_nachgewiesen():
    arten = _alle_gemessen()
    arten[4] = _art9("runner_sperrpfad", status=up.ab.NICHT_GESETZT, geprueft=0)
    z = up.zeile_9_nachpruefen(arten)
    assert z["status"] == "ja" and "runner_sperrpfad=0 leer" in z["text"]


# --- Audit Bau 3 Runde 2: Reihenfolge "pruefen -> erst dann schreiben" -------------------------------

def _spur(monkeypatch, treffer_bei=None):
    """Ersetzt die Werkzeugaufrufe `_git` und `zaehle_auf_original` durch protokollierende Huellen."""
    ereignisse = []
    echt_git, echt_zaehle = up._git, up.zaehle_auf_original

    def git_h(args, *a, **k):
        ereignisse.append(("git", tuple(args)))
        return echt_git(args, *a, **k)

    def zaehle_h(w, originale, ohne_hooks=False):
        z = echt_zaehle(w, originale, ohne_hooks)
        ereignisse.append(("pruefen", str(w)))
        if treffer_bei and treffer_bei in str(w):
            z = dict(z, alternates=1)
        return z

    monkeypatch.setattr(up, "_git", git_h)
    monkeypatch.setattr(up, "zaehle_auf_original", zaehle_h)
    return ereignisse


# --- Audit Runde 3: Zugangsdaten nie kopieren, XML-maskierter Ort ----------------------------------------

def test_kopie_laesst_zugangsdaten_und_konto_ordner_aus_und_nennt_sie(tmp_path):
    """Faengt: copytree ohne ignore= kopierte `.credentials.json`, `.env`, `.aws/config` in die Probe (Kern Halt 2)."""
    q = tmp_path / "q"
    (q / ".aws").mkdir(parents=True)
    (q / ".aws" / "config").write_text("GEHEIM")
    (q / "sub").mkdir()
    for n in (".credentials.json", ".env", "sub/token.json", "ok.txt"):
        (q / n).write_text("GEHEIM")
    w = tmp_path / "w"
    w.mkdir()
    up.AUSGELASSEN.clear()
    up.kopiere_baum(str(q), str(w / "k"), str(w))
    kopiert = sorted(os.path.relpath(os.path.join(d, f), w / "k").replace("\\", "/")
                     for d, _, fs in os.walk(w / "k") for f in fs)
    assert kopiert == ["ok.txt"]
    assert not (w / "k" / ".aws").exists()
    assert len(up.AUSGELASSEN) == 4 and all("GEHEIM" not in x for x in up.AUSGELASSEN)


def test_zeile_3_findet_ort_mit_kaufmaennischem_und_in_xml_maskierter_form(tmp_path):
    """Faengt: Suche nur nach der rohen Form meldete `X:/R&D` als "ohne neuen Ort", obwohl XML `R&amp;D` schreibt."""
    soll = "X:/R&D"
    (tmp_path / "aufgaben").mkdir()
    ort = up.oa.ort_win(soll)
    (tmp_path / "aufgaben" / "a.task.xml").write_text("<T><C>%s/x.py</C></T>" % up.xml_escape(ort), encoding="utf-8")
    z = up.zeile_3(str(tmp_path), soll, [])
    assert "ohne neuen Ort: 0" in z["text"]


# --- Audit-Einwand Schluesseldateien: dieselbe Erkennung fuer Zaehler und Kopierfilter ---------------------

SCHLUESSEL_NAMEN = ["server.key", "CLIENT.PEM", "a.pfx", "b.p12", "c.ppk", "db.kdbx", "id_rsa", "id_rsa.pub",
                    "id_ed25519", "id_ecdsa", "id_dsa", ".netrc", ".npmrc", ".pypirc", "my_token.txt", "App_Secret.md"]


def test_schluesseldateien_werden_weder_gelesen_noch_kopiert(tmp_path):
    """Faengt: Kopierfilter kannte `*.key`/`*.pem`/`id_ed25519` nicht -> Schluesselmaterial landete in der Wegwerf-Kopie."""
    q = tmp_path / "q"
    q.mkdir()
    for n in SCHLUESSEL_NAMEN + ["ok.txt"]:
        (q / n).write_text("GEHEIM")
        assert up.ab.darf_lesen(str(q / n), (".txt", ".md")) is (n == "ok.txt")
    w = tmp_path / "w"
    w.mkdir()
    up.AUSGELASSEN.clear()
    up.kopiere_baum(str(q), str(w / "k"), str(w))
    assert sorted(os.listdir(w / "k")) == ["ok.txt"]
    assert len(up.AUSGELASSEN) == len(SCHLUESSEL_NAMEN) and all("GEHEIM" not in x for x in up.AUSGELASSEN)


# --- Ueberwachung: Laufwerks-Filter und Command-Feld (Audit Bau 3, Runde 2) -----------------------------------

def _regeln(buchst):
    return 'expr: rate(x{volume=~"[%s]:"}[1m]) / (rate(y{volume=~"[%s]:"}[1m]) > 0)\n' % (buchst, buchst)


def _soll_rule_files(tmp_path):
    f = tmp_path / "soll_rule_files.yml"
    f.write_text("rule_files:\n  - 'D:/probe/ueberwachung/ks_gruppen.rules.yml'\n", encoding="utf-8")
    return str(f)


def test_ueberwachung_rot_vor_erzeugen_gruen_danach_bei_soll_ort_d(tmp_path):
    """Faengt: `pruefe_ueberwachung` meldete ok, obwohl die geladene Regeldatei noch `[CG]:` filterte (Soll-Ort D:/probe)."""
    konfig = "rule_files:\n  - 'D:/probe/ueberwachung/ks_gruppen.rules.yml'\n"
    alt = up.pruefe_ueberwachung(konfig, _soll_rule_files(tmp_path), "D:/probe", lies=lambda p: _regeln("CG"))
    neu = up.pruefe_ueberwachung(konfig, _soll_rule_files(tmp_path), "D:/probe", lies=lambda p: _regeln("CD"))
    assert alt["ok"] is False and "ohne Laufwerk(e) CD: 2" in alt["text"]
    assert neu["ok"] is True, neu["text"]


def test_ueberwachung_unlesbare_regeldatei_ist_nicht_ok(tmp_path):
    konfig = "rule_files:\n  - 'D:/probe/ueberwachung/ks_gruppen.rules.yml'\n"
    r = up.pruefe_ueberwachung(konfig, _soll_rule_files(tmp_path), "D:/probe", lies=lambda p: None)
    assert r["ok"] is False and "nicht lesbar: 1" in r["text"]


def _aufgabe_xml(cmd):
    return ("<Task><Actions><Exec><Command>%s</Command><Arguments>-B x.py</Arguments>"
            "<WorkingDirectory>D:/probe/Bau_System</WorkingDirectory></Exec></Actions></Task>" % cmd)


def test_aufgabe_command_mit_interpreter_pfad_gilt_als_eingesetzt(tmp_path):
    """Faengt: `Command` wurde woertlich verglichen; der in der Anleitung eingesetzte `C:/Python/pythonw.exe` war rot."""
    soll = tmp_path / "t.task.xml"
    soll.write_text(_aufgabe_xml("pythonw.exe"), encoding="utf-8")
    assert up.pruefe_aufgabe(_aufgabe_xml("C:/Python/pythonw.exe"), str(soll))["ok"] is True
    assert up.pruefe_aufgabe(_aufgabe_xml("C:/Python/python.exe"), str(soll))["ok"] is False
    r = up.pruefe_aufgabe(_aufgabe_xml("pythonw.exe").replace("D:/probe", "E:/alt"), str(soll))
    assert r["ok"] is False and "WorkingDirectory" in r["text"]


def test_arguments_behalten_gross_klein_nur_pfad_teile_werden_normalisiert(tmp_path):
    """Faengt: `Arguments` wurde komplett kleingeschrieben verglichen; `-B x.py` galt als gleich `-b x.py` (anderes Python-Flag)."""
    soll = tmp_path / "t.task.xml"
    soll.write_text(_aufgabe_xml("pythonw.exe"), encoding="utf-8")
    assert up.pruefe_aufgabe(_aufgabe_xml("pythonw.exe").replace("-B x.py", "-b x.py"), str(soll))["ok"] is False
    assert up.pruefe_aufgabe(_aufgabe_xml("pythonw.exe"), str(soll))["ok"] is True
    pfad_soll = tmp_path / "p.task.xml"
    pfad_soll.write_text(_aufgabe_xml("pythonw.exe").replace("-B x.py", r"-B C:\X\y.py"), encoding="utf-8")
    assert up.pruefe_aufgabe(_aufgabe_xml("pythonw.exe").replace("-B x.py", "-B c:/x/y.py"), str(pfad_soll))["ok"] is True
    assert up.pruefe_aufgabe(_aufgabe_xml("pythonw.exe").replace("-B x.py", "-b c:/x/y.py"), str(pfad_soll))["ok"] is False


def test_arguments_anfuehrungszeichen_bestimmen_die_argumentgrenzen(tmp_path):
    """Faengt: Anfuehrungszeichen wurden entfernt und alles wieder zu einem Text verbunden; `-B "C:/KS Ort/start.py"`
    (ein Pfad) galt als gleich `-B C:/KS Ort/start.py` (drei Argumente, Programmaufruf kaputt)."""
    soll = tmp_path / "q.task.xml"
    soll.write_text(_aufgabe_xml("pythonw.exe").replace("-B x.py", '-B "C:/KS Ort/start.py"'), encoding="utf-8")
    ohne = _aufgabe_xml("pythonw.exe").replace("-B x.py", "-B C:/KS Ort/start.py")
    mit = _aufgabe_xml("pythonw.exe").replace("-B x.py", '-B "c:\\ks ort\\start.py"')
    assert up.pruefe_aufgabe(ohne, str(soll))["ok"] is False
    assert up.pruefe_aufgabe(mit, str(soll))["ok"] is True


# --- Audit (letzter Einwand): hooksPath der Fremd-Kopie, Zugriffssperre per icacls ------------------------


def test_zaehlung_zaehlt_hookspath_der_fremd_kopie_voll(tmp_path):
    g = tmp_path / "k" / ".git"
    g.mkdir(parents=True)
    (g / "config").write_text("[core]\n\thooksPath = X:/alt/Bau_System/scripts/githooks\n", encoding="utf-8")
    assert up.zaehle_auf_original(str(tmp_path / "k"), ["X:/alt"], ohne_hooks=False)["config"] == 1
    assert up.zaehle_auf_original(str(tmp_path / "k"), ["X:/alt"], ohne_hooks=True)["config"] == 0


ICACLS_MIT = ("D:/probe NT AUTHORITY\\NETWORK SERVICE:(OI)(CI)(DENY)(W)\n"
              "            BUILTIN\\Administrators:(OI)(CI)(F)\n\nErfolgreich verarbeitet")
ICACLS_OHNE = "D:/probe BUILTIN\\Administrators:(OI)(CI)(F)\n            NT AUTHORITY\\SYSTEM:(OI)(CI)(F)\n"


def test_sperre_ja_nur_mit_deny_eintrag_fuer_den_runner_dienst():
    """Faengt: ein Allow-Eintrag `(F)` oder ein Deny ohne Schreibrecht galt als Sperre."""
    assert up.pruefe_sperre(ICACLS_MIT)["ok"] is True
    assert up.pruefe_sperre(ICACLS_OHNE)["ok"] is False
    assert up.pruefe_sperre("NT AUTHORITY\\NETWORK SERVICE:(OI)(CI)(DENY)(RX)")["ok"] is False
    assert up.pruefe_sperre("BUILTIN\\Users:(DENY)(W)")["ok"] is False          # anderes Konto


def test_sperre_sprachneutral_deutsch_und_englisch_ueber_die_sid():
    """Faengt: Nachpruefung kannte nur `NETWORK SERVICE` und meldete den deutschen Deny-Eintrag als offen."""
    namen = up._RUNNER_NAMEN
    de = "D:/probe NT-AUTORIT\ufffdT\\Netzwerkdienst:(OI)(CI)(DENY)(W)\n  BUILTIN\\Administratoren:(OI)(CI)(F)\n"
    en = "D:/probe NT AUTHORITY\\NETWORK SERVICE:(OI)(CI)(DENY)(W)\n"
    assert up.pruefe_sperre(de, namen)["ok"] is True
    assert up.pruefe_sperre(en, namen)["ok"] is True
    assert up.pruefe_sperre("D:/probe *S-1-5-20:(OI)(CI)(DENY)(W)", namen)["ok"] is True
    assert up.pruefe_sperre("D:/probe NT-AUTORIT\ufffdT\\Netzwerkdienst:(OI)(CI)(M)", namen)["ok"] is False   # Allow
    assert up.pruefe_sperre("D:/probe BUILTIN\\Benutzer:(DENY)(W)", namen)["ok"] is False


def test_handgriff_nennt_das_runner_konto_nur_als_sid():
    """Faengt: Handgriff mit englischem Kontonamen, der auf deutschem Windows nicht aufloest."""
    from scripts import ks_ort_abgleich as ka
    text = ka.runner_sperrpfad_text("D:/probe")
    assert "/deny '*S-1-5-20:(OI)(CI)W'" in text
    assert "NETWORK SERVICE'" not in text


def test_handgriff_laeuft_in_powershell_und_icacls_bekommt_das_argument_unveraendert(tmp_path):
    """Faengt: ungezitiertes `*S-1-5-20:(OI)(CI)W` -> PowerShell wertet `(OI)` als Befehl aus (CommandNotFound, Exit 1).
    Die Variable wird nicht gesetzt: die Setz-Zeile wird fuer den Lauf entfernt (Rechner-Umgebung bleibt unberuehrt)."""
    import shutil
    import subprocess
    from scripts import ks_ort_abgleich as ka
    ps = shutil.which("powershell") or shutil.which("pwsh")
    if not ps:
        pytest.fail("keine PowerShell gefunden; der Test braucht sie (nicht ueberspringen)")
    zeilen = [z for z in ka.runner_sperrpfad_text("D:/probe").splitlines() if "SetEnvironmentVariable" not in z]
    skript = tmp_path / "h.ps1"
    skript.write_text("function icacls { Write-Output ('ARGS=' + ($args -join '|')) }\n" + "\n".join(zeilen) + "\n",
                      encoding="utf-8")
    r = subprocess.run([ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(skript)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120, **verborgen_kwargs())
    assert r.returncode == 0, r.stderr
    assert "ARGS=" in r.stdout and "/deny|*S-1-5-20:(OI)(CI)W" in r.stdout


def test_schreibpfad_pruefung_lehnt_pfade_ausserhalb_des_wegwerf_orts_ab(tmp_path):
    """Fehler, den nur dieser Test faengt: Schreiben (z. B. `gitdir`) ausserhalb des Wegwerf-Orts."""
    w = tmp_path / "w"
    w.mkdir()
    (tmp_path / "fremd.txt").write_text("x")
    assert up.pruefe_schreibpfad(str(w / "a"), str(w)) == str(w / "a")
    with pytest.raises(up.ProbeFehler):
        up.pruefe_schreibpfad(str(tmp_path / "fremd.txt"), str(w))
    with pytest.raises(up.ProbeFehler):
        up._schreibe_zeile(str(tmp_path / "fremd.txt"), "y", str(w))
    assert (tmp_path / "fremd.txt").read_text() == "x"


def test_kopie_laesst_symbolische_links_aus_und_zaehlt_sie(tmp_path, monkeypatch):
    """Fehler, den nur dieser Test faengt: Links werden kopiert/verfolgt (`symlinks=True`)."""
    q = tmp_path / "q"
    q.mkdir()
    (q / "a.txt").write_text("a")
    (q / "link").write_text("l")
    w = tmp_path / "w"
    w.mkdir()
    echt = os.path.islink
    monkeypatch.setattr(os.path, "islink", lambda p: os.path.basename(p) == "link" or echt(p))
    up.LINKS_AUSGELASSEN.clear()
    up.kopiere_baum(str(q), str(w / "k"), str(w))
    assert (w / "k" / "a.txt").exists() and not (w / "k" / "link").exists()
    assert len(up.LINKS_AUSGELASSEN) == 1


def test_zeile_6_rot_wenn_das_rezept_scheitert(tmp_path):
    """Fehler, den nur dieser Test faengt: Zeile 6 „ja“ ohne Rezept-Lauf mit Installation (fehlende Anforderungs-Datei)."""
    u = up.baue_umgebung(str(tmp_path), "auto", str(tmp_path / "gibt-es-nicht.txt"))
    assert u["ok"] is False


# --- Audit (letzter Einwand): wirksamer Sperrpfad wie im Workflow ---------------------------------


# --- Probe-Korrekturen (Ticket #3608, Probelauf 2026-12-08): Zwischenspeicher, Umgebungs-Zwischenspeicher im Wegwerf-Ort ----

def _unlesbar(monkeypatch, namen):
    """Wie Windows-Zugriff verweigert (WinError 5): das Lesen des Verzeichnisses mit einem der Namen scheitert."""
    echt = os.scandir

    def scandir(pfad="."):
        if os.path.basename(os.fspath(pfad)) in namen:
            raise PermissionError(13, "Zugriff verweigert", os.fspath(pfad))
        return echt(pfad)
    monkeypatch.setattr(os, "scandir", scandir)


@pytest.mark.parametrize("name", [".pytest_cache", "__pycache__", ".mypy_cache", ".ruff_cache", ".hypothesis"])
def test_unlesbarer_zwischenspeicher_in_der_quelle_bricht_die_kopie_nicht_ab_und_wird_gezaehlt(tmp_path, monkeypatch, name):
    """Fehler, den nur dieser Test faengt: ein unlesbarer `.pytest_cache` im Hauptordner liess die ganze Probe-Kopie mit
    [WinError 5] abbrechen (echter Probelauf 2026-12-08)."""
    q = tmp_path / "q"
    (q / "sub" / name).mkdir(parents=True)
    (q / "sub" / name / "x").write_text("x")
    (q / "ok.txt").write_text("ok")
    w = tmp_path / "w"
    w.mkdir()
    _unlesbar(monkeypatch, {name})
    up.ZWISCHENSPEICHER_AUSGELASSEN.clear()
    up.kopiere_baum(str(q), str(w / "k"), str(w))
    assert (w / "k" / "ok.txt").exists() and not (w / "k" / "sub" / name).exists()
    assert len(up.ZWISCHENSPEICHER_AUSGELASSEN) == 1


def test_unlesbare_nicht_zwischenspeicher_datei_bricht_ab_mit_pfad_und_zahl(tmp_path, monkeypatch):
    """Fehler, den nur dieser Test faengt: eine echte Datei wird beim Kopieren still uebersprungen statt laut gemeldet."""
    q = tmp_path / "q"
    q.mkdir()
    (q / "unlesbar.dat").write_text("x")
    (q / "ok.txt").write_text("ok")
    w = tmp_path / "w"
    w.mkdir()
    echt = shutil.copy2

    def copy2(src, dst, **kw):
        if os.path.basename(src) == "unlesbar.dat":
            raise PermissionError(13, "Zugriff verweigert", os.fspath(src))
        return echt(src, dst, **kw)
    monkeypatch.setattr(shutil, "copy2", copy2)
    with pytest.raises(up.ProbeFehler) as e:
        up.kopiere_baum(str(q), str(w / "k"), str(w))
    assert "unlesbar.dat" in str(e.value) and "1 Datei(en)" in str(e.value)


def test_umgebung_bauen_setzt_zwischenspeicher_und_temp_unter_den_wegwerf_ort(tmp_path, monkeypatch):
    """Fehler, den nur dieser Test faengt: `uv`/`pip` schrieben in den Zwischenspeicher und TEMP des Benutzers (ausserhalb
    des Wegwerf-Orts)."""
    req = tmp_path / "req.txt"
    req.write_text("")
    gesehen = []

    class Fertig:
        returncode = 1
        stdout = stderr = ""

    def fake(argv, **kw):
        gesehen.append(kw.get("env"))
        return Fertig()
    monkeypatch.setattr(up.subprocess, "run", fake)
    monkeypatch.setattr(up.shutil, "which", lambda n: "ps" if n in ("pwsh", "powershell") else None)
    wurzel = tmp_path / "w"
    wurzel.mkdir()
    up.baue_umgebung(str(wurzel), "auto", str(req))
    env = gesehen[0]
    for var in ("UV_CACHE_DIR", "PIP_CACHE_DIR", "TEMP", "TMP"):
        assert up._unter(env[var], str(wurzel / "_cache")) and os.path.isdir(env[var]), var


# Betroffene Stellen und Abhaengigkeiten (Audit-Nachbesserung 6.1):
# oa._install_schutz -> Plan.ableitung["hauptordner"]; up.probe -> lokales
# bare-Repo -> oa.main/installierte_pruefen -> zeile_1_2. Beide Testdateien,
# Doku 11v/11x. Weitere Konfiguration, Hooks, Kern, neue Schalter: leer.
# Gefangener Fehler: Die Umzugs-Probe klont die installierte Kopie heute aus dem Netz.
def test_t61_7_probe_nutzt_lokales_bare_repo_und_pruefen_rc_0(tmp_path, monkeypatch, capsys):
    """Audit 3: lauf_gruen prueft bisher nicht gezielt Herkunft und rc der Zeile 1.

    Fremdprozesse am Abgleich-Einstieg werden im Prozess gefahren; andere
    Probe-Zeilen und Paketinstallation liegen ausserhalb dieser Testgrenze.
    """
    s = baue_system(tmp_path)
    repo = tmp_path / "vorlagen"
    shutil.copytree(os.path.join(REPO, "tests", "fixtures", "worker_vorlagen"), repo)
    (repo / "scripts").mkdir()
    shutil.copy(os.path.join(REPO, "scripts", "codex_haken_einrichten.py"), repo / "scripts")
    shutil.copy(os.path.join(REPO, "utils.py"), repo)
    prom = repo / up.oa.PROM_REGELN_REL
    prom.parent.mkdir(parents=True)
    shutil.copy(os.path.join(REPO, up.oa.PROM_REGELN_REL), prom)
    w = tmp_path / "wegwerf"
    gesehen = []

    def kind(skript, args, env):
        assert "--ks-bau-url" in args, "Netz-Klon: --ks-bau-url fehlt"
        quelle = args[args.index("--ks-bau-url") + 1]
        assert up._unter(quelle, str(w)) and os.path.isdir(quelle)
        assert git(quelle, "rev-parse", "--is-bare-repository").stdout.strip() == "true"
        for name in ("scripts", "agents"):
            assert git(quelle, "ls-tree", "--name-only", "main", name).stdout.strip() == name
        rc = up.oa.main(args)
        out = capsys.readouterr().out
        gesehen.append((args[0], rc, quelle))
        return SimpleNamespace(returncode=rc, stdout=out, stderr="")

    monkeypatch.setattr(up, "_kind", kind)
    monkeypatch.setattr(up, "baue_umgebung", lambda *a: {"ok": True, "text": "ausserhalb Testgrenze"})
    for nr in ("3", "4", "7", "8", "9", "10", "10b"):
        monkeypatch.setattr(up, "zeile_" + nr, lambda *a, nr=nr: up._zeile(nr, True, 0, "ausserhalb Testgrenze"))
    monkeypatch.setattr(up, "zeile_5", lambda *a: (up._zeile("5", True, 0, "ausserhalb Testgrenze"), {}))
    args = SimpleNamespace(quelle_haupt=str(s["haupt"]), alt_ort=[str(s["ort"])], repo=str(repo),
                           arbeitsordner=list(map(str, s["arbeit"])), fremd_probe=str(s["fremd"]),
                           wegwerf_ort=str(w), venv_weg="venv", claude_projekte=str(s["claude"]))
    zeilen, _ = up.probe(args)
    assert [(modus, rc) for modus, rc, _ in gesehen] == [("anwenden", 0), ("pruefen", 0)]
    assert gesehen[0][2] == gesehen[1][2]
    z1 = next(z for z in zeilen if z["nr"] == "1")
    assert z1["status"] == "ja" and "pruefen rc=0" in z1["text"], z1
    kopie = w / up.wurzeln.INSTALLIERT_NAME
    assert git(kopie, "remote", "get-url", "origin").stdout.strip() == gesehen[0][2]
