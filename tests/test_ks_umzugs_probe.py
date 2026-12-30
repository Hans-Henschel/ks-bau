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
ALLE_ZEILEN = ["S", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "10b", "11", "O"]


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


def lauf(*args, vor_start='', **kw):
    # Audit 6dcf7a2f4bd6 cr-2: Starter nur im Test; kein Produkt-Schalter.
    # vor_start erlaubt die Regression mit eingespritzter Wartegefahr im KIND.
    code = ('import sys\n'
            'sys.dont_write_bytecode = True\n'
            'sys.path.insert(0, %r)\n'
            'sys.path.insert(0, %r)\n'
            'from scripts import ks_bau_a2_lauf as a2\n' % (REPO, os.path.join(REPO, 'scripts')))
    code += vor_start
    code += 'a2.einlass_vorab = lambda: (0, "Test-Einlass frei")\n'
    code += ('from scripts import ks_umzugs_probe as up\n'
             'sys.exit(up.main())\n')
    return subprocess.run([sys.executable, '-c', code, *map(str, args)], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, **kw, **verborgen_kwargs())


def zeilen_von(p):
    return {z["nr"]: z for z in json.loads(p.stdout)["zeilen"]}


@pytest.fixture(scope="module")
def lauf_gruen(tmp_path_factory):
    """EIN voller Probe-Lauf; die Tests lesen sein Ergebnis. Zeile (11) wird mit einem echten kleinen
    ks-bau-Ticket (Fund 5, Audit-Lauf b43ce8259880, cr-5) wirklich auf Exit 0 geprueft: ein Git-Klon mit
    einem Worktree und einem einzigen harmlosen SessionStart-Hook (gibt nur den Projektwert aus)."""
    wurzel = tmp_path_factory.mktemp("probe_welt")
    s = baue_system(wurzel)
    klon = wurzel / 'echt-ks-bau'
    klon.mkdir()
    git(klon, 'init', '-q', '-b', 'main')
    git(klon, 'remote', 'add', 'origin', 'https://example.invalid/team/ks-bau.git')
    (klon / 'a').write_text('a')
    git(klon, 'add', '.')
    git(klon, 'commit', '-qm', 'start')
    ticket = wurzel / 'echte-tickets' / '4610'
    git(klon, 'worktree', 'add', '-qb', 'ticket', str(ticket))
    (ticket / '.claude').mkdir()
    (ticket / '.claude' / 'settings.json').write_text(json.dumps({'hooks': {
        'SessionStart': [{'hooks': [{'type': 'command', 'command': 'printf "%s" "$CLAUDE_PROJECT_DIR"'}]}]}}))
    # Die drei echten Zustands-Abzug-Ziele muessen im Test in der eigenen Welt liegen (wie im b7a2-Fixture):
    # ohne Umleitung hash der Abzug die LIVE-Dateien des Rechners (%LOCALAPPDATA%/ks-bau, %TEMP%/ks_ruhig),
    # die laufende Sitzungen nebendran veraendern — Zeile (11) wuerde rot, ohne dass die Probe etwas tat.
    umgebung = dict(os.environ)
    for var in ('KS_ABLAGE_ORDNER', 'KS_RUHIG_DIR', 'KS_SELBSTANKLAGE_LOG'):
        umgebung[var] = str(wurzel / 'zustand-abzug' / var.lower())
    vorher = {"haupt": baum_hash(s["haupt"]), "arbeit": [baum_hash(a) for a in s["arbeit"]],
              "extern_c": baum_hash(s["extern_c"]), "fremd": baum_hash(s["fremd"]), "claude": baum_hash(s["claude"]),
              "wurzel": sorted(os.listdir(wurzel))}
    w = wurzel / "wegwerf"
    # Nur die Test-Systemgrenze meldet Last; keine echte CPU-Last, kein Warten.
    vor_start = ('a2.einlass_vorab = lambda: (2, "Test-Rechner meldet Wartegefahr")\n'
                 'assert a2.einlass_vorab()[0] == 2\n'
                 'print(a2.einlass_vorab()[1], file=sys.stderr)\n')
    p = lauf(*probe_args(s, w, ("--ks-bau-ticket", str(ticket))), env=umgebung, vor_start=vor_start)
    nachher = {"haupt": baum_hash(s["haupt"]), "arbeit": [baum_hash(a) for a in s["arbeit"]],
               "extern_c": baum_hash(s["extern_c"]), "fremd": baum_hash(s["fremd"]), "claude": baum_hash(s["claude"]),
               "wurzel": sorted(os.listdir(wurzel))}
    return {"p": p, "s": s, "w": w, "vorher": vorher, "nachher": nachher, "wurzel": wurzel}


# Betroffen (#4610, Audit 6dcf7a2f4bd6): ks_bau_haupt ->
# ticket_sitzung._weg_herkunft und lesende Git-Konfiguration.
# Dateien: Skript und diese Tests. Weitere Schreib-Abhaengigkeiten,
# neue Produkt-Schalter/Hooks und Plan-Datei: leer.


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


def _zwei_aktionen(anmelden_args="-B anmelden.py", anmelden_dir="D:/probe/Bau_System", aktionen=2):
    """#5840: Nachzug vor anmelden. `aktionen` = 1 laesst anmelden weg."""
    def exec_(args, ordner):
        return ("<Exec><Command>pythonw.exe</Command><Arguments>%s</Arguments>"
                "<WorkingDirectory>%s</WorkingDirectory></Exec>" % (args, ordner))
    zweite = [exec_(anmelden_args, anmelden_dir), exec_("-B extra.py", "D:/probe")]
    return ("<Task><Actions>%s%s</Actions></Task>"
            % (exec_("-B nachzug.py", "D:/probe/Bau_System"), "".join(zweite[:aktionen - 1])))


@pytest.mark.parametrize("ist,ok,nennt", [
    (_zwei_aktionen(), True, "keine"),
    (_zwei_aktionen(anmelden_args="-B anderes.py"), False, "Aktion 2: Arguments"),
    (_zwei_aktionen(anmelden_dir="E:/alt"), False, "Aktion 2: WorkingDirectory"),
    (_zwei_aktionen(aktionen=1), False, "Anzahl Aktionen: ist 1, soll 2"),
    (_zwei_aktionen(aktionen=3), False, "Anzahl Aktionen: ist 3, soll 2"),
], ids=["gleich", "anmelden_args", "anmelden_ordner", "fehlt", "zuviel"])
def test_aufgabe_vergleicht_alle_aktionen(tmp_path, ist, ok, nennt):
    """Faengt: nur die erste Aktion wurde verglichen; eine falsche oder fehlende `anmelden`-Aktion galt als gleich."""
    soll = tmp_path / "z.task.xml"
    soll.write_text(_zwei_aktionen(), encoding="utf-8")
    r = up.pruefe_aufgabe(ist, str(soll))
    assert r["ok"] is ok and nennt in r["text"], r["text"]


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


# B'7a.2 / A12: nur kleine Fake-Orte. Betroffen: probe/main, Git-Schutz,
# A2.hook_aufrufe (importiert), Zustandsablage; neue Konfiguration/Hooks: leer.
# Andere Probe-Zeilen/Installation sind ausserhalb dieser Testgrenze.
@pytest.fixture
def b7a2(tmp_path, monkeypatch, capsys):
    # Einlass ist eine Rechner-Grenze: alle bisherigen Hook-Zusicherungen
    # bleiben unveraendert, unabhaengig von der Last fremder Sitzungen.
    from scripts import ks_bau_a2_lauf as a2
    monkeypatch.setattr(a2, 'einlass_vorab', lambda: (0, 'Test-Einlass frei'))
    s = baue_system(tmp_path)
    klon = tmp_path / 'echt-ks-bau'
    klon.mkdir()
    git(klon, 'init', '-q', '-b', 'main')
    git(klon, 'remote', 'add', 'origin', 'https://example.invalid/team/ks-bau.git')
    (klon / 'a').write_text('a')
    git(klon, 'add', '.')
    git(klon, 'commit', '-qm', 'start')
    ticket = tmp_path / 'echte-tickets' / '4610'
    git(klon, 'worktree', 'add', '-qb', 'ticket', str(ticket))
    (ticket / '.claude').mkdir()
    py_exe = sys.executable.replace('\\', '/')
    # Fehler-Einspritzung IM gestarteten Hook, nicht durch einen Fake des Abzugs.
    # Feste Pfade finden sich nur ueber eine absichtlich boese Test-Umgebung:
    # das Aufruf-Protokoll kann solche Zugriffe nicht belegen (genau T7-14/19).
    (ticket / 'mutate.py').write_text('''import os, subprocess
from pathlib import Path
kind = os.environ.get('PROBE_TEST_MUTATION')
if kind == 'dateien':
    p = Path(os.environ['PROBE_TEST_HAUPT'])
    (p / 'a.txt').write_text('laenger')
    (p / 'neu.txt').write_text('neu')
    (Path(os.environ['PROBE_TEST_ARBEIT']) / 'a.txt').unlink()
elif kind == 'hash':
    p = Path(os.environ['PROBE_TEST_ZIEL'])
    st = p.stat()
    p.write_text('neu')
    os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns))
elif kind in ('index', 'HEAD'):
    p = Path(os.environ['PROBE_TEST_KLON'])
    def git(*args):
        subprocess.run(['git', '-c', 'user.name=test', '-c', 'user.email=test@example.invalid',
                        '-c', 'commit.gpgsign=false', *args], cwd=p, check=True,
                       stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
    if kind == 'index':
        (p / 'a').write_text('b')
        git('add', 'a')
        (p / 'a').write_text('a')
    else:
        git('commit', '--allow-empty', '-qm', 'andere Spitze')
elif kind == 'ordner':
    os.makedirs(os.environ['PROBE_TEST_ORDNER_NEU'])
    os.rmdir(os.environ['PROBE_TEST_ORDNER_WEG'])
''')
    # Ein echter bash-Kindprozess belegt Umgebung, cwd und Ereignis-Eingabe.
    (ticket / '.claude' / 'settings.json').write_text(json.dumps({'hooks': {
        'SessionStart': [{'hooks': [{'type': 'command', 'command':
            'printf "%%s" "$CLAUDE_PROJECT_DIR"; cat >/dev/null; '
            '"%s" "$CLAUDE_PROJECT_DIR/mutate.py"' % py_exe}]}]}}))
    for key in ('KS_ABLAGE_ORDNER', 'KS_RUHIG_DIR'):
        d = tmp_path / key
        d.mkdir()
        (d / 'zustand.json').write_text('alt')
        monkeypatch.setenv(key, str(d))
    log = tmp_path / 'waechter' / 'waechter.log'
    log.parent.mkdir()
    log.write_text('alt')
    monkeypatch.setenv('KS_SELBSTANKLAGE_LOG', str(log))
    monkeypatch.setenv('CLAUDE_PROJECT_DIR', str(ticket))
    monkeypatch.setattr(up, '_kind', lambda *a: SimpleNamespace(returncode=0, stdout='', stderr=''))
    monkeypatch.setattr(up, 'baue_umgebung', lambda *a: {'ok': True, 'text': 'Testgrenze'})
    monkeypatch.setattr(up, 'zeile_1_2', lambda *a: [up._zeile(n, True, 0, 'Testgrenze') for n in ('1', '2')])
    for nr in ('3', '4', '7', '8', '9', '10', '10b'):
        monkeypatch.setattr(up, 'zeile_' + nr, lambda *a, nr=nr: up._zeile(nr, True, 0, 'Testgrenze'))
    monkeypatch.setattr(up, 'zeile_5', lambda *a: (up._zeile('5', True, 0, 'Testgrenze'), {}))
    seen = []
    from subprocess import run as real_run
    effect = [None]

    def run(argv, **kw):
        # 'bash' oder aufgeloest (Fund 8): Pfad wie `C:\\Program Files\\Git\\bin\\bash.exe` zaehlt mit.
        if argv[0] == 'bash' or os.path.basename(argv[0]).lower().startswith('bash'):
            seen.append((argv, kw))
            schreiben = effect[0]
            if schreiben:
                schreiben(kw)
            # Testgrenze 120 s wie vorhandener git()-Helfer; kein Produkt-Timeout.
            kw['timeout'] = 120
        return real_run(argv, **{**kw, **verborgen_kwargs(kw.get('creationflags', 0))})
    monkeypatch.setattr(up.subprocess, 'run', run)

    def probe(name, with_ticket=True, ticket_pfad=None):
        w = tmp_path / name
        extra = ['--ks-bau-ticket', str(ticket_pfad or ticket)] if with_ticket else []
        try:
            rc = up.main(probe_args(s, w, extra))
        except SystemExit as exc:
            rc = exc.code
        out = capsys.readouterr().out
        rows = {z['nr']: z for z in json.loads(out)['zeilen']} if out else {}
        return rc, rows, w
    return SimpleNamespace(probe=probe, s=s, ticket=ticket, klon=klon, seen=seen, effect=effect)


