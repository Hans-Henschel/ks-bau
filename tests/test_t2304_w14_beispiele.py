"""W14 E1/E2: bewegter Fetch-Ref und Git-eigene Lock-Wartezeit.

Git bleibt echt; nur Beispiele 1, 2 und 5 ersetzen die Wettlauf-Ausgabe.
Grenze: keine Aussage zu Mehr-Set-Last oder Sperrdauern auf Hans' Rechner.
"""
from __future__ import annotations

import subprocess
import threading
from pathlib import Path

import pytest

from test_schlank_w2_landung import _git, welt_aufbauen
import test_ticket_sitzung_fremd as fremd

# Die Exit-Code-Konsumentenprobe braucht ihre eigene Bau-System-Welt.
welt = fremd.welt
w = fremd.w
integritaet_im_main = fremd.integritaet_im_main
import welle_merge

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Echte Git-Refs und Sperrdateien in Wegwerf-Repos; Git muss selbst warten",
    zustaendig="t2304-W14",
)
REF = "refs/remotes/origin/main"


@pytest.fixture
def welt14(tmp_path_factory, monkeypatch, request):
    # Kurzer Wegwerf-Pfad: der bestehende 200-Zeichen-Fehlertext soll main.lock
    # enthalten, nicht bereits mitten im pytest-Testnamen abgeschnitten werden.
    ziel = tmp_path_factory.mktemp("w14")
    return welt_aufbauen(ziel, monkeypatch, request)


def _spion(monkeypatch, fehler=None):
    """Git-Grenze beobachten; optional einen Wettlauf pro Fetch ausloesen."""
    echt = welle_merge._git
    aufrufe = []
    ergebnisse = []

    def git(args, cwd=None):
        if "fetch" in args:
            aufrufe.append(list(args))
            if fehler is not None:
                meldung = fehler(len(aufrufe))
                if meldung is not None:
                    r = subprocess.CompletedProcess(args, 1, "", meldung)
                    ergebnisse.append(r)
                    return r
            r = echt(args, cwd=cwd)
            ergebnisse.append(r)
            return r
        return echt(args, cwd=cwd)

    monkeypatch.setattr(welle_merge, "_git", git)
    return aufrufe, ergebnisse


def _neuer_stand(welt):
    """Neue origin-Spitze ohne vorzeitiges Aktualisieren des Tracking-Refs."""
    kopf = _git(welt.bare, "rev-parse", "refs/heads/main")
    baum = _git(welt.haupt, "rev-parse", "HEAD^{tree}")
    neu = _git(welt.haupt, "commit-tree", baum, "-p", kopf, "-m", "fremd")
    _git(welt.bare, "fetch", str(welt.haupt), f"{neu}:refs/heads/main")
    return neu


def _wettlauf(welt, anzahl, bewegt=True):
    # Echte unterschiedliche Commit-Refs statt erfundener rev-parse-Ausgaben.
    baum = _git(welt.haupt, "rev-parse", "HEAD^{tree}")

    def fehler(n):
        if n > anzahl:
            return None
        alt = _git(welt.haupt, "rev-parse", REF)
        neu = _git(welt.haupt, "commit-tree", baum, "-p", alt, "-m", f"Rennen {n}")
        if bewegt:
            _git(welt.haupt, "update-ref", REF, neu, alt)
            _git(welt.bare, "fetch", str(welt.haupt), f"{neu}:refs/heads/main")
        return f"error: cannot lock ref '{REF}': is at {neu} but expected {alt}\n"

    return fehler


def _nachzug(welt):
    return welle_merge._hauptordner_nachziehen(str(welt.haupt))


def _sperrdatei(welt):
    pfad = Path(_git(welt.haupt, "rev-parse", "--path-format=absolute", "--git-path", REF + ".lock"))
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text("belegt", encoding="ascii")
    return pfad


def _pr_landen_mit_nachzug(welt, monkeypatch, nachzug):
    """Erst am Nachzug eingreifen, nicht am separaten Vorpruefungs-Fetch."""
    monkeypatch.setattr(welle_merge, "_hauptordner_nachziehen", nachzug)
    kopf = _git(welt.haupt, "rev-parse", "HEAD")
    return welle_merge.pr_landen(str(welt.haupt), str(welt.haupt), "ticket/9001-w14", kopf, titel="W14")


def _exit_4(w, monkeypatch, status):
    # Konsumentengrenze: denselben Status durch das echte ticket_sitzung.main treiben.
    assert status == "NACHZUG_OFFEN"
    fremd.fremd_ticket(w)
    rc, _ = fremd._landen_mit(w, monkeypatch, status=status)
    assert rc == 4


def test_beispiel_1_stand_verschoben_mit_bewegung_gelingt(welt14, monkeypatch, capsys):
    welt = welt14
    aufrufe, _ = _spion(monkeypatch, _wettlauf(welt, 1))
    assert _nachzug(welt) == (True, "nachgezogen")
    assert len(aufrufe) == 2
    zeilen = capsys.readouterr().out.splitlines()
    assert len(zeilen) == 1
    assert "Stand verschoben" in zeilen[0] and "Versuch 2" in zeilen[0]


