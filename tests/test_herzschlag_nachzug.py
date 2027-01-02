"""#5840: Nachzug des Herzschlag-Klons an Wegwerf-Repos.

Gefangene Fehler: Vorspulen im falschen Fall, stiller Fehler, Exit ungleich 0,
Merge nach abgebrochenem Abruf. Naechster Bestand: die Tests zu
`_hauptordner_nachziehen()` pruefen weder Protokoll, eigene Abruf-Grenze noch Exit.
"""
import json
import os
import shutil
import subprocess
import sys
import threading
import types

import pytest

from _prozess import TOT, griffe_bis_testende, halte
from _warten import warte_bis
import herzschlag_nachzug as hn
import otel_collector as oc
import welle_merge as wm
from start_hilfe import verborgen_kwargs

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="ff-only, Arbeitsbaum-Schutz und Prozessbaum-Abbruch brauchen echtes git und echte Kinder",
    zustaendig="ticket-5840",
)

# 120 s: Wert aus H6 (Fake-gh-Helfer); nur damit ein Haenger rot endet.
GIT_S = 120


def git(cwd, *args):
    p = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
                       cwd=str(cwd), capture_output=True, text=True, encoding="utf-8",
                       errors="replace", stdin=subprocess.DEVNULL, timeout=GIT_S,
                       **verborgen_kwargs())
    assert p.returncode == 0, (args, p.stdout, p.stderr)
    return p.stdout.strip()