@pytest.mark.parametrize('origin, erwartet', [
    (None, 'origin fehlt'),
    ('https://example.invalid/team/kalter-stern.git', 'https://example.invalid/team/kalter-stern.git'),
    ('https://example.invalid/team/ks-bau-fremd.git', 'https://example.invalid/team/ks-bau-fremd.git'),
    ('https://test:TEST_PASS@example.invalid/team/fremd.git?token=TEST_TOKEN#TEST_FRAGMENT',
     'https://example.invalid/team/fremd.git'),
    ('test:TEST_PASS@example.invalid:team/fremd.git', 'example.invalid:team/fremd.git'),
])
def test_ks_bau_haupt_verweigert_fremde_und_fehlende_herkunft(b7a2, origin, erwartet):
    """cr-1: registrierter Worktree allein ist noch kein ks-bau-Beleg.

    Echte lokale Git-Zuordnung, keine Netzabfrage. Faengt fremde/fehlende
    Herkunft und Zugangsdaten im Fehlertext; kein Beleg fuer Remote-Echtheit.
    """
    if origin is None:
        git(b7a2.klon, 'remote', 'remove', 'origin')
    else:
        git(b7a2.klon, 'remote', 'set-url', 'origin', origin)
    vorher = baum_hash(b7a2.klon)
    with pytest.raises(up.ProbeFehler) as exc:
        up.ks_bau_haupt(str(b7a2.ticket))
    text = str(exc.value)
    assert str(b7a2.klon) in text and str(b7a2.ticket) in text
    assert erwartet in text
    assert all(geheim not in text for geheim in ('TEST_PASS', 'TEST_TOKEN', 'TEST_FRAGMENT', 'test:'))
    assert baum_hash(b7a2.klon) == vorher, 'Herkunftspruefung liest nur'


# Betroffen (#4610, Audit 0d4529442cb6, Funde 1/2): zeile_11 ->
# a2.einlass_vorab; echter_abzug -> baum/datei -> _nicht_lesbare_pfade
# -> probe/main -> probe_ergebnis.json. Dateien: Skript, diese Tests, Doku 11x.
# Neue Konfiguration, Hooks, Plan-Datei und weitere Schreib-Abhaengigkeiten: leer.
def test_probe_einlass_wartegefahr_startet_keinen_hook_und_schreibt_ergebnis(b7a2, monkeypatch):
    """Fund 1: Vorab-Wartegefahr darf weder Hook noch Ergebnis verschlucken.

    Grenze: echte kleine Probe, Einlass als Attrappe; kein Lastaufbau und
    kein Nachweis fuer erst waehrend der Hook-Schleife steigende Last.
    """
    from scripts import ks_bau_a2_lauf as a2
    aufrufe = []
    grund = 'nicht messbar: CPU + Vorgriff an Schwelle: der Einlass wuerde warten'

    def einlass():
        aufrufe.append('vorab')
        return 2, grund

    monkeypatch.setattr(a2, 'einlass_vorab', einlass)
    rc, rows, w = b7a2.probe('einlass_wartegefahr')
    assert rc == 1 and rows['11']['status'] == 'nein', rows
    assert grund in rows['11']['text']
    assert aufrufe == ['vorab']
    assert b7a2.seen == [], 'kein Hook bei Wartegefahr'
    assert list(rows) == ALLE_ZEILEN
    assert all(z['status'] == 'ja' for nr, z in rows.items() if nr != '11')
    ergebnis = json.loads((w / '_probe' / 'probe_ergebnis.json').read_text(encoding='utf-8'))
    assert ergebnis['zeilen'] == list(rows.values())


@pytest.mark.parametrize('nachsicht_os', sorted({os.name, 'posix'}))
def test_probe_abzug_erkennt_vorhandene_lange_pfade_als_nicht_lesbar(b7a2, monkeypatch, nachsicht_os):
    """Fund 2: FileNotFoundError ist nicht automatisch ein verschwundener Pfad.

    Grenze: kleine echte Eintraege, Windows-MAX_PATH-Fehler als Attrappen an
    lstat/scandir/DirEntry.stat/open; Existenznachsicht mit echtem OS-lstat.
    Windows prueft weiter streng das Langpfad-Praefix, andere Systeme ihren
    absoluten Pfad (terra 2, Audit 6dcf7a2f4bd6). Zusaetzlich laeuft auf Windows
    der POSIX-Zweig per OS-Fassade; kein nativer POSIX-/tiefer node_modules-Baum.
    """
    from contextlib import contextmanager
    scan_dir = b7a2.s['ort'] / 'lang_scan'
    stat_dir = b7a2.s['ort'] / 'lang_stat'
    stat_file = b7a2.s['ort'] / 'lang_datei.txt'
    hash_file = os.path.join(os.environ['KS_ABLAGE_ORDNER'], 'lang_hash.txt')
    scan_dir.mkdir()
    stat_dir.mkdir()
    stat_file.write_text('Metadaten unlesbar')
    with open(hash_file, 'w') as f:
        f.write('Inhalt unlesbar')
    erwartet = {os.path.abspath(p) for p in (scan_dir, stat_dir, stat_file, hash_file)}
    gesehen, nachsicht = [], set()
    echt_os, echt_open = os, open

    def fehlt(pfad, *a, **kw):
        nachsicht.add(os.path.abspath(pfad))
        raise FileNotFoundError(2, 'simuliertes MAX_PATH', os.fspath(pfad))

    def lstat(pfad, *a, **kw):
        p = os.fspath(pfad)
        normal = p[4:] if p.startswith('\\\\?\\') else p
        if os.path.abspath(normal) in nachsicht:
            nachsicht.remove(os.path.abspath(normal))
            gesehen.append(p)
        elif os.path.abspath(p) == os.path.abspath(stat_dir):
            return fehlt(p)
        return echt_os.lstat(pfad, *a, **kw)

    @contextmanager
    def scandir(pfad):
        if os.path.abspath(pfad) == os.path.abspath(scan_dir):
            fehlt(pfad)
        with echt_os.scandir(pfad) as entries:
            kinder = []
            for e in entries:
                if os.path.abspath(e.path) == os.path.abspath(stat_file):
                    e = SimpleNamespace(name=e.name, path=e.path, is_symlink=e.is_symlink,
                                        is_dir=e.is_dir, stat=lambda **kw: fehlt(stat_file))
                kinder.append(e)
            yield iter(kinder)

    def open_hash(pfad, *a, **kw):
        if os.path.abspath(pfad) == os.path.abspath(hash_file):
            fehlt(pfad)
        return echt_open(pfad, *a, **kw)

    # Nur die OS-Grenze des Probe-Moduls ersetzen, nicht die Kopier-/Git-Bibliotheken.
    monkeypatch.setattr(up, 'os', SimpleNamespace(**dict(vars(os), name=nachsicht_os,
                                                       lstat=lstat, scandir=scandir)))
    monkeypatch.setattr('builtins.open', open_hash)
    rc, rows, w = b7a2.probe('lange_pfade')
    assert rc == 0 and rows['11']['status'] == 'ja', rows
    assert set(rows['11']['nicht_lesbar']) == erwartet
    assert 'nicht lesbare Eintraege (nicht vollstaendig gemessen): 4;' in rows['11']['text']
    # Keine Abschwaechung: nur Windows verspricht das Windows-Langpfad-Praefix.
    # Sonst muss dieselbe Nachsicht alle vier unveraenderten absoluten Pfade lesen.
    if nachsicht_os == 'nt':
        assert set(gesehen) == {'\\\\?\\' + p for p in erwartet}
    else:
        assert set(gesehen) == erwartet
    gespeichert = json.loads((w / '_probe' / 'probe_ergebnis.json').read_text(encoding='utf-8'))
    assert next(z for z in gespeichert['zeilen'] if z['nr'] == '11')['nicht_lesbar'] == rows['11']['nicht_lesbar']
    abzug = up.echter_abzug([str(b7a2.s['ort'])], [], [hash_file])
    assert all(up._ist_lesefehler(abzug[p]) and abzug[p][1] == 'FileNotFoundError' for p in erwartet)
    assert up.echter_abzug([], [], [str(b7a2.s['ort'] / 'wirklich_fehlend')]) == {}


