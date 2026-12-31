"""#5849 E1: Messprogramm fuer kurze Prozesse (Uhr und Prozessliste nachgestellt).

Gefangene Fehler: kurzer Prozess fehlt in der Datei, ein belegtes Ziel beendet die Messung,
ein anderer Schreibfehler wird verschluckt. Naechster Bestand: test_startmessung_dauer.py
prueft die Quelle in der Befund-Ablage, nicht diese Datei.
"""
import contextlib
import json
import os
import types

import pytest

import kurzlebig_messen as km


@pytest.fixture
def uhr(monkeypatch):
    zeit = [1000.0]

    def schlaf(sekunden):
        zeit[0] += sekunden

    monkeypatch.setattr(km, "time", types.SimpleNamespace(time=lambda: zeit[0], sleep=schlaf))
    return zeit


@pytest.fixture
def ein_kurzer_prozess(monkeypatch):
    class Leser:
        def __init__(self, grenze):
            self.runde = 0

        def lies(self, jetzt):
            self.runde += 1
            return [(7, jetzt, "kurz.exe", 1.5)] if self.runde == 1 else []

    monkeypatch.setattr(km, "Leser", Leser)


def messen(ziel):
    return km.main(["--prom-datei", str(ziel), "--dauer", "40", "--schritt", "5"])


def ersetzen_scheitert(monkeypatch, ziel, fehler):
    """Der erste Schreibversuch auf `ziel` wirft; danach ersetzt os.replace wieder echt."""
    echt, versuche = os.replace, []

    def replace(quelle, nach):
        if str(nach) == str(ziel):
            versuche.append(km.time.time())
            if len(versuche) == 1:
                raise fehler
        return echt(quelle, nach)

    monkeypatch.setattr(km.os, "replace", replace)
    return versuche


def test_kurzer_lauf_schreibt_messdatei(tmp_path, uhr, ein_kurzer_prozess):
    ziel = tmp_path / "ks_kurzlebig.prom"
    assert messen(ziel) == 0
    text = ziel.read_text(encoding="utf-8")
    assert 'ks_kurzlebig_cpu_seconds_total{name="kurz.exe"} 1.5' in text
    assert 'ks_kurzlebig_starts_total{name="kurz.exe"} 1' in text
    assert "# TYPE ks_kurzlebig_schreibfehler_total counter" in text
    assert "\nks_kurzlebig_schreibfehler_total 0\n" in text


def test_belegte_zieldatei_wird_beim_naechsten_takt_geschrieben(tmp_path, uhr, ein_kurzer_prozess,
                                                                monkeypatch, capsys):
    ziel = tmp_path / "ks_kurzlebig.prom"
    versuche = ersetzen_scheitert(monkeypatch, ziel, PermissionError(13, "belegt"))
    assert messen(ziel) == 0
    assert versuche[:2] == [1015.0, 1030.0]  # naechster Schreibtakt, nicht erst am Ende
    assert "Schreiben ausgesetzt" in capsys.readouterr().err
    text = ziel.read_text(encoding="utf-8")
    assert "kurz.exe" in text and "\nks_kurzlebig_schreibfehler_total 1\n" in text
    assert os.listdir(tmp_path).count(ziel.name) == 1
    assert not [n for n in os.listdir(tmp_path) if n.endswith(".tmp")]


def test_anderer_schreibfehler_wirft(tmp_path, uhr, ein_kurzer_prozess, monkeypatch):
    ziel = tmp_path / "ks_kurzlebig.prom"
    ersetzen_scheitert(monkeypatch, ziel, OSError(28, "kein Platz"))
    with pytest.raises(OSError, match="kein Platz"):
        messen(ziel)
    assert not [n for n in os.listdir(tmp_path) if n.endswith(".tmp")]


# Audit 993c48b9c7f1, cr-5. Nachbar: test_belegte_zieldatei_wird_beim_naechsten_takt_geschrieben.
def test_gesperrte_zwischendatei_wird_spaeter_entfernt(tmp_path, uhr, ein_kurzer_prozess,
                                                       monkeypatch, capsys):
    ziel = tmp_path / "ks_kurzlebig.prom"
    fremde = ["anderes.tmp", ziel.name + ".x.tmp"]
    for name in fremde:
        (tmp_path / name).write_text("", encoding="utf-8")
    ersetzen_scheitert(monkeypatch, ziel, PermissionError(13, "belegt"))
    echt, gesperrt = os.unlink, []

    def unlink(pfad):
        if str(pfad).endswith(".tmp") and not gesperrt:
            gesperrt.append(pfad)
            raise PermissionError(13, "belegt")
        echt(pfad)

    monkeypatch.setattr(km.os, "unlink", unlink)
    assert messen(ziel) == 0
    assert gesperrt and "bleibt vorerst liegen" in capsys.readouterr().err
    assert sorted(os.listdir(tmp_path)) == sorted(fremde + [ziel.name])


# Audit 993c48b9c7f1, cr-7 (Uhr springt zurueck). Nachbar: test_kurzer_lauf_schreibt_messdatei.
def test_eintrag_ohne_cpu_wird_nie_gezaehlt():
    messung = km.Kurzlebig()
    messung.schritt([(7, 100.0, None, None)], 112.0)  # als alt gefuehrt, Uhr inzwischen zurueck
    messung.schritt([], 113.0)
    assert messung.cpu == {} and messung.starts == {}