def landen(repo, datei, inhalt):
    (repo / datei).write_text(inhalt, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", inhalt)


@pytest.fixture(autouse=True)
def umgebung(monkeypatch):
    # nachziehen() setzt diese Werte; so stellt monkeypatch den alten Stand wieder her.
    for name in hn.GIT_UMGEBUNG:
        monkeypatch.setenv(name, "vorher")


@pytest.fixture(autouse=True)
def abgleiche(monkeypatch):
    # nachziehen() ruft den Sammel-Dienst-Abgleich (#5849): nie den echten Dienst anfassen.
    aufrufe = []
    monkeypatch.setattr(oc, "abgleichen", lambda: aufrufe.append(1))
    return aufrufe


@pytest.fixture
def welt(tmp_path):
    """origin (bare) + Klon auf main, der einen Commit hinten liegt."""
    origin, klon, zweiter = tmp_path / "origin.git", tmp_path / "klon", tmp_path / "zweiter"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    git(tmp_path, "init", "-q", "-b", "main", str(klon))
    landen(klon, "datei.txt", "eins")
    git(klon, "remote", "add", "origin", str(origin))
    git(klon, "push", "-q", "-u", "origin", "main")
    git(tmp_path, "clone", "-q", str(origin), str(zweiter))
    landen(zweiter, "datei.txt", "zwei")
    git(zweiter, "push", "-q", "origin", "main")
    return klon


def zeilen(tmp_path):
    pfad = tmp_path / "ablage_zustand" / hn.PROTOKOLL_NAME
    return [json.loads(z) for z in pfad.read_text(encoding="utf-8").splitlines()]


def merge_zaehlen(monkeypatch):
    echt, aufrufe = wm._hauptordner_nachziehen, []

    def zaehlend(klon):
        aufrufe.append({n: os.environ[n] for n in hn.GIT_UMGEBUNG})
        return echt(klon)

    monkeypatch.setattr(wm, "_hauptordner_nachziehen", zaehlend)
    return aufrufe


FAELLE = {
    # Fall: (Endereignis, Teil des Grunds)
    "hinten": ("nachzug_neu", "nachgezogen"),
    "aktuell": ("nachzug_unveraendert", None),
    "dirty": ("nachzug_fehler", "getrackte lokale Aenderungen"),
    "abgezweigt": ("nachzug_fehler", "nicht vorspulbar"),
    "anderer_zweig": ("nachzug_fehler", "nicht auf main"),
    "kein_netz": ("nachzug_fehler", "git fetch endet mit"),
    "arbeitsbaum": ("nachzug_fehler", "core.worktree"),
    "gesperrt": ("nachzug_fehler", "TimeoutError"),
}


@pytest.mark.parametrize("fall", FAELLE)
def test_nachzug_faelle(monkeypatch, tmp_path, welt, fall):
    klon = welt
    sperre = None
    if fall == "aktuell":
        git(klon, "pull", "-q", "--ff-only")
    elif fall == "dirty":
        (klon / "datei.txt").write_text("eigene Aenderung", encoding="utf-8")
    elif fall == "abgezweigt":
        landen(klon, "eigen.txt", "eigener Commit")
    elif fall == "anderer_zweig":
        git(klon, "checkout", "-q", "-b", "nebenher")
    elif fall == "kein_netz":
        git(klon, "remote", "set-url", "origin", str(tmp_path / "gibt-es-nicht.git"))
    elif fall == "arbeitsbaum":
        fremd = tmp_path / "fremd"
        fremd.mkdir()
        shutil.copy(klon / "datei.txt", fremd / "datei.txt")
        git(klon, "config", "core.worktree", str(fremd))
    elif fall == "gesperrt":
        sperre = wm.MainTxnLock(str(klon), timeout=0).__enter__()
        monkeypatch.setattr(hn, "SPERRE_S", 0)

    def stand():
        return git(klon, "--git-dir", str(klon / ".git"), "rev-parse", "HEAD")

    vorher = stand()
    inhalt = (klon / "datei.txt").read_text(encoding="utf-8")
    merges = merge_zaehlen(monkeypatch)
    try:
        assert hn.nachziehen(str(klon)) == 0
    finally:
        if sperre:
            sperre.__exit__(None, None, None)

    ereignis, grund = FAELLE[fall]
    start, ende = zeilen(tmp_path)
    assert (start["ereignis"], ende["ereignis"]) == ("nachzug_start", ereignis)
    if grund:
        assert grund in ende["grund"]
    if fall == "hinten":
        assert (ende["alt"], ende["neu"]) == (vorher, stand()) and vorher != stand()
        assert (klon / "datei.txt").read_text(encoding="utf-8") == "zwei"
        assert merges == [hn.GIT_UMGEBUNG]
    else:
        assert stand() == vorher
        assert (klon / "datei.txt").read_text(encoding="utf-8") == inhalt
    if fall in ("kein_netz", "gesperrt"):
        assert merges == []


@pytest.mark.parametrize("kaputt", ["def (\n", "raise ImportError('fehlt')\n"],
                         ids=["syntax", "import"])
def test_kaputtes_welle_merge_protokolliert_und_endet_mit_0(tmp_path, kaputt):
    """Echter Prozess (pythonw-Huelle): belegt Exit 0 und die Ableitung aus `__file__`."""
    skripte = tmp_path / "klon" / "scripts"
    skripte.mkdir(parents=True)
    shutil.copy(hn.__file__, skripte / "herzschlag_nachzug.py")
    (skripte / "welle_merge.py").write_text(kaputt, encoding="utf-8")
    # Eigener Prozess: Attrappe statt des echten Dienst-Abgleichs (#5849).
    (skripte / "otel_collector.py").write_text("def abgleichen():\n    pass\n", encoding="utf-8")
    p =subprocess.run([sys.executable, "-B", str(skripte / "herzschlag_nachzug.py")],
                       capture_output=True, stdin=subprocess.DEVNULL, timeout=GIT_S,
                       **verborgen_kwargs())
    assert p.returncode == 0, p.stderr
    start, ende = zeilen(tmp_path)
    assert (start["ereignis"], ende["ereignis"]) == ("nachzug_start", "nachzug_fehler")
    assert ende["grund"].startswith(("SyntaxError", "ImportError"))


def test_nachziehen_ruft_abgleichen_und_haelt_anmelden_nicht_auf(monkeypatch, tmp_path, abgleiche):
    """Faengt: kein Abgleich nach (auch gescheitertem) Abruf; sein Fehler haelt `anmelden` auf."""
    klon = str(tmp_path / "kein-repo")  # Abruf scheitert wie ohne Netz
    assert hn.nachziehen(klon) == 0
    assert abgleiche == [1]

    def kaputt():
        raise RuntimeError("Dienst kaputt")

    monkeypatch.setattr(oc, "abgleichen", kaputt)
    assert hn.nachziehen(klon) == 0
    ende = zeilen(tmp_path)[-1]
    assert (ende["ereignis"], ende["grund"]) == ("dienst_fehler", "RuntimeError: Dienst kaputt")


# Audit 3d58654bb57f, gc-r0-s1-v0-1 (blockiertes Laufwerk). Nachbar: test_nachziehen_ruft_abgleichen_und_haelt_anmelden_nicht_auf.
def test_haengender_abgleich_endet_an_der_frist(monkeypatch, tmp_path):
    weiter = threading.Event()
    # 5 s Deckel: ohne Frist im Code kehrt der Aufruf so rot zurueck statt zu haengen.
    monkeypatch.setattr(oc, "abgleichen", lambda: weiter.wait(5))
    monkeypatch.setattr(hn, "DIENST_FRIST_S", 0.05, raising=False)
    try:
        assert hn.nachziehen(str(tmp_path / "kein-repo")) == 0
        ende = zeilen(tmp_path)[-1]
    finally:
        weiter.set()
    assert ende["ereignis"] == "dienst_fehler" and "Frist" in ende["grund"]


# Audit 3d58654bb57f, gc-r0-s1-v0-1. Nachbar: test_kaputtes_welle_merge_protokolliert_und_endet_mit_0.
@pytest.mark.parametrize("wo", ["import", "lauf"])
def test_prozess_endet_trotz_haengendem_faden(tmp_path, wo):
    """Echter Prozess: er endet an der Frist, und der haengende Faden laeuft danach nicht weiter."""
    skripte = tmp_path / "klon" / "scripts"
    skripte.mkdir(parents=True)
    shutil.copy(hn.__file__, skripte / "herzschlag_nachzug.py")
    (skripte / "welle_merge.py").write_text("raise ImportError('fehlt')\n", encoding="utf-8")
    marke = tmp_path / "weitergelaufen"
    haengen = ("import threading\nthreading.Event().wait(20)\n"
               f"open({str(marke)!r}, 'w').close()\n")
    attrappe = (haengen + "def abgleichen():\n    pass\n" if wo == "import" else
                "def abgleichen():\n" + "".join("    " + z + "\n" for z in haengen.splitlines()))
    (skripte / "otel_collector.py").write_text(attrappe, encoding="utf-8")
    lauf = ("import sys; sys.path.insert(0, sys.argv[1]); import herzschlag_nachzug as hn; "
            "hn.DIENST_FRIST_S = 0.2; raise SystemExit(hn.main())")
    p = subprocess.run([sys.executable, "-B", "-c", lauf, str(skripte)], capture_output=True,
                       stdin=subprocess.DEVNULL, timeout=GIT_S, check=False, **verborgen_kwargs())
    assert p.returncode == 0, p.stderr
    assert not marke.exists()
    ende = zeilen(tmp_path)[-1]
    assert ende["ereignis"] == "dienst_fehler" and "Frist" in ende["grund"]


# Audit e6422dd7cdef (Faden startet nicht). Nachbar: test_nachziehen_ruft_abgleichen_und_haelt_anmelden_nicht_auf.
def test_faden_startet_nicht_bleibt_exit_0(monkeypatch, tmp_path, abgleiche):
    class Voll(threading.Thread):
        def start(self):
            raise RuntimeError("can't start new thread")

    monkeypatch.setattr(hn, "threading", types.SimpleNamespace(Thread=Voll))
    assert hn.nachziehen(str(tmp_path / "kein-repo")) == 0
    ende = zeilen(tmp_path)[-1]
    assert (ende["ereignis"], ende["grund"]) == ("dienst_fehler", "RuntimeError: can't start new thread")
    assert abgleiche == []


def test_klon_kommt_aus_dem_skriptpfad(monkeypatch, tmp_path):
    klone = []
    monkeypatch.setattr(hn, "__file__", str(tmp_path / "erfunden" / "scripts" / "x.py"))
    monkeypatch.setattr(hn, "nachziehen", lambda klon: klone.append(klon) or 0)
    assert hn.main() == 0
    assert klone == [str(tmp_path / "erfunden")]


def test_kein_anmeldefenster_beim_abruf(monkeypatch, welt):
    """Faengt: Git Credential Manager oeffnet je Takt ein Anmeldefenster."""
    monkeypatch.setenv("GCM_INTERACTIVE", "vorher")
    echt, gesehen = hn._warten, []

    def warten(prozess, sekunden):
        if "fetch" in prozess.args:
            gesehen.append(os.environ.get("GCM_INTERACTIVE"))
        return echt(prozess, sekunden)

    monkeypatch.setattr(hn, "_warten", warten)
    assert hn.nachziehen(str(welt)) == 0
    assert gesehen == ["never"]


def test_abruf_ohne_sperre_und_protokoll_nennt_den_eigenen_schritt(monkeypatch, tmp_path, welt):
    """Faengt: haengender Abruf blockiert Landungen; fremder Nachzug als eigener protokolliert."""
    echt = hn._warten

    def warten(prozess, sekunden):
        echt(prozess, sekunden)
        if "fetch" in prozess.args:  # Waehrend des Abrufs zieht ein anderer nach.
            with wm.MainTxnLock(str(welt), timeout=0):
                git(welt, "merge", "-q", "--ff-only", "refs/remotes/origin/main")

    monkeypatch.setattr(hn, "_warten", warten)
    assert hn.nachziehen(str(welt)) == 0
    ende = zeilen(tmp_path)[-1]
    assert ende["ereignis"] == "nachzug_unveraendert", ende
    assert ende["stand"] == git(welt, "rev-parse", "HEAD")


# Ersatz fuer git: beim Abruf ein Enkel (wie git-remote-https), der haengen bleibt.
FAKE_GIT = """import subprocess, sys, time
from pathlib import Path
if "fetch" not in sys.argv:
    sys.exit(subprocess.run(["git", *sys.argv[1:]]).returncode)
enkel = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
ziel = Path(__file__).with_name("enkel.pid")
ziel.with_suffix(".neu").write_text(str(enkel.pid))
ziel.with_suffix(".neu").replace(ziel)
time.sleep(60)
"""


def test_fetch_grenze_ohne_merge(monkeypatch, tmp_path, welt):
    fake = tmp_path / "fake_git.py"
    fake.write_text(FAKE_GIT, encoding="utf-8")
    pid_datei = tmp_path / "enkel.pid"
    monkeypatch.setattr(hn, "GIT", [sys.executable, str(fake)])
    merges = merge_zaehlen(monkeypatch)
    echt = hn._warten
    grenzen, griffe = [], []

    def grenze_erreicht(prozess, sekunden):
        if "fetch" not in prozess.args:
            return echt(prozess, sekunden)
        # Statt 240 s zu warten: Ablauf melden, sobald der Enkel wirklich laeuft.
        warte_bis(pid_datei.exists, GIT_S, "Enkel nicht gestartet")
        griffe.append(halte(int(pid_datei.read_text())))
        grenzen.append(sekunden)
        raise subprocess.TimeoutExpired(prozess.args, sekunden)

    monkeypatch.setattr(hn, "_warten", grenze_erreicht)
    vorher = git(welt, "rev-parse", "HEAD")
    with griffe_bis_testende():
        assert hn.nachziehen(str(welt)) == 0
        warte_bis(lambda: griffe[0].zustand() == TOT, GIT_S, "Enkel lebt nach Abbruch")

    assert grenzen == [240]
    assert merges == []
    assert git(welt, "rev-parse", "HEAD") == vorher
    ende = zeilen(tmp_path)[-1]
    assert ende["ereignis"] == "nachzug_fehler"
    assert ende["grund"].endswith("git fetch ohne Ende nach 240 s")