def test_probe_zeile_ks_bau_ticket_ordner_zaehlt_alte_pfade(b7a2, monkeypatch):
    rc, rows, w = b7a2.probe('gut')
    assert rc == 0 and rows['11']['status'] == 'ja', rows
    assert 'Pfade auf das Original: 0' in rows['11']['text']
    copied = next(w.rglob('.claude/settings.json')).parent.parent
    gitdir = (copied / '.git').read_text().split(': ', 1)[1].strip()
    assert up._unter(gitdir, str(w))
    assert all(up._unter(z[9:], str(w)) for z in git(copied, 'worktree', 'list', '--porcelain').stdout.splitlines()
               if z.startswith('worktree '))
    real = up._umsetzen_haupt
    def belasse_verweis(h, wegwerf, eintraege, kopiert):
        erg = real(h, wegwerf, eintraege, kopiert)
        if 'ks_bau_ticket' in str(h):
            for k in kopiert.values():
                up._schreibe_zeile(os.path.join(k, '.git'), (b7a2.ticket / '.git').read_text().strip(), wegwerf)
        return erg
    monkeypatch.setattr(up, '_umsetzen_haupt', belasse_verweis)
    rc, rows, _ = b7a2.probe('belassen')
    assert rc == 1 and rows['11']['status'] == 'nein'
    assert len(b7a2.seen) == 1, 'kein Hook bei belassenem Git-Verweis'


def test_probe_abzug_des_echten_orts_aendert_sich_rot(b7a2):
    rc, rows, _ = b7a2.probe('gleich')
    assert rc == 0 and rows['11']['status'] == 'ja'
    def schreiben(kw):
        kw['env'].update(PROBE_TEST_MUTATION='dateien', PROBE_TEST_HAUPT=str(b7a2.s['haupt']),
                         PROBE_TEST_ARBEIT=str(b7a2.s['arbeit'][0]))
    b7a2.effect[0] = schreiben
    rc, rows, _ = b7a2.probe('schreibwirkung')
    assert rc == 1 and rows['11']['status'] == 'nein'
    for wort in ('geaendert', 'neu', 'geloescht', 'a.txt', 'neu.txt'):
        assert wort in rows['11']['text']
    assert len(rows['11']['aenderungen']) >= 3


# --- Fund 3 (cr-3, Audit ec8a0c067bba): Ordner als eigene Eintraege im Abzug -------------------------

def test_probe_abzug_erfasst_neue_und_geloeschte_leere_ordner(b7a2):
    """Fehler, den nur dieser Test faengt (Fund 3, cr-3, Audit ec8a0c067bba): `baum()` erfasste Ordner
    nicht selbst — ein Hook, der am echten Ort einen leeren Ordner anlegt oder loescht, liess den
    Abzug unveraendert und Zeile 11 blieb gruen. Jetzt: jeder Ordner steht als eigener Eintrag
    `(ordner,)` (Existenz, ohne mtime) im Abzug."""
    leer = b7a2.s['ort'] / 'leerer_ordin'
    leer.mkdir()
    rc, rows, _ = b7a2.probe('ordner_gleich')
    assert rc == 0 and rows['11']['status'] == 'ja', (rc, rows['11'])

    def schreiben(kw):
        kw['env'].update(PROBE_TEST_MUTATION='ordner',
                         PROBE_TEST_ORDNER_NEU=str(b7a2.s['ort'] / 'neuer_leer'),
                         PROBE_TEST_ORDNER_WEG=str(leer))
    b7a2.effect[0] = schreiben
    rc, rows, _ = b7a2.probe('ordner_neu_weg')
    assert rc == 1 and rows['11']['status'] == 'nein', (rc, rows['11'])
    aenderungen = {(a['pfad'], a['art']) for a in rows['11']['aenderungen']}
    assert (os.path.abspath(str(leer)), 'geloescht') in aenderungen, rows['11']['aenderungen']
    assert (os.path.abspath(str(b7a2.s['ort'] / 'neuer_leer')), 'neu') in aenderungen, rows['11']['aenderungen']


@pytest.mark.parametrize('art', ['KS_ABLAGE_ORDNER', 'KS_RUHIG_DIR', 'KS_SELBSTANKLAGE_LOG', 'index', 'HEAD'])
def test_probe_abzug_hasht_zustandsdateien_und_leitet_ablage_um(b7a2, art):
    def schreiben(kw):
        for var in ('KS_ABLAGE_ORDNER', 'KS_RUHIG_DIR', 'KS_SELBSTANKLAGE_LOG'):
            assert up._unter(kw['env'][var], kw['env']['KS_SYSTEM_ORT'])
        if art in ('index', 'HEAD'):
            kw['env'].update(PROBE_TEST_MUTATION=art, PROBE_TEST_KLON=str(b7a2.klon))
        else:
            from pathlib import Path
            p = Path(os.environ[art])
            p = p / 'zustand.json' if p.is_dir() else p
            kw['env'].update(PROBE_TEST_MUTATION='hash', PROBE_TEST_ZIEL=str(p))
    b7a2.effect[0] = schreiben
    rc, rows, _ = b7a2.probe('hash')
    assert rc == 1 and rows.get('11', {}).get('status') == 'nein', rows
    assert 'Abzug' in rows['11']['text']
    if art == 'index':
        assert any(a['pfad'].endswith('[git status]') for a in rows['11']['aenderungen'])
    elif art == 'HEAD':
        assert any(a['pfad'].endswith('[HEAD]') for a in rows['11']['aenderungen'])
    else:
        ziel = b7a2.seen[-1][1]['env']['PROBE_TEST_ZIEL']
        assert any(a['pfad'] == ziel for a in rows['11']['aenderungen'])
    assert b7a2.seen


def test_probe_hooks_sehen_kopierten_ticket_ordner_nicht_geerbtes_claude_project_dir(b7a2):
    rc, rows, w = b7a2.probe('umgebung')
    assert rc == 0 and rows['11']['status'] == 'ja', rows
    assert len(b7a2.seen) == 1
    argv, kw = b7a2.seen[0]
    # Fund 8: bash ist ausdruecklich aufgeloest (dieselbe Aufloesung wie `codex_user_einstieg._bash()`);
    # ein blosses 'bash' waere unter WSL der System32-Starter. Geaenderte Erwartung (cr-8).
    assert argv[1] == '-c' and os.path.basename(argv[0]).lower().startswith('bash')
    assert kw['env']['CLAUDE_PROJECT_DIR'] != str(b7a2.ticket)
    assert up._unter(kw['env']['CLAUDE_PROJECT_DIR'], str(w))
    assert kw['cwd'] == kw['env']['CLAUDE_PROJECT_DIR']
    assert json.loads(kw['input'])['cwd'] == kw['cwd']
    protokoll = json.loads((w / '_probe' / 'ks_bau_ticket_aufrufe.json').read_text())
    assert protokoll[0]['projekt_gesehen'] == kw['cwd']
    assert protokoll[0]['stdout'] == kw['cwd']


def test_probe_ohne_ks_bau_ticket_zeigt_nein_nicht_gruen(b7a2):
    rc, rows, _ = b7a2.probe('ohne', with_ticket=False)
    assert rc == 1
    assert rows['11']['status'] == 'nein' and 'nicht gelaufen' in rows['11']['text']
    assert not b7a2.seen


# --- Fund 1 (Audit-Lauf b43ce8259880, cr-1): kein Bytecode in den echten Ort -------------------------

def test_probe_import_schreibt_keinen_bytecode_in_den_echten_ort(tmp_path):
    """Fehler, den nur dieser Test faengt (Fund 1, cr-1): `zeile_11()` importiert `ks_bau_a2_lauf` erst
    NACH dem Vorher-Abzug; ohne `sys.dont_write_bytecode` schrieb der Import neue `.pyc` in
    `scripts/__pycache__` des echten Orts, und Zeile 11 wurde durch die Probe selbst rot.
    Frischer Interpreter ohne `PYTHONDONTWRITEBYTECODE` und ohne `-B`: eigener Bytecode-Ort unter
    `tmp_path` via `PYTHONPYCACHEPREFIX`, unabhaengig von Nachbar-Tests. Nach dem echten Probe-Import
    muss dort Bytecode liegen (Schreiben war moeglich); der spaete Import von `ks_bau_a2_lauf` darf
    die `.pyc`-Menge nicht erweitern, und die Schreibsperre muss gesetzt sein.
    Schon nach dem Probe-Import ist Projekt-Bytecode nur fuer die Probe selbst und gegebenenfalls `scripts/__init__.py` erlaubt."""
    code = ('import sys\n'
            'from pathlib import Path\n'
            'from importlib.util import source_from_cache\n'
            'sys.dont_write_bytecode = False\n'
            'sys.path.insert(0, %r)\n'          # Repo-Wurzel: `scripts` als Paket
            'sys.path.insert(0, %r)\n'          # scripts/-Ordner wie beim echten Aufruf `python scripts/ks_umzugs_probe.py`
            'cache = Path(sys.pycache_prefix)\n'
            'import scripts.ks_umzugs_probe\n'
            'vor = set(cache.rglob("*.pyc"))\n'
            'assert vor, "Vorbedingung: Bytecode-Schreiben im eigenen Ort muss moeglich sein"\n'
            'repo = Path(scripts.ks_umzugs_probe.__file__).resolve().parent.parent\n'
            'quellen = {Path(source_from_cache(str(p))).resolve() for p in vor}\n'
            'projekt = {p.relative_to(repo).as_posix() for p in quellen if p.is_relative_to(repo / "scripts")}\n'
            'unerlaubt = projekt - {"scripts/ks_umzugs_probe.py", "scripts/__init__.py"}\n'
            'assert not unerlaubt, "Projekt-Bytecode beim Probe-Import: " + repr(sorted(unerlaubt))\n'
            'from scripts import ks_bau_a2_lauf\n'
            'nach = set(cache.rglob("*.pyc"))\n'
            'print(int(sys.dont_write_bytecode), sorted(nach - vor))' % (REPO, os.path.join(REPO, 'scripts')))
    env = {k: v for k, v in os.environ.items() if k != 'PYTHONDONTWRITEBYTECODE'}
    env['PYTHONPYCACHEPREFIX'] = str(tmp_path / 'pycache')
    p = subprocess.run([sys.executable, '-c', code], cwd=REPO, capture_output=True, text=True,
                       encoding='utf-8', errors='replace', env=env, timeout=120, **verborgen_kwargs())
    assert p.returncode == 0, p.stderr
    assert p.stdout.split() == ['1', '[]'], (p.stdout, p.stderr)


# --- Fund 2/6 (cr-2, cr-6): verschwundene/beschaedigte Orte verlieren den Lauf nicht ----------------