def test_beispiel_2_gleiche_meldung_ohne_bewegung_laut(welt14, w, monkeypatch):
    welt = welt14
    echt_git = welle_merge._git
    aufrufe, _ = _spion(monkeypatch, _wettlauf(welt, 1, bewegt=False))
    ok, grund = _nachzug(welt)
    assert not ok and grund.startswith("fetch origin main gescheitert: ")
    assert "gleiche Meldung bei unverändertem Stand" in grund
    assert len(aufrufe) == 1
    monkeypatch.setattr(welle_merge, "_git", echt_git)
    echt = welle_merge._hauptordner_nachziehen
    ergebnis = []

    def nachzug(haupt):
        with monkeypatch.context() as m:
            erneut, _ = _spion(m, _wettlauf(welt, 1, bewegt=False))
            ergebnis.append(echt(haupt))
            assert len(erneut) == 1
            return ergebnis[-1]

    r = _pr_landen_mit_nachzug(welt, monkeypatch, nachzug)
    assert ergebnis[0][0] is False
    assert "gleiche Meldung bei unverändertem Stand" in ergebnis[0][1]
    assert r.status == "NACHZUG_OFFEN" and ergebnis[0][1] in r.message
    _exit_4(w, monkeypatch, r.status)


def test_beispiel_3_kurze_sperre_git_wartet(welt14, monkeypatch):
    welt = welt14
    _neuer_stand(welt)
    sperre = _sperrdatei(welt)
    aufrufe, _ = _spion(monkeypatch)
    # 0,5 s ist der Pruefgegenstand (kurz gehaltene Sperre), keine Synchronisation.
    timer = threading.Timer(0.5, sperre.unlink)
    timer.start()
    try:
        assert _nachzug(welt) == (True, "nachgezogen")
        assert len(aufrufe) == 1
        assert aufrufe[0][:4] == ["-C", str(welt.haupt), "-c", "core.filesRefLockTimeout=2000"]
        assert not sperre.exists()
    finally:
        timer.cancel()
        timer.join()
        sperre.unlink(missing_ok=True)


def test_beispiel_4_lange_sperre_laut(welt14, w, monkeypatch):
    welt = welt14
    _neuer_stand(welt)
    vorher = _git(welt.haupt, "rev-parse", "main")
    sperre = _sperrdatei(welt)
    aufrufe, _ = _spion(monkeypatch)
    try:
        ok, grund = _nachzug(welt)
        assert not ok and grund.startswith("fetch origin main gescheitert: ")
        assert "Unable to create" in grund and "main.lock" in grund
        assert len(aufrufe) == 1
        assert _git(welt.haupt, "rev-parse", "main") == vorher
    finally:
        sperre.unlink()
    echt = welle_merge._hauptordner_nachziehen

    def nachzug(haupt):
        _neuer_stand(welt)
        pfad = _sperrdatei(welt)
        try:
            return echt(haupt)
        finally:
            pfad.unlink()

    r = _pr_landen_mit_nachzug(welt, monkeypatch, nachzug)
    assert r.status == "NACHZUG_OFFEN" and "main.lock" in r.message
    assert _git(welt.haupt, "rev-parse", "main") == vorher
    _exit_4(w, monkeypatch, r.status)


def test_beispiel_5_vier_verschiebungen_dann_gelingt(welt14, monkeypatch, capsys):
    welt = welt14
    aufrufe, _ = _spion(monkeypatch, _wettlauf(welt, 4))
    assert _nachzug(welt) == (True, "nachgezogen")
    assert len(aufrufe) == 5
    zeilen = capsys.readouterr().out.splitlines()
    assert len(zeilen) == 4
    for n, zeile in enumerate(zeilen, 2):
        assert "Stand verschoben" in zeile and f"Versuch {n}" in zeile


def test_beispiel_6_anderer_fehler_unveraendert(welt14, monkeypatch):
    welt = welt14
    _git(welt.haupt, "remote", "remove", "origin")
    aufrufe, ergebnisse = _spion(monkeypatch)
    ok, grund = _nachzug(welt)
    assert not ok and len(aufrufe) == 1
    assert grund == "fetch origin main gescheitert: " + welle_merge.gekappt(ergebnisse[0].stderr.strip(), 200)


def test_beispiel_7_normalfall_ein_fetch(welt14, monkeypatch, capsys):
    welt = welt14
    neu = _neuer_stand(welt)
    aufrufe, _ = _spion(monkeypatch)
    assert _nachzug(welt) == (True, "nachgezogen")
    assert len(aufrufe) == 1
    assert _git(welt.haupt, "rev-parse", "main") == neu
    ausgabe = capsys.readouterr()
    assert ausgabe.out == ausgabe.err == ""


def test_beispiel_8_nachzug_offen_unveraendert(welt14, monkeypatch):
    welt = welt14
    vorher = _git(welt.haupt, "rev-parse", "main")
    datei = welt.haupt / "akte.txt"
    datei.write_text("lokal\n", encoding="utf-8")
    assert _nachzug(welt) == (False, "Hauptordner hat getrackte lokale Aenderungen — nicht vorspulbar, nichts ueberschrieben")
    assert datei.read_text(encoding="utf-8") == "lokal\n"
    _git(welt.haupt, "checkout", "--", "akte.txt")
    _git(welt.haupt, "commit", "--allow-empty", "-m", "nur lokal")
    lokal = _git(welt.haupt, "rev-parse", "main")
    _git(welt.haupt, "reset", "--hard", vorher)
    neu = _neuer_stand(welt)
    _git(welt.haupt, "reset", "--hard", lokal)
    ok, grund = _nachzug(welt)
    assert not ok and grund.startswith("nicht vorspulbar: ")
    assert _git(welt.haupt, "rev-parse", "main") == lokal
    r = welle_merge._pr_nachzug_unter_g(str(welt.haupt), str(welt.haupt), "7", neu,
                                       lock_timeout=1, sperre=None, beleg="Test")
    assert r.status == "NACHZUG_OFFEN" and "nicht vorspulbar" in r.message