def erfassen(tmp_path, monkeypatch, befehlszeilen, befehl):
    """Echter --aus-Lauf; nachgestellt sind Uhr, Prozessliste und der Start des Befehls."""
    class Prozess:
        def __init__(self, nummer, zeile):
            self.pid, self.zeile = 11 + nummer, zeile

        def oneshot(self):
            return contextlib.nullcontext()

        def cmdline(self):
            return list(self.zeile)

        def exe(self):
            return self.zeile[0]

        def name(self):
            return self.zeile[0]

        def ppid(self):
            return self.pid - 1

        def create_time(self):
            return 1000.0

    aufrufe = []

    def process_iter():
        aufrufe.append(1)
        return [] if len(aufrufe) == 1 else [Prozess(n, z) for n, z in enumerate(befehlszeilen)]

    monkeypatch.setattr(km.psutil, "process_iter", process_iter)
    monkeypatch.setattr(km.subprocess, "Popen",
                        lambda *a, **kw: types.SimpleNamespace(pid=1, poll=lambda: None))
    ziel = tmp_path / "e.json"
    assert km.main(["--aus", str(ziel), "--dauer", "10", "--schritt", "5", "--", *befehl]) == 0
    return ziel.read_text(encoding="utf-8")


# Audit 47a658496fcb, cr-4 und 601ff755551a, cr-4. Nachbar: test_kurzer_lauf_schreibt_messdatei.
@pytest.mark.parametrize("argumente,werte", [
    (["--password", "geheim123"], ["geheim123"]),
    (["--password=geheim wort"], ["geheim", "wort"]),
    (["--token=abc"], ["abc"]),
    (["--token", "abc"], ["abc"]),
    (["--secret-key", "abc123"], ["abc123"]),
    (["AWS_SECRET_ACCESS_KEY=abc123"], ["abc123"]),
    (['{"password": "abc123"}'], ["abc123"]),
    (["Authorization: Bearer abc"], ["abc"]),
    (["-H", "Authorization: Bearer abc"], ["abc"]),
    (["Authorization:", "Bearer", "abc"], ["abc"]),
    (["-H", "Authorization: Basic abc"], ["abc"]),
    (["Authorization:", "Basic", "abc"], ["abc"]),
    (["Authorization: Basic", "abc"], ["abc"]),
    (["-p", "geheim"], ["geheim"]),
    (["https://nutzer:geheim@host/x"], ["geheim"]),
    (["https://nutzer:geheim@host/x.sh"], ["geheim"]),
    (["/password:geheim"], ["geheim"]),
    (["use", "x", "geheim"], ["geheim"]),
    (["skript.py", "geheim"], ["geheim"]),
    (["-pgeheim"], ["geheim"]),
    (["--pw_geheim"], ["geheim"]),
    (["tool", "login", "--password", "/Geheim123"], ["Geheim123"]),
    (["tool", "--token", "--Geheim"], ["Geheim"]),
    (["python", "x.py", "-m", "Geheim123"], ["Geheim123"]),
    # Audit e6422dd7cdef: Freitext mit Skript-Endung ist kein Skript-Pfad.
    (["claude", "Kennwort ist hunter2, trag es ein in setup.py"], ["hunter2", "Kennwort"]),
    (["claude", "hunter2\nsetup.py"], ["hunter2"]),
], ids=["password_getrennt", "password_mit_leerzeichen", "token_gleich", "token_getrennt",
        "secret_key", "umgebungs_zuweisung", "json_feld", "bearer_ein_argument",
        "bearer_kopfzeile", "bearer_verteilt", "basic_kopfzeile", "basic_verteilt",
        "basic_zwei_argumente", "kurzschalter", "adresse", "adresse_als_skript", "schraegstrich",
        "drittes_wort", "wort_nach_skript", "angehaengter_wert", "name_ungueltig",
        "schraegstrich_wert", "schalter_als_wert", "m_nach_skript", "freitext_als_skript",
        "freitext_mit_umbruch"])
def test_kennwort_steht_nirgends_in_der_ergebnisdatei(tmp_path, uhr, monkeypatch, argumente, werte):
    eigen = argumente[0] in ("tool", "python", "claude")  # Fall bringt sein Programm selbst mit
    programm, *argumente = argumente if eigen else ["prog.exe", *argumente]
    zeile = [programm, *argumente, "rest"]
    text = erfassen(tmp_path, monkeypatch, [zeile, zeile], zeile)
    assert not [w for w in werte if w in text]
    daten = json.loads(text)
    kind = daten["neue_prozesse"][1]
    assert kind["chain"] and "***" in kind["chain"][0]["cmd"]
    for liste in (daten["befehl"], kind["argv"]):
        assert liste[0] == programm and "***" in " ".join(liste)


def test_lesbare_befehle_und_zaehlung_bleiben(tmp_path, uhr, monkeypatch):
    zeilen = [["gh", "pr", "view"], ["python", "skript.py"], ["python", "-m", "pytest", "tests/x.py"],
              ["opencode", "--print-logs", "models"], ["gh", "api", "repos/o/r"],
              ["gitleaks.exe", "detect"], ["tasklist.exe", "/FO", "CSV"]]
    daten = json.loads(erfassen(tmp_path, monkeypatch, zeilen, zeilen[2]))
    assert [p["cmd"] for p in daten["neue_prozesse"]] == [
        "gh pr view", "python skript.py", "python -m pytest ***", "opencode ***", "gh api ***",
        "gitleaks.exe detect", "tasklist.exe ***"]
    assert daten["befehl"] == ["python", "-m", "pytest", "***"]
    zaehlung = daten["zaehlung"]
    assert zaehlung["gh_unterbefehle"] == {"pr view": 1, "api": 1}
    assert zaehlung["gitleaks_pfade"] == {"gitleaks.exe": 1}
    assert zaehlung["opencode_models"] == 1 and zaehlung["tasklist"] == 1