def test_probe_abzug_verliert_keinen_lauf_bei_beschaedigtem_oder_verschwundenem_ordner(b7a2, monkeypatch):
    """Fehler, den nur dieser Test faengt (Fund 2/6, cr-2/cr-6): ein beschaedigter Arbeitsordner im echten
    Ort brach die Probe VOR allem mit Exit 2 ab (Fund 6), und ein waehrend des Laufs verschwundener
    Ordner verlor das ganze Ergebnis (Fund 2). Jetzt: git-Fehler als Wert im Abzug (gleich vorher/nachher
    = keine Aenderung), verschwundene Eintraege als `geloescht`, Zeile 11 "nein", `probe_ergebnis.json`
    und alle fertigen Zeilen erscheinen trotzdem."""
    rc, rows, w = b7a2.probe('basis')                          # intakter Referenz-Lauf
    assert rc == 0 and rows['11']['status'] == 'ja', rows['11']['text']
    entry = next((b7a2.klon / '.git' / 'worktrees').iterdir())
    head = entry / 'HEAD'
    original = head.read_text(encoding='utf-8')
    head.write_text('garbage', encoding='utf-8')               # Fund 6: beschaedigt VOR dem Lauf
    rc, rows, w = b7a2.probe('kaputt')
    assert rc == 1 and rows['11']['status'] == 'nein', (rc, rows['11']['text'])
    assert (w / '_probe' / 'probe_ergebnis.json').is_file()    # Ergebnis erscheint, Exit 2 nur mit lautem Grund
    head.write_text(original, encoding='utf-8')                # wiederherstellen fuer den naechsten Fall
    echt = up.echter_abzug
    aufrufe = []

    def abzug(orte, repos, zustand):
        aufrufe.append(1)
        if len(aufrufe) == 2:
            shutil.rmtree(str(b7a2.ticket))                    # Fund 2: Ordner verschwindet waehrend des Laufs
        return echt(orte, repos, zustand)

    monkeypatch.setattr(up, 'echter_abzug', abzug)
    rc, rows, w = b7a2.probe('verschwunden')
    assert rc == 1 and rows['11']['status'] == 'nein', (rc, rows['11'].get('text'))
    assert any(a['art'] == 'geloescht' for a in rows['11']['aenderungen'])
    assert (w / '_probe' / 'probe_ergebnis.json').is_file()


# --- Fund 3 (cr-3): Ticket-Kopie unter dem Arbeitsordner-Dach, Kollision laut ab ---------------------

def test_probe_ks_bau_ticket_kopie_liegt_unter_dem_dach_und_wird_als_ticket_erkannt(b7a2):
    """Fehler, den nur dieser Test faengt (Fund 3, cr-3): die Kopie lag unter `_ks_bau_ticket_worktrees`,
    dort erkennt `set_schalter.ticket_kennung_aus_cwd()` (Windows, Dach `<Ort>/Bau_System.worktrees/`)
    keine Ticket-Kennung — abhaengige Hooks verliessen still mit 0 und Zeile 11 wurde gruene ohne echte
    Hook-Arbeit. Der Resolver laeuft wie im Hook-Kindprozess frisch mit `KS_SYSTEM_ORT` = Probe-Ort
    (ohne `KS_TICKET_WORKTREES`)."""
    rc, rows, w = b7a2.probe('dach')
    assert rc == 0 and rows['11']['status'] == 'ja', rows['11']['text']
    kopie = w / 'Bau_System.worktrees' / b7a2.ticket.name
    assert (kopie / '.claude' / 'settings.json').is_file()          # Kopie unter dem Arbeitsordner-Dach
    assert not (w / '_ks_bau_ticket_worktrees').exists()            # der alte Ort wird nicht mehr benutzt
    code = ('import sys; sys.path.insert(0, %r); from scripts import set_schalter; '
            'print(set_schalter.ticket_kennung_aus_cwd(%r))' % (REPO, str(kopie)))
    env = {k: v for k, v in os.environ.items() if k != 'KS_TICKET_WORKTREES'}
    env['KS_SYSTEM_ORT'] = str(w)
    p = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True,
                       encoding='utf-8', errors='replace', env=env, timeout=120, **verborgen_kwargs())
    assert p.returncode == 0, p.stderr
    assert p.stdout.strip() == 'ticket-' + b7a2.ticket.name, p.stdout


def test_probe_ks_bau_ticket_kollision_mit_kopiertem_arbeitsordner_bricht_laut_ab(b7a2, tmp_path):
    """Fehler, den nur dieser Test faengt (Fund 3, cr-3): bei Namensgleichheit mit einem kopierten
    Arbeitsordner schlug erst `kopiere_baum` mit generischem "existiert schon" an, ohne den Grund zu
    nennen; jetzt bricht die Probe laut ab, BEVOR kopiert wird, und die Arbeitsordner-Kopie bleibt unberuehrt."""
    kollision = tmp_path / 'echte-tickets' / 'a'
    git(b7a2.klon, 'worktree', 'add', '-qb', 'kollision', str(kollision))
    (kollision / '.claude').mkdir()
    (kollision / '.claude' / 'settings.json').write_text(json.dumps({'hooks': {
        'SessionStart': [{'hooks': [{'type': 'command', 'command': 'printf "%s" "$CLAUDE_PROJECT_DIR"'}]}]}}))
    rc, rows, w = b7a2.probe('kollision', ticket_pfad=kollision)
    assert rc == 1 and rows['11']['status'] == 'nein', (rc, rows['11']['text'])
    assert 'kollidiert' in rows['11']['text']
    assert not (w / 'Bau_System.worktrees' / 'a' / '.claude').exists()      # Arbeitsordner-Kopie "a" unberuehrt


# --- Fund 4 (cr-4): verborgene Abstuerze hinter Huellem mit verworfenem stderr -----------------------

def test_probe_verborgene_hook_abstuerze_zaehlen_als_fehler(b7a2):
    """Fehler, den nur dieser Test faengt (Fund 4, cr-4): `einordnung_waechter.sh`-artige Huellem starten
    ihren Python-Kern mit `2>/dev/null` und enden immer mit 0 — ein Absturz war unsichtbar und Zeile 11
    wurde gruen. Jetzt: neue `absturz`-Zeilen im umgeleiteten Waechter-Protokoll und direkt gestartete
    Kerne (`huellen_mit_verworfenem_stderr`, wie im A2-Messlauf) zaehlen als Fehler."""
    hooks = b7a2.ticket / 'scripts' / 'hooks'
    hooks.mkdir(parents=True)
    (hooks / 'absturz_kern.py').write_text('import sys\nprint("begin")\nraise RuntimeError("Probe-Absturz hinter der Huelle")\n')
    (hooks / 'protokoll_kern.py').write_text(
        'import json, os\n'
        'pfad = os.environ["KS_EINORDNUNG_WAECHTER_PROTOKOLL"]\n'
        'with open(pfad, "a", encoding="utf-8") as f:\n'
        '    f.write(json.dumps({"zeit": "probe", "urteil": "absturz", "grund": "probe-absturz"}) + "\\n")\n')
    py_exe = sys.executable.replace('\\', '/')
    for name, kern in (('absturz_huelle.sh', 'absturz_kern.py'), ('protokoll_huelle.sh', 'protokoll_kern.py')):
        (hooks / name).write_text(
            '#!/bin/sh\n'
            'SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" 2>/dev/null && pwd)"\n'
            'SCRIPT="$SCRIPT_DIR/%s"\n'
            'PYBIN="%s"\n'
            '"$PYBIN" "$SCRIPT" 2>/dev/null\n'
            'exit 0\n' % (kern, py_exe), newline='\n')
    (b7a2.ticket / '.claude' / 'settings.json').write_text(json.dumps({'hooks': {'SessionStart': [
        {'hooks': [{'type': 'command', 'command': 'printf "%s" "$CLAUDE_PROJECT_DIR"'}]},
        {'hooks': [{'type': 'command', 'command':
                    'bash "$CLAUDE_PROJECT_DIR/scripts/hooks/absturz_huelle.sh"'}]},
        {'hooks': [{'type': 'command', 'command':
                    'bash "$CLAUDE_PROJECT_DIR/scripts/hooks/protokoll_huelle.sh"'}]},
    ]}}))
    rc, rows, w = b7a2.probe('absturz')
    assert rc == 1 and rows['11']['status'] == 'nein', (rc, rows['11']['text'])
    prot = json.loads((w / '_probe' / 'ks_bau_ticket_aufrufe.json').read_text(encoding='utf-8'))
    kerne = [e for e in prot if e.get('art') == 'kern-direkt']
    assert len(kerne) == 2 and all(e['ok'] is False for e in kerne)     # beide Kerne direkt geprueft, beide gefallen
    assert any(e.get('absturz_protokoll') for e in prot)                # Waechter-Protokoll-Zaehler greift


# --- Fund 7 (cr-7): keine geerbten Ort-Variablen, keine Still-Schalter -------------------------------

def test_probe_hooks_erben_keine_ort_variablen_und_keinen_still_schalter(b7a2, monkeypatch):
    """Fehler, den nur dieser Test faengt (Fund 7 cr-7; Audit 493399243380 Fund 6/7): das Hook-Umfeld
    erbte `KS_TICKET_WORKTREES`, `KS_WORKTREES_ROOT`, `REPO_ROOT`, `MAIN_ROOT`, `KS_TOR_TEXTFILE_DIR`,
    Still-Schalter (`KS_SELBSTLAUF_STILL`, `KS_HELFER_ERINNERUNG_AUS`, `KS_START_KOORDINATION`) und
    unbekannte `KS_*`-Variablen (`KS_NEU`) — Hooks benutzten den echten Ort bzw. liefen still durch.
    Mit Positivliste kommt nichts davon durch; `KS_TOR_TEXTFILE_DIR` zeigt in die Probe-Ablage."""
    for name in ('KS_TICKET_WORKTREES', 'KS_WORKTREES_ROOT', 'MAIN_ROOT', 'REPO_ROOT', 'KS_TEST_ROOT',
                 'KS_FREMD_ABLAGE', 'KS_CONTROL_ROOT', 'CONTROL_ROOT'):
        monkeypatch.setenv(name, str(b7a2.s['ort']))                   # "echte" Ort-Angaben im Elternprozess
    monkeypatch.setenv('KS_SELBSTLAUF_STILL', '1')
    monkeypatch.setenv('KS_HELFER_ERINNERUNG_AUS', '1')
    monkeypatch.setenv('KS_START_KOORDINATION', 'aus')
    monkeypatch.setenv('KS_TOR_TEXTFILE_DIR', str(b7a2.s['ort'] / 'echte-metriken'))
    monkeypatch.setenv('KS_NEU', '1')
    (b7a2.ticket / '.claude' / 'settings.json').write_text(json.dumps({'hooks': {'SessionStart': [
        {'hooks': [{'type': 'command', 'command':
                    'printf "%s|%s|%s|%s|%s|%s|%s|%s" "${KS_TICKET_WORKTREES-leer}" "${MAIN_ROOT-leer}" '
                    '"${REPO_ROOT-leer}" "${KS_SELBSTLAUF_STILL-leer}" '
                    '"${KS_HELFER_ERINNERUNG_AUS-leer}" "${KS_START_KOORDINATION-leer}" '
                    '"${KS_NEU-leer}" "${KS_TOR_TEXTFILE_DIR-leer}"'}]}]}}))
    rc, rows, w = b7a2.probe('erbe')
    assert rc == 0 and rows.get('11', {}).get('status') == 'ja', (rc, rows)
    prot = json.loads((w / '_probe' / 'ks_bau_ticket_aufrufe.json').read_text(encoding='utf-8'))
    teile = prot[0]['stdout'].split('|')
    assert teile[:7] == ['leer'] * 7, prot[0]['stdout']                    # nichts vom echten Ort geerbt
    assert up._unter(teile[7], str(w / '_probe' / 'ks_bau_hook_ablage')), teile[7]
    argv, kw = b7a2.seen[0]
    for raus in ('KS_SELBSTLAUF_STILL', 'KS_TICKET_WORKTREES', 'KS_HELFER_ERINNERUNG_AUS',
                 'KS_START_KOORDINATION', 'KS_NEU'):
        assert raus not in kw['env'], raus
    assert up._unter(kw['env']['KS_TOR_TEXTFILE_DIR'], str(w / '_probe' / 'ks_bau_hook_ablage'))
    assert kw['env']['KS_SYSTEM_ORT'] == str(w)                            # auf den Probe-Ort gesetzt
    assert kw['env']['PYTHONDONTWRITEBYTECODE'] == '1'


# --- Audit 493399243380 Fund 5/10: PermissionError (unlesbarer Ordner / gesperrte Datei) im Abzug ---

def test_probe_abzug_fuehrt_lesefehler_und_gesperrte_dateien_als_wert_und_meldet_sie(b7a2, monkeypatch):
    """Fehler, den nur dieser Test faengt (Audit 493399243380 Fund 5/10): ein unlesbarer Ordner
    (z. B. `.pytest_cache`) oder eine per Sperre geschuetzte Datei (z. B. `worker_start_sperren`) brach
    die ganze Probe mit Exit 2 ab. Jetzt: `PermissionError` als Wert `(Fehlerart, Groesse, mtime)`;
    gleich vorher/nachher = keine Aenderung, Aenderung = rot; Zeile 11 nennt Zahl und erste 5 sichtbar."""
    # 5 unlesbare Ordner direkt unter dem echten Ort (vom Abzug erfasst, nicht vom Kopieren)
    # plus 1 gesperrte Datei im Zustands-Ordner (vom Abzug gehasht -> 6 nicht lesbare Eintraege).
    sperr_namen = set()
    for i in range(5):
        name = 'sperr_dir_%d' % i
        (b7a2.s['ort'] / name).mkdir()
        (b7a2.s['ort'] / name / 'x.txt').write_text('x')
        sperr_namen.add(name)
    _unlesbar(monkeypatch, sperr_namen | {'.pytest_cache'})
    sperr_datei = os.path.join(os.environ['KS_ABLAGE_ORDNER'], 'worker_start.lock')
    with open(sperr_datei, 'wb') as f:
        f.write(b'sperre')
    # Echte Windows-Byte-Sperre (wie tor_metrik.py mit msvcrt.locking), sonst PermissionError per open-Attrappe.
    sperr_handle = None
    try:
        if os.name == 'nt':
            import msvcrt
            sperr_handle = open(sperr_datei, 'r+b')
            sperr_handle.seek(0)
            msvcrt.locking(sperr_handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            echt_open = open
            def block_open(pfad, *a, **kw):
                if os.path.abspath(os.fspath(pfad)) == os.path.abspath(sperr_datei):
                    raise PermissionError(13, 'Permission denied', os.fspath(pfad))
                return echt_open(pfad, *a, **kw)
            monkeypatch.setattr('builtins.open', block_open)
        rc, rows, w = b7a2.probe('lesefehler_gleich')
        assert rc == 0 and rows.get('11', {}).get('status') == 'ja', (rc, rows)
        nicht_lesbar = rows['11'].get('nicht_lesbar') or []
        assert len(nicht_lesbar) == 7, nicht_lesbar  # 5 sperr_dir_* + .pytest_cache + worker_start.lock
        assert os.path.abspath(sperr_datei) in nicht_lesbar
        assert 'nicht lesbare Eintraege' in rows['11']['text']
        assert ': 7;' in rows['11']['text'] and 'erste 5:' in rows['11']['text']
        # Erste 5 genannt, 6. und 7. stehen im JSON, nicht in der "erste 5"-Anzeige
        anzeige = rows['11']['text'].split('erste 5:', 1)[1].split('; gruen =', 1)[0]
        for p in nicht_lesbar[:5]:
            assert p in anzeige, (p, anzeige)
        assert nicht_lesbar[5] not in anzeige
        # Gegenprobe: aendert sich die Sperr-Datei zwischen erstem und zweitem Abzug, wird Zeile 11 rot.
        echt_abzug = up.echter_abzug
        zaehler = [0]
        def abzug_mit_aenderung(orte, repos, zustand):
            zaehler[0] += 1
            if zaehler[0] == 2 and sperr_handle is not None:
                sperr_handle.seek(0)
                msvcrt.locking(sperr_handle.fileno(), msvcrt.LK_UNLCK, 1)
                sperr_handle.write(b'anders123')
                sperr_handle.flush()
            return echt_abzug(orte, repos, zustand)
        monkeypatch.setattr(up, 'echter_abzug', abzug_mit_aenderung)
        if os.name != 'nt':
            with open(sperr_datei, 'wb') as f:
                f.write(b'anders123')
        rc2, rows2, _ = b7a2.probe('lesefehler_geaendert')
        assert rc2 == 1 and rows2['11']['status'] == 'nein', (rc2, rows2['11'])
        assert any(a['pfad'] == os.path.abspath(sperr_datei) and a['art'] == 'geaendert'
                   for a in rows2['11']['aenderungen'])
    finally:
        if sperr_handle is not None:
            try:
                import msvcrt
                sperr_handle.seek(0)
                msvcrt.locking(sperr_handle.fileno(), msvcrt.LK_UNLCK, 1)
            except OSError:
                pass
            sperr_handle.close()


# Betroffene Stellen und Abhaengigkeiten (Audit e32f17cac6e7, cr-1):
# echter_abzug -> baum/datei -> _lesefehler_wert/_nicht_lesbare_pfade
# -> abzug_aenderungen -> probe/Zeile 11/Ergebnis-JSON; Doku 11x.
# Neue Konfiguration, Hooks und weitere Schreib-Abhaengigkeiten: leer.
@pytest.mark.parametrize('stelle', [
    'lstat', 'scandir', 'stat', 'is_dir', 'is_symlink', 'isjunction',
    'hash_open', 'hash_read', 'existenz_nachsicht',
])
@pytest.mark.parametrize('fehler', ['win1920', 'win362', 'kein_ordner'])
def test_echter_abzug_fuehrt_oserror_an_jeder_dateigrenze_als_wert(tmp_path, monkeypatch, stelle, fehler):
    """cr-1: nicht nur PermissionError, auch Cloud-/Reparse-/Typwechsel-Fehler.

    Kleine echte Ordner und Dateien, Fehler nur an der OS-/Leser-Grenze.
    Faengt Abbruch und stilles Auslassen, Gleichheit und geaenderte Fehlerwerte;
    kein echter Cloud-Treiber, kein voller Probe-/Hook-/Git-Lauf.
    """
    from contextlib import contextmanager
    wurzel = tmp_path / 'baum'
    wurzel.mkdir()
    ziel = wurzel / 'eintrag.txt'
    ziel.write_bytes(b'inhalt')
    nachbar = wurzel / 'nachbar.txt'
    nachbar.write_bytes(b'weiter')
    if stelle in ('lstat', 'scandir', 'isjunction', 'existenz_nachsicht'):
        ziel = wurzel
    ziel_pfad = os.path.abspath(ziel)
    aktiv = [True]
    art = [fehler]
    getroffen = []

    def stoeren():
        getroffen.append(stelle)
        if art[0] == 'kein_ordner':
            raise NotADirectoryError(20, 'Ordner wurde zur Datei', str(ziel))
        if art[0] == 'anders':
            raise PermissionError(13, 'anderer Lesefehler', str(ziel))
        exc = OSError(5, 'Cloud-/Reparse-Fehler', str(ziel))
        exc.winerror = 1920 if art[0] == 'win1920' else 362
        raise exc

    def ist_ziel(p):
        return os.path.abspath(p) == ziel_pfad

    echt_os, echt_open = os, open

    def lstat(p, *a, **kw):
        if aktiv[0] and stelle in ('lstat', 'existenz_nachsicht'):
            if stelle == 'existenz_nachsicht':
                normal = os.fspath(p)
                if normal.startswith('\\\\?\\'):
                    normal = normal[4:]
                if ist_ziel(normal):
                    if normal != os.fspath(p) or ziel_pfad in getroffen:
                        stoeren()
                    getroffen.append(ziel_pfad)
                    raise FileNotFoundError(2, 'Existenz muss nachgeprueft werden', str(ziel))
            elif ist_ziel(p):
                stoeren()
        return echt_os.lstat(p, *a, **kw)

    def isjunction(p):
        if aktiv[0] and stelle == 'isjunction' and ist_ziel(p):
            stoeren()
        return False

    @contextmanager
    def scandir(p):
        if aktiv[0] and stelle == 'scandir' and ist_ziel(p):
            stoeren()
        with echt_os.scandir(p) as entries:
            kinder = []
            for e in entries:
                if aktiv[0] and ist_ziel(e.path) and stelle in ('stat', 'is_dir', 'is_symlink'):
                    def kaputt(*a, **kw):
                        stoeren()
                    methoden = dict(stat=e.stat, is_dir=e.is_dir, is_symlink=e.is_symlink)
                    methoden[stelle] = kaputt
                    e = SimpleNamespace(name=e.name, path=e.path, **methoden)
                kinder.append(e)
            yield iter(kinder)

    def open_hash(p, *a, **kw):
        if aktiv[0] and ist_ziel(p) and stelle in ('hash_open', 'hash_read'):
            if stelle == 'hash_open':
                stoeren()
            @contextmanager
            def kaputter_leser():
                # file_digest benutzt bei normalen Dateien readinto().
                yield SimpleNamespace(readable=lambda: True, readinto=lambda *a: stoeren())
            return kaputter_leser()
        return echt_open(p, *a, **kw)

    # Nur das Probe-Modul bekommt die OS-Fassade; pytest/pathlib bleiben echt.
    pfad_os = SimpleNamespace(**dict(vars(os.path), isjunction=isjunction))
    monkeypatch.setattr(up, 'os', SimpleNamespace(**dict(vars(os), path=pfad_os, lstat=lstat, scandir=scandir)))
    monkeypatch.setattr(up, 'open', open_hash, raising=False)

    def abzug():
        getroffen.clear()
        erg = up.echter_abzug([], [], [str(wurzel)])
        assert getroffen, 'Fehlerstelle muss wirklich durchlaufen werden'
        return erg

    vorher = abzug()
    assert ziel_pfad in vorher, 'auch NotADirectoryError darf den Pfad nicht verschlucken'
    wert = vorher[ziel_pfad]
    assert up._ist_lesefehler(wert)
    erwartet = 'FileNotFoundError' if stelle == 'existenz_nachsicht' else (
        'NotADirectoryError' if fehler == 'kein_ordner' else 'OSError')
    assert wert[1] == erwartet
    assert up._nicht_lesbare_pfade(vorher) == [ziel_pfad]
    if stelle in ('scandir', 'isjunction', 'hash_open', 'hash_read'):
        st = ziel.stat()
        assert wert[2:] == (st.st_size, st.st_mtime_ns)
    if ziel != wurzel:
        assert vorher[str(nachbar)] == (len(b'weiter'), nachbar.stat().st_mtime_ns, hashlib.sha256(b'weiter').hexdigest())
    assert up.abzug_aenderungen(vorher, abzug()) == []
    if stelle != 'existenz_nachsicht':
        art[0] = 'anders'
        assert up.abzug_aenderungen(vorher, abzug()) == [{'pfad': ziel_pfad, 'art': 'geaendert'}]
    aktiv[0] = False
    gesund = up.echter_abzug([], [], [str(wurzel)])
    assert not up._nicht_lesbare_pfade(gesund)
    assert {'pfad': ziel_pfad, 'art': 'geaendert'} in up.abzug_aenderungen(vorher, gesund)


# --- Fund 2 (cr-2, Audit ec8a0c067bba): git-Fehler als erkennbarer Wert im Abzug ----------------------

def test_probe_abzug_zaehlt_git_fehler_unter_nicht_lesbar_und_meldet_sie(b7a2, monkeypatch):
    """Fehler, den nur dieser Test faengt (Fund 2, cr-2, Audit ec8a0c067bba): git-Fehler im Abzug standen
    als freie Zeichenkette 'git-Fehler: ...' — gleich vorher/nachher = 0 Aenderungen, und
    `_nicht_lesbare_pfade` erkannte sie nicht, Zeile 11 meldete 'nicht lesbare Eintraege: 0'. Jetzt:
    erkennbare Form `(git-fehler, Fehlerart, Fehlertext)`, gezaehlt unter `nicht_lesbar` und im Text
    der Zeile 11. Gegenprobe: git scheitert nur im Nachher-Abzug -> Aenderung -> rot."""
    echt_git = up._git
    echt_abzug = up.echter_abzug
    zaehler = [0]

    def git_wahl(args, cwd, **kw):
        if zaehler[0] in (1, 2, 4) and kw.get('env') and 'GIT_OPTIONAL_LOCKS' in kw['env']:
            raise up.ProbeFehler('git %s in %s: rc=128 fatal: Test-Absturz' % (' '.join(args[:3]), cwd))
        return echt_git(args, cwd, **kw)

    def abzug(orte, repos, zustand):
        zaehler[0] += 1
        return echt_abzug(orte, repos, zustand)

    monkeypatch.setattr(up, '_git', git_wahl)
    monkeypatch.setattr(up, 'echter_abzug', abzug)
    # Phase 1 (Abzug 1 und 2): git scheitert in VORHER wie NACHHER -> gleich = keine Aenderung,
    # aber unter `nicht_lesbar` gezaehlt und im Text der Zeile 11 genannt.
    rc, rows, w = b7a2.probe('gitfehler')
    assert rc == 0 and rows['11']['status'] == 'ja', (rc, rows['11'])
    nicht_lesbar = rows['11'].get('nicht_lesbar') or []
    status_pfade = [p for p in nicht_lesbar if p.endswith('[git status]')]
    head_pfade = [p for p in nicht_lesbar if p.endswith('[HEAD]')]
    assert status_pfade and head_pfade, nicht_lesbar
    assert len(nicht_lesbar) == len(status_pfade) + len(head_pfade)
    assert 'nicht lesbare Eintraege (nicht vollstaendig gemessen)' in rows['11']['text'], rows['11']['text']
    assert ': %d;' % len(nicht_lesbar) in rows['11']['text'], rows['11']['text']
    prot = json.loads((w / '_probe' / 'probe_ergebnis.json').read_text(encoding='utf-8'))
    z11 = next(z for z in prot['zeilen'] if z['nr'] == '11')
    assert z11.get('nicht_lesbar') == nicht_lesbar
    # Phase 2 (Abzug 3 und 4): git scheitert nur im NACHHER-Abzug -> Aenderung -> Zeile 11 rot.
    rc, rows, w = b7a2.probe('gitfehler_geaendert')
    assert rc == 1 and rows['11']['status'] == 'nein', (rc, rows['11'])
    assert any(a['art'] == 'geaendert' and (a['pfad'].endswith('[git status]') or a['pfad'].endswith('[HEAD]'))
               for a in rows['11']['aenderungen'])


# --- Audit 493399243380 Fund 6/7: Positivliste fuer Hook-Umgebung, KS_TOR_TEXTFILE_DIR umgeleitet ---

def test_probe_hook_umgebung_uebernimmt_nur_positivliste_und_lenkt_tor_metrik_um(b7a2, tmp_path, monkeypatch):
    """Fehler, den nur dieser Test faengt (Audit 493399243380 Fund 6/7): Sperrlisten liessen
    `KS_TOR_TEXTFILE_DIR`, `KS_HELFER_ERINNERUNG_AUS`, `KS_START_KOORDINATION`, `CLAUDE_*`,
    `LANGFUSE_*`, `OTEL_*` und kuenftige `KS_*`-Variablen durch. Positivliste sperrt alles Fremde
    standardmaessig aus; `_ORT_VARS` und `_STILL_SCHALTER` entfallen."""
    assert not hasattr(up, '_ORT_VARS') and not hasattr(up, '_STILL_SCHALTER')
    echte_metrik = tmp_path / 'echte-tor-metriken'
    echte_metrik.mkdir()
    verboten = {
        'KS_TOR_TEXTFILE_DIR': str(echte_metrik),
        'KS_HELFER_ERINNERUNG_AUS': '1',
        'KS_START_KOORDINATION': 'aus',
        'KS_NEU': '1',
        'CLAUDE_CODE_SESSION': 'echte-sitzung',
        'LANGFUSE_HOST': 'http://langfuse.invalid',
        'LANGFUSE_PUBLIC_KEY': 'pk-probe-test',
        'OTEL_EXPORTER_OTLP_ENDPOINT': 'http://otel.invalid',
        'MAIN_ROOT': str(b7a2.s['ort']),
        'REPO_ROOT': str(b7a2.s['ort']),
        'FREMD_NICHT_IN_LISTE': 'soll-weg',
    }
    for k, v in verboten.items():
        monkeypatch.setenv(k, v)
    (b7a2.ticket / '.claude' / 'settings.json').write_text(json.dumps({'hooks': {'SessionStart': [
        {'hooks': [{'type': 'command', 'command':
                    'printf "probe 1\\n" > "$KS_TOR_TEXTFILE_DIR/ks_start_queue.prom"; '
                    'printf "%s|%s|%s|%s|%s" "${CLAUDE_CODE_SESSION-leer}" "${LANGFUSE_HOST-leer}" '
                    '"${OTEL_EXPORTER_OTLP_ENDPOINT-leer}" "${FREMD_NICHT_IN_LISTE-leer}" '
                    '"${KS_NEU-leer}"'}]}]}}))
    rc, rows, w = b7a2.probe('positivliste')
    assert rc == 0 and rows['11']['status'] == 'ja', rows['11']['text']
    assert list(echte_metrik.iterdir()) == []                                # echter Metrik-Ordner unberuehrt
    prot = json.loads((w / '_probe' / 'ks_bau_ticket_aufrufe.json').read_text(encoding='utf-8'))
    assert prot[0]['stdout'] == 'leer|leer|leer|leer|leer', prot[0]['stdout']
    argv, kw = b7a2.seen[0]
    for k in verboten:
        if k == 'KS_TOR_TEXTFILE_DIR':
            assert up._unter(kw['env'][k], str(w / '_probe' / 'ks_bau_hook_ablage'))
            assert (w / '_probe' / 'ks_bau_hook_ablage' / 'tor_metrik' / 'ks_start_queue.prom').is_file()
        else:
            assert k not in kw['env'], k
    assert 'PATH' in kw['env']


# --- Audit 493399243380 Fund 8: Pfadgrenze erkennt Shell-Operatoren, haelt _/-/. als Fortsetzung ----

def test_probe_pfad_treffer_erkennt_shell_operatoren_und_verweigert_hook_start(b7a2):
    """Fehler, den nur dieser Test faengt (Audit 493399243380 Fund 8): `_pfad_treffer` kannte `>`, `<`,
    `|`, `&` und Backtick nicht als Grenze -> `2>>C:/ks/log.txt` lieferte 0 Treffer und der Hook lief
    los. Jetzt zaehlt jedes Zeichen ausser Pfad-Fortsetzung (`isalnum`, `_`, `-`, `.`) als Grenze."""
    for treffer_text in ('2>>c:/ks/log.txt', '<c:/ks/in.txt', 'echo x|c:/ks/run.sh',
                         'true&c:/ks/run.sh', 'true&&c:/ks/run.sh', '`c:/ks/run.sh`', 'c:/ks>out.txt'):
        assert up._pfad_treffer(treffer_text, 'c:/ks') == 1, treffer_text
    for kein_treffer in ('c:/ks_probe/x', 'c:/ks-x/y', 'c:/ks.y/z'):
        assert up._pfad_treffer(kein_treffer, 'c:/ks') == 0, kein_treffer
    # Echter Ablauf: Hook-Befehl mit Shell-Operator direkt vor dem Original-Pfad wird verweigert.
    lecks = (b7a2.s['ort'] / 'lecks.log').as_posix()
    (b7a2.ticket / '.claude' / 'settings.json').write_text(json.dumps({'hooks': {'SessionStart': [
        {'hooks': [{'type': 'command', 'command': 'echo probe 2>>%s' % lecks}]}]}}))
    rc, rows, w = b7a2.probe('shell_operator')
    assert rc == 1 and rows['11']['status'] == 'nein', (rc, rows['11']['text'])
    assert 'Pfade auf das Original: 1' in rows['11']['text'], rows['11']['text']
    assert len(b7a2.seen) == 0, 'Hook mit Shell-Operator vor Original-Pfad darf nicht starten'
    assert not (b7a2.s['ort'] / 'lecks.log').exists()
    prot = json.loads((w / '_probe' / 'ks_bau_ticket_aufrufe.json').read_text(encoding='utf-8'))
    assert prot[0]['nicht_gelaufen'] is True and prot[0]['treffer'] >= 1


# --- Fund 4 (cr-4, Audit ec8a0c067bba): Git-Bash-Laufwerksform überall im Aufruf ----------------------

def test_probe_pfad_treffer_erkennt_git_bash_laufwerksform_ueberall_im_aufruf(b7a2):
    """Fehler, den nur dieser Test faengt (Fund 4, cr-4, Audit ec8a0c067bba): die Git-Bash-Schreibweise
    `/c/...` wurde nur am Textanfang umgesetzt; der Suchtext war aber das ganze JSON des Aufrufs
    (beginnt mit `{`) — Treffer auf das Original blieben unentdeckt und der Hook lief gegen den echten
    Ort. Jetzt: die Laufwerksform wird überall im Aufruf-Wert umgesetzt und zaehlt als Treffer."""
    def msys(p):
        p = os.path.abspath(str(p)).replace('\\', '/')
        drive, rest = os.path.splitdrive(p)
        if not drive:
            return p
        return ('/' + drive.rstrip(':') + rest).lower()
    ziel = msys(b7a2.ticket)
    (b7a2.ticket / '.claude' / 'settings.json').write_text(json.dumps({'hooks': {'SessionStart': [
        {'hooks': [{'type': 'command', 'command':
                    'echo probe %s/mutate.py --aus %s/scripts/hooks/x.sh' % (ziel, ziel)}]}]}}))
    rc, rows, w = b7a2.probe('msys_form')
    assert rc == 1 and rows['11']['status'] == 'nein', (rc, rows['11']['text'])
    assert 'Pfade auf das Original: 2' in rows['11']['text'], rows['11']['text']
    assert len(b7a2.seen) == 0, 'Hook mit Git-Bash-Pfad auf das Original darf nicht starten'
    prot = json.loads((w / '_probe' / 'ks_bau_ticket_aufrufe.json').read_text(encoding='utf-8'))
    assert prot[0]['nicht_gelaufen'] is True and prot[0]['treffer'] == 2


@pytest.mark.parametrize(('wert', 'erwartet'), [
    pytest.param('PATH=/usr/bin:/c/ks/Bau_System/x', 1, id='doppelpunkt-liste'),
    pytest.param('git -C/c/ks/Bau_System', 1, id='git-C-ohne-leerzeichen'),
    pytest.param('/mnt/c/ks/Bau_System/x', 1, id='mnt-praefix'),
    pytest.param('"/c/ks/Bau_System/x"', 1, id='git-bash-zitiert'),
    pytest.param(r'C:\ks\Bau_System\x', 1, id='windows-backslash'),
    # Audit 4ba054bae40d Fund 2: Trennerfolgen im dekodierten Wert.
    pytest.param(r'C:\\ks\\Bau_System\\x', 1, id='doppelte-backslashes'),
    pytest.param('C:/ks//Bau_System/x', 1, id='doppelte-slashes'),
    pytest.param(r'C:\/ks//Bau_System\x', 1, id='gemischte-trenner'),
    pytest.param('/c/ks/Bau_System.worktrees', 0, id='worktrees-keine-grenze'),
    pytest.param('/c/ks/Bau_System_probe', 0, id='unterstrich-keine-grenze'),
])
def test_original_pfad_treffer_git_bash_schreibweisen(wert, erwartet):
    """Fund 4, Audit ec8a0c067bba: echte Suchfunktion statt Regex-Ausdruck.

    Betroffen: up._original_pfad_treffer -> up._pfad_treffer/_kanon -> zeile_11;
    Doku: 11x. Weitere Konfiguration, Hooks und Abhaengigkeiten: leer.
    Faengt uebersehene Pfade in PATH/-C und mit /mnt-Praefix sowie Doppelzaehlung;
    faengt nicht Hook-Start, Abzug oder Dateizugriffe (bestehende Ablauf-Tests).
    """
    assert up._original_pfad_treffer(wert, 'C:/ks/Bau_System') == erwartet


@pytest.mark.parametrize('wurzel_art', ['ort', 'zustand'])
def test_echter_abzug_misst_link_wurzel_aber_folgt_keinen_links_darunter(tmp_path, wurzel_art):
    """Audit 4ba054bae40d Fund 3: explizite Wurzel aufloesen, Kindlinks nicht.

    Betroffen: echter_abzug -> baum/datei -> abzug_aenderungen; zeile_11 konsumiert
    den Abzug. Doku 11x; weitere Konfiguration/Hooks/Abhaengigkeiten: leer.
    """
    ziel = tmp_path / 'ziel'
    ziel.mkdir()
    datei = ziel / 'zustand.txt'
    datei.write_text('alt')
    fremd = tmp_path / 'nicht-benannt'
    fremd.mkdir()
    verborgen = fremd / 'verborgen.txt'
    verborgen.write_text('alt')

    def link(pfad, wohin):
        if os.name == 'nt':
            p = subprocess.run(['cmd', '/c', 'mklink', '/J', str(pfad), str(wohin)],
                               capture_output=True, stdin=subprocess.DEVNULL,
                               timeout=120, **verborgen_kwargs())
            assert p.returncode == 0, (p.stdout, p.stderr)
        else:
            pfad.symlink_to(wohin, target_is_directory=True)

    wurzel = tmp_path / 'wurzel'
    link(wurzel, ziel)
    link(ziel / 'kindlink', fremd)
    orte, zustand = ([str(wurzel)], []) if wurzel_art == 'ort' else ([], [str(wurzel)])
    vorher = up.echter_abzug(orte, [], zustand)
    assert str(datei.resolve()) in vorher
    assert not any('verborgen.txt' in p for p in vorher)
    datei.write_text('jetzt laenger')
    verborgen.write_text('auch laenger')
    nachher = up.echter_abzug(orte, [], zustand)
    assert up.abzug_aenderungen(vorher, nachher) == [{'pfad': str(datei.resolve()), 'art': 'geaendert'}]
    if wurzel_art == 'zustand':
        assert vorher[str(datei.resolve())][2] != nachher[str(datei.resolve())][2]


def test_probe_hook_path_entfernt_originale_und_meldet_zahl_und_erste_fuenf(b7a2, monkeypatch):
    """Audit 4ba054bae40d Fund 4: an Hook-Kinder uebergebener PATH ohne alten Ort.

    Betroffen: zeile_11 -> _hook_basis_umgebung/_original_pfad_treffer/_pfad_treffer/_kanon;
    Testdatei und Doku 11x. Weitere Konfiguration/Hooks/Abhaengigkeiten: leer.
    """
    alt = [str(b7a2.s['ort'] / ('bin%d' % i)) for i in range(7)]
    # Unterschiedliche Trenner und Git-Bash-Schreibweise muessen ebenfalls verschwinden.
    alt[1] = alt[1].replace('\\', '/').replace('/bin1', '//bin1')
    if ':' in alt[2]:
        laufwerk, rest = alt[2].replace('\\', '/').split(':', 1)
        alt[2] = '/' + laufwerk.lower() + rest
    behalten = [str(b7a2.s['ort']) + '_probe/bin', str(b7a2.ticket.parent / 'extern')]
    quelle = dict(os.environ, PATH=os.pathsep.join(alt + behalten))
    # Bash wird vor dem PATH-Entzug fest aufgeloest; Kindstart bleibt die Systemgrenze.
    from scripts.hooks import codex_user_einstieg
    bash = codex_user_einstieg._bash()
    assert bash
    from subprocess import run as real_run

    def run(argv, **kw):
        if argv[0] == bash:
            b7a2.seen.append((argv, kw))
            return SimpleNamespace(returncode=0, stdout='__KS_PROJEKT__' + kw['cwd'] + '\n', stderr='')
        return real_run(argv, **{**kw, **verborgen_kwargs(kw.get('creationflags', 0))})

    # Git braucht den echten Suchpfad; nur die Hook-Basis erhaelt den Test-PATH.
    basis = up._hook_basis_umgebung(quelle)
    monkeypatch.setattr(up, '_hook_basis_umgebung', lambda: dict(basis))
    monkeypatch.setattr(up.codex_einstieg, '_bash', lambda: bash)
    monkeypatch.setattr(up.subprocess, 'run', run)
    rc, rows, _ = b7a2.probe('path_entfernt')
    assert rc == 0 and rows['11']['status'] == 'ja', rows
    assert b7a2.seen and all(kw['env']['PATH'] == os.pathsep.join(behalten) for _, kw in b7a2.seen)
    assert 'PATH-Eintraege entfernt: 7' in rows['11']['text']
    assert repr(alt[:5]) in rows['11']['text']
    basis['PATH'] = os.pathsep.join(behalten)
    rc, rows, _ = b7a2.probe('path_null')
    assert rc == 0 and rows['11']['status'] == 'ja', rows
    assert 'PATH-Eintraege entfernt: 0' in rows['11']['text']


# --- Fund 5 (cr-5, Audit ec8a0c067bba): Pfad nach Zeilenumbruch oder Tabulator ------------------------

def test_probe_pfad_treffer_erkennt_pfad_nach_zeilenumbruch_und_tabulator(b7a2):
    """Fehler, den nur dieser Test faengt (Fund 5, cr-5, Audit ec8a0c067bba): die Suche lief auf dem
    serialisierten JSON-Text, in dem Zeilenumbruch/Tab zum Escape `/n` bzw. `/t` wurden — der
    Buchstabe stand direkt vor dem Pfad und galt als Pfad-Fortsetzung, der Treffer wurde verworfen.
    Jetzt: gesucht wird in den rohen Feldwerten (Befehl, dekodierte Eingabe, cwd, Schreibziele);
    ein Pfad direkt nach Zeilenumbruch oder Tabulator zaehlt."""
    ticket = str(b7a2.ticket).replace('\\', '/')
    ort = str(b7a2.s['ort']).replace('\\', '/')
    befehl = 'echo probe\n%s/mutate.py --probe\necho tab\t%s/x.sh' % (ticket, ort)
    (b7a2.ticket / '.claude' / 'settings.json').write_text(json.dumps({'hooks': {'SessionStart': [
        {'hooks': [{'type': 'command', 'command': befehl}]}]}}))
    rc, rows, w = b7a2.probe('zeilenumbruch_tab')
    assert rc == 1 and rows['11']['status'] == 'nein', (rc, rows['11']['text'])
    assert 'Pfade auf das Original: 2' in rows['11']['text'], rows['11']['text']
    assert len(b7a2.seen) == 0, 'Hook mit Original-Pfad hinter Zeilenumbruch/Tab darf nicht starten'
    prot = json.loads((w / '_probe' / 'ks_bau_ticket_aufrufe.json').read_text(encoding='utf-8'))
    assert prot[0]['nicht_gelaufen'] is True and prot[0]['treffer'] == 2


# --- Fund 8 (cr-8): bash ausdruecklich aufgeloest, WSL-Starter nie -----------------------------------

def test_probe_startet_hooks_mit_aufgeloestem_bash_ohne_wsl_starter(b7a2):
    """Fehler, den nur dieser Test faengt (Fund 8, cr-8): `subprocess.run(['bash', ...])` suchte den
    WSL-Starter (`C:\\Windows\\System32\\bash.exe`) vor Git-Bash. Aufgeloest wird jetzt mit derselben
    Aufloesung wie `scripts/hooks/codex_user_einstieg.py` (importiert, nicht kopiert)."""
    from scripts.hooks import codex_user_einstieg as codex_einstieg
    rc, rows, w = b7a2.probe('bash')
    assert rc == 0 and rows['11']['status'] == 'ja', rows['11']['text']
    assert len(b7a2.seen) == 1
    argv, kw = b7a2.seen[0]
    soll = codex_einstieg._bash()
    assert soll and argv[0] == soll, (argv[0], soll)      # importierte Aufloesung, kein blosses 'bash'
    assert 'system32' not in argv[0].casefold()


# --- Fund 9 (cr-9): Pfad-Treffer nur an der Pfadgrenze -----------------------------------------------

def test_probe_pfad_treffer_nur_an_der_pfadgrenze(b7a2):
    """Fehler, den nur dieser Test faengt (Fund 9, cr-9): der Pfad-Vergleich zaehlte Teilzeichenketten,
    deshalb traf der echte Ort `.../grenze` auch in `.../grenze_probe/...` — jeder Hook wurde als
    "nicht gelaufen" abgelehnt, obwohl der kopierte Pfad nur denselben ANFANG traegt.Jetzt zaehlt ein
    Treffer nur an einer Pfadgrenze."""
    grenze = b7a2.s['ort'].parent / 'grenze'
    git(b7a2.klon, 'worktree', 'add', '-qb', 'grenze', str(grenze))
    (grenze / '.claude').mkdir()
    (grenze / '.claude' / 'settings.json').write_text(json.dumps({'hooks': {
        'SessionStart': [{'hooks': [{'type': 'command', 'command': 'printf "%s" "$CLAUDE_PROJECT_DIR"'}]}]}}))
    rc, rows, w = b7a2.probe('grenze_probe', ticket_pfad=grenze)    # Wegwerf-Ort beginnT mit dem Ticket-Pfad
    assert rc == 0 and rows['11']['status'] == 'ja', rows['11']['text']
    assert len(b7a2.seen) == 1                                      # Hooks laufen, statt "nicht gelaufen"
    prot = json.loads((w / '_probe' / 'ks_bau_ticket_aufrufe.json').read_text(encoding='utf-8'))
    assert all(not e.get('nicht_gelaufen') for e in prot)


# Betroffene Stellen und Abhaengigkeiten (Audit-Nachbesserung 6.1):
# oa._install_schutz -> Plan.ableitung["hauptordner"]; up.probe -> lokales
# bare-Repo -> oa.main/installierte_pruefen -> zeile_1_2. Beide Testdateien,
# Doku 11v/11x. Weitere Konfiguration, Hooks, Kern, neue Schalter: leer.
# Gefangener Fehler: Die Umzugs-Probe klont die installierte Kopie heute aus dem Netz.
# Naechster: test_t61_7_probe_nutzt_lokales_bare_repo_und_pruefen_rc_0
# gibt --repo vor und ersetzt Zeile 7. Plan Beispiel 3: Werkstatt statt Kopie.
@pytest.mark.parametrize('ausdruecklich', [False, True])
def test_ohne_repo_kommen_vorlagen_aus_der_werkstatt(tmp_path, monkeypatch, capsys, ausdruecklich):
    s = baue_system(tmp_path / 'welt')
    code = tmp_path / 'code'
    (code / 'scripts').mkdir(parents=True)
    for rel in ('scripts/codex_haken_einrichten.py', 'utils.py', up.oa.PROM_REGELN_REL):
        ziel = code / rel
        ziel.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(os.path.join(REPO, rel), ziel)
    if ausdruecklich:
        shutil.copytree(s['haupt'] / 'docs', code / 'docs')
    monkeypatch.setattr(up, '__file__', str(code / 'scripts/ks_umzugs_probe.py'))
    monkeypatch.setattr(up.oa, '_repo_vorgabe', lambda: str(code))
    monkeypatch.setenv('KS_AUFTRAG_ORT', str(s['haupt']))
    gesehen = []

    def kind(skript, args, env):
        assert ('--repo' in args) is ausdruecklich
        with monkeypatch.context() as m:
            for k, v in env.items():
                m.setenv(k, v)
            rc = up.oa.main(args)
        out = capsys.readouterr().out
        gesehen.append((args[0], rc))
        return SimpleNamespace(returncode=rc, stdout=out, stderr='')

    monkeypatch.setattr(up, '_kind', kind)
    monkeypatch.setattr(up, 'baue_umgebung', lambda *a: {'ok': True, 'text': 'ausserhalb Testgrenze'})
    for nr in ('3', '4', '8', '9', '10', '10b'):
        monkeypatch.setattr(up, 'zeile_' + nr, lambda *a, nr=nr: up._zeile(nr, True, 0, 'ausserhalb Testgrenze'))
    monkeypatch.setattr(up, 'zeile_5', lambda *a: (up._zeile('5', True, 0, 'ausserhalb Testgrenze'), {}))
    w = tmp_path / 'wegwerf'
    args = SimpleNamespace(quelle_haupt=str(s['haupt']), alt_ort=[str(s['ort'])],
                           repo=str(code) if ausdruecklich else None,
                           arbeitsordner=list(map(str, s['arbeit'])), fremd_probe=str(s['fremd']),
                           wegwerf_ort=str(w), venv_weg='venv', claude_projekte=str(s['claude']))
    zeilen, _ = up.probe(args)
    assert gesehen == [('anwenden', 0), ('pruefen', 0), ('erzeugen', 0), ('erzeugen', 0)]
    assert next(z for z in zeilen if z['nr'] == '7')['status'] == 'ja'
    assert list((w / up.PROBE_ORDNER / up.ABGLEICH_ZIEL / 'aufgaben').glob('*.xml'))


# Naechster: test_ohne_repo_kommen_vorlagen_aus_der_werkstatt prueft keinen
# defekten Kopierstand und fuehrt Kind-Umgebungen nur im Elternprozess nach.
# R7 Punkt 2: „Fehlt dort docs/worker, muss die Probe rot sein.“
@pytest.mark.parametrize('ohne_vorlagen', [False, True])
def test_probe_liest_die_kopie_nicht_das_echte_system(tmp_path, monkeypatch, ohne_vorlagen):
    s = baue_system(tmp_path / 'welt')
    w = tmp_path / 'wegwerf'
    haupt = w / 'Bau_System'
    monkeypatch.setenv('KS_AUFTRAG_ORT', str(s['haupt']))
    monkeypatch.setenv('REPO_ROOT', str(s['haupt']))
    monkeypatch.setenv('KS_SYSTEM_ORT', str(s['ort']))
    original_kopieren = up.kopiere_baum

    def kopieren(quelle, ziel, wegwerf):
        original_kopieren(quelle, ziel, wegwerf)
        if os.path.normcase(os.path.abspath(ziel)) == os.path.normcase(str(haupt)):
            if ohne_vorlagen:
                # Eigene, nie versionierte Wegwerf-Kopie; nicht die Quelle.
                shutil.rmtree(haupt / 'docs/worker')
            else:
                for p in (haupt / 'docs/worker').glob('*.task.xml'):
                    p.write_text(p.read_text(encoding='utf-8') + '<!-- KOPIE -->', encoding='utf-8')

    monkeypatch.setattr(up, 'kopiere_baum', kopieren)
    gesehen = []
    original_kind = up._kind

    def kind(skript, args, env):
        if os.path.basename(skript) == 'ks_ort_abgleich.py':
            # V1: echte Kindprozesse noetig, um geerbte Orts-Variablen zu pruefen.
            k = original_kind(skript, args, env)
            gesehen.append((args[0], k.returncode, dict(env)))
            return k
        raise AssertionError('unerwarteter Kindprozess')

    monkeypatch.setattr(up, '_kind', kind)
    monkeypatch.setattr(up, 'baue_umgebung', lambda *a: {'ok': True, 'text': 'ausserhalb Testgrenze'})
    for nr in ('3', '4', '8', '9', '10', '10b'):
        monkeypatch.setattr(up, 'zeile_' + nr, lambda *a, nr=nr: up._zeile(nr, True, 0, 'ausserhalb Testgrenze'))
    monkeypatch.setattr(up, 'zeile_5', lambda *a: (up._zeile('5', True, 0, 'ausserhalb Testgrenze'), {}))
    args = SimpleNamespace(quelle_haupt=str(s['haupt']), alt_ort=[str(s['ort'])], repo=None,
                           arbeitsordner=list(map(str, s['arbeit'])), fremd_probe=str(s['fremd']),
                           wegwerf_ort=str(w), venv_weg='venv', claude_projekte=str(s['claude']))
    zeilen, _ = up.probe(args)
    status = {z['nr']: z['status'] for z in zeilen}
    if ohne_vorlagen:
        assert status['1'] == status['7'] == 'nein', zeilen
        assert gesehen and all(rc != 0 for _, rc, _ in gesehen)
    else:
        assert status['1'] == status['7'] == 'ja', zeilen
        assert [(modus, rc) for modus, rc, _ in gesehen] == [
            ('anwenden', 0), ('pruefen', 0), ('erzeugen', 0), ('erzeugen', 0)]
        for ziel in (w / up.PROBE_ORDNER / up.ABGLEICH_ZIEL,
                     w / up.PROBE_ORDNER / 'zwei/ziel_ort_a',
                     w / up.PROBE_ORDNER / 'zwei/ziel_ort_b'):
            xml = list((ziel / 'aufgaben').glob('*.xml'))
            assert xml and all('KOPIE' in p.read_text(encoding='utf-8') for p in xml)
    assert all(env.get('KS_AUFTRAG_ORT') == str(haupt) and 'REPO_ROOT' not in env
               for _, _, env in gesehen)
    assert os.environ['KS_AUFTRAG_ORT'] == os.environ['REPO_ROOT'] == str(s['haupt'])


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
