"""W-KSBAU-3.1: Sortierung, nicht Export/Geheimnispruefung.

Betroffene Stellen und Abhaengigkeiten: neue Sortier-JSON -> neues Stdlib-CLI
-> diese Tests; SCRIPTS.md dokumentiert den Aufruf. Bestehende Schreiber,
Hooks, Settings, Regeln, Export-Konsumenten: leer (3.2 bleibt gesperrt).
Vorab gefangener Fehler: ohne Sortierwerkzeug liefert `pruefen` keinen
sauberen Exit 0; Archive und lokale Settings duerfen nie Produkt werden.
"""
import importlib
import io
import json
from pathlib import Path
import re
import subprocess
import sys

import pytest


pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Einziger CLI-Rauchtest: echter Python-/Git-Prozess prueft Einstieg und Repo-Sortierung gemeinsam",
    zustaendig="ticket-3545",
)


@pytest.fixture
def sortierung():
    return importlib.import_module("scripts.ks_bau_sortierung")


def regeln(*produkt, ausschluss=(), einzeln=()):
    return {
        "produkt": [{"muster": m, "grund": "Test-Produkt"} for m in produkt],
        "ausschluss": [{"muster": m, "grund": "Test-Papier"} for m in ausschluss],
        "einzeln": list(einzeln),
    }


def einzel(pfad, seite):
    return {"pfad": pfad, "seite": seite, "grund": "Test-Einzelurteil"}


def test_jede_datei_genau_eine_seite(sortierung, monkeypatch):
    dateien = ["scripts/a.py", "notizen.txt", "config/x.json"]
    r = regeln("scripts/**", einzeln=[einzel("config/x.json", "produkt")])
    assert sortierung.pruefen(dateien, r) == []
    produkt = {p for p in dateien if sortierung.seite(p, r) == "produkt"}
    papier = {p for p in dateien if sortierung.seite(p, r) == "papier"}
    assert produkt == {"scripts/a.py", "config/x.json"}
    assert papier == {"notizen.txt"}
    assert produkt | papier == set(dateien) and not produkt & papier
    r["einzeln"].append(einzel("config/x.json", "papier"))
    assert any("widerspruechlich" in b for b in sortierung.pruefen(dateien, r))
    # Prueft den Selbstpruefungs-Ablauf, nicht nur den Seiten-Ausdruck.
    monkeypatch.setattr(sortierung, "seite", lambda p, r: None)
    assert any("genau eine Seite" in b for b in sortierung.pruefen(["notizen.txt"], regeln()))


def test_readme_und_license_sind_produkt(sortierung):
    # Vorab gefangener Fehler: README.md und LICENSE fallen ohne ausdrueckliche
    # Produkt-Muster auf Papier zurueck und fehlen damit im Export.
    # Naechster Test test_jede_datei_genau_eine_seite prueft nur Test-Regeln,
    # nicht die beiden Einstiegstexte im echten versionierten Vertrag.
    repo = Path(__file__).resolve().parents[1]
    r = json.loads((repo / "config/ks_bau_sortierung.json").read_text(encoding="utf-8"))
    for pfad in ("README.md", "LICENSE"):
        assert sortierung.seite(pfad, r) == "produkt", pfad


def test_produkt_doku_links_sind_exportiert(sortierung):
    # Vorab gefangener Fehler: MEMORY.md existiert lokal, ist aber ungetrackt
    # und fehlt im Export; die Seiten-Zuordnung allein erkennt das nicht.
    # Betroffene Stellen: README/INDEX -> Git-Dateiliste + Sortier-Vertrag
    # -> Export-Konsumenten. Schreiber/Hooks/Settings/Regeln: leer.
    repo = Path(__file__).resolve().parents[1]
    r = json.loads((repo / "config/ks_bau_sortierung.json").read_text(encoding="utf-8"))
    produkt = {
        p for p in sortierung.git_dateien(repo, None)
        if sortierung.seite(p, r) == "produkt"
    }
    for quelle in ("README.md", "docs/tech/INDEX.md"):
        text = (repo / quelle).read_text(encoding="utf-8")
        links = re.findall(r"\[[^\]]+\]\(([^)]+)\)", text)
        assert links, quelle
        for ziel in links:
            pfad = ((repo / quelle).parent / ziel).resolve()
            assert pfad.exists(), (quelle, ziel, "fehlt lokal")
            rel = pfad.relative_to(repo).as_posix()
            if pfad.is_dir():
                assert any(p.startswith(rel + "/") for p in produkt), (quelle, ziel)
            else:
                assert rel in produkt, (quelle, ziel, "fehlt im Produkt-Export")


def test_archive_immer_papier(sortierung):
    dateien = ["_archive/a.py", "scripts/_archive/b.py", "a/b/_archive/c.md", "scripts/aktiv.py"]
    r = regeln("scripts/**", ausschluss=["**/_archive/**"])
    assert sortierung.pruefen(dateien, r) == []
    assert [sortierung.seite(p, r) for p in dateien] == ["papier"] * 3 + ["produkt"]
    # Fester Schutz wirkt auch bei versehentlich fehlendem Ausschluss.
    assert sortierung.seite("scripts/_archive/b.py", regeln("scripts/**")) == "papier"
    r["einzeln"].append(einzel("scripts/_archive/b.py", "produkt"))
    assert any("Ausschluss" in b for b in sortierung.pruefen(dateien, r))


def test_settings_local_ausgeschlossen(sortierung):
    p = ".claude/settings.local.json"
    r = regeln(".claude/**", ausschluss=[p])
    assert sortierung.seite(p, r) == "papier"
    assert sortierung.pruefen([p, ".claude/settings.json"], r) == []
    assert sortierung.seite(p, regeln(".claude/**")) == "papier"
    assert sortierung.seite(r".claude\settings.local.json", r) == "papier"


def test_papier_ordner_nie_produkt(sortierung, monkeypatch):
    dateien = ["docs/belege/a.md", "docs/befunde/b.md", "docs/vorhaben/c.md", "_runtime/x.json"]
    r = regeln("**")
    assert all(sortierung.seite(p, r) == "papier" for p in dateien)
    # V7: Keine Abschwaechung der Papier-Schranke; zusaetzlich muss das rein
    # verdeckte Muster jetzt gemeldet werden (Audit Runde 1).
    assert sortierung.pruefen(dateien, r) == [
        "produkt-Muster ohne wirksamen Produkt-Treffer: **"]
    monkeypatch.setattr(sortierung, "seite", lambda p, r: "produkt")
    assert sum("Produkt unter Ausschluss" in b for b in sortierung.pruefen(dateien, r)) == 4


def test_totes_muster_meldet(sortierung):
    r = regeln("scripts/**", "weg/**", ausschluss=["tot/**"])
    befunde = sortierung.pruefen(["scripts/a.py"], r)
    assert len(befunde) == 2
    assert any("weg/**" in b and "ohne Treffer" in b for b in befunde)
    assert any("tot/**" in b and "ohne Treffer" in b for b in befunde)
    r = regeln(einzeln=[einzel("config/weg.json", "papier")])
    assert any("nicht getrackt" in b for b in sortierung.pruefen([], r))


def test_verdecktes_produktmuster_meldet(sortierung):
    # Fehler vorab: rohe Archiv-Treffer liessen ein unwirksames Produktmuster leben.
    r = regeln("scripts/**", ausschluss=["**/_archive/**"])
    assert sortierung.pruefen(["scripts/_archive/a.py"], r) == [
        "produkt-Muster ohne wirksamen Produkt-Treffer: scripts/**"]
    assert sortierung.pruefen(["scripts/_archive/a.py", "scripts/aktiv.py"], r) == []
    r = regeln("config/**", einzeln=[einzel("config/a.json", "papier")])
    assert sortierung.pruefen(["config/a.json"], r) == [
        "produkt-Muster ohne wirksamen Produkt-Treffer: config/**"]


def test_einzelordner_ohne_zuordnung_meldet(sortierung):
    dateien = ["docs/referenz/a.md", "docs/worker/b.json", "config/unter/c.toml"]
    r = regeln("**")
    befunde = sortierung.pruefen(dateien, r)
    assert sum("ohne Einzelzuordnung" in b for b in befunde) == 3
    r["einzeln"] = [einzel(p, "papier") for p in dateien]
    # V7: Die Einzelpflicht bleibt unveraendert; zusaetzlicher Befund, weil
    # jedes Produktmuster hier durch ausdrueckliche Papier-Urteile verdeckt ist.
    assert sortierung.pruefen(dateien, r) == [
        "produkt-Muster ohne wirksamen Produkt-Treffer: **"]
    assert all(sortierung.seite(p, r) == "papier" for p in dateien)
    r["einzeln"].append(einzel(dateien[0], "produkt"))
    assert any("widerspruechlich" in b for b in sortierung.pruefen(dateien, r))
    with pytest.raises(ValueError, match="widerspruechlich"):
        sortierung.seite(dateien[0], r)


def test_liste_produkt_stabil_sortiert(sortierung, tmp_path, monkeypatch, capsys):
    r = regeln("scripts/**", ausschluss=["**/_archive/**"])
    dateien = ["scripts/z.py", "scripts/ä.py", "scripts/a.py", "scripts/_archive/a.py", "papier.md"]
    config = tmp_path / "sortierung.json"
    config.write_text(json.dumps(r), encoding="utf-8")
    monkeypatch.setattr(sortierung, "git_dateien", lambda wurzel, revision: list(reversed(dateien)))
    args = ["--wurzel", str(tmp_path), "--regeln", str(config)]
    assert sortierung.main(["liste", "--seite", "produkt", *args]) == 0
    aus = capsys.readouterr()
    assert aus.out.splitlines() == ["scripts/a.py", "scripts/z.py", "scripts/ä.py"]
    assert "Produkt: 3" in aus.err and "Papier: 2" in aus.err
    assert sortierung.main(["liste", "--seite", "papier", *args]) == 0
    assert capsys.readouterr().out.splitlines() == ["papier.md", "scripts/_archive/a.py"]


def test_liste_schreibt_lf(sortierung, tmp_path, monkeypatch):
    # Vorab: print() uebernimmt Windows-CRLF; bisheriger Listentest prueft nur splitlines().
    config = tmp_path / "r.json"
    config.write_text(json.dumps(regeln("scripts/**")), encoding="utf-8")
    monkeypatch.setattr(sortierung, "git_dateien", lambda *a: ["scripts/ä.py"])
    daten = io.BytesIO()
    ausgabe = io.TextIOWrapper(daten, encoding="utf-8", newline="\r\n")
    monkeypatch.setattr(sys, "stdout", ausgabe)
    assert sortierung.main(["liste", "--seite", "produkt", "--wurzel", str(tmp_path),
                            "--regeln", str(config)]) == 0
    ausgabe.flush()
    assert daten.getvalue() == "scripts/ä.py\n".encode("utf-8")


def test_cli_befund_und_lesefehler(sortierung, tmp_path, monkeypatch, capsys):
    config = tmp_path / "r.json"
    args = ["--wurzel", str(tmp_path), "--regeln", str(config)]
    monkeypatch.setattr(sortierung, "git_dateien", lambda wurzel, revision: ["config/a.json"])
    config.write_text(json.dumps(regeln()), encoding="utf-8")
    assert sortierung.main(["pruefen", *args]) == 1
    assert "ohne Einzelzuordnung" in capsys.readouterr().out
    assert sortierung.main(["liste", "--seite", "produkt", *args]) == 1
    assert capsys.readouterr().out == ""  # Kein partieller Export-Satz bei Befund.
    assert sortierung.main(["pruefen", "--regeln", str(tmp_path / "fehlt.json"),
                            "--wurzel", str(tmp_path)]) == 2
    assert "Fehler:" in capsys.readouterr().err
    for inhalt in ("{", "{}", '{"produkt":[],"ausschluss":[],"einzeln":[{"pfad":"x"}]}'):
        config.write_text(inhalt, encoding="utf-8")
        assert sortierung.main(["pruefen", *args]) == 2
        assert "Fehler:" in capsys.readouterr().err
    assert sortierung.main(["unbekannt"]) == 2


def test_globs_und_ungueltige_pfade(sortierung):
    r = regeln("*.py", "scripts/*.py", "tools/**/test?.[pj]y")
    assert sortierung.seite("root.py", r) == "produkt"
    assert sortierung.seite("scripts/a.py", r) == "produkt"
    assert sortierung.seite("scripts/tief/a.py", r) == "papier"
    assert sortierung.seite("tools/test1.py", r) == "produkt"
    assert sortierung.seite("tools/tief/test2.py", r) == "produkt"
    assert sortierung.seite("tools/test12.py", r) == "papier"
    for pfad in ("../x", "/x", "C:/x", "a/../x", "a//b", ""):
        assert sortierung.pruefen([pfad], regeln())


def test_git_start_ohne_fenster(sortierung, tmp_path, monkeypatch):
    # Fehler vorab: _git vergass CREATE_NO_WINDOW am echten Prozess-Aufruf.
    # Naechster Test: test_start_hilfe.py::test_kwargs_windows prueft nur die
    # Hilfe, nicht ihre Verwendung im Sortierwerkzeug. Systemgrenze ersetzt.
    from scripts import start_hilfe

    monkeypatch.setattr(start_hilfe, "_NT", True)
    aufrufe = []

    def run(argv, **kwargs):
        aufrufe.append((argv, kwargs))
        return subprocess.CompletedProcess(argv, 0, stdout=b"a.py\0", stderr=b"")

    monkeypatch.setattr(sortierung.subprocess, "run", run)
    assert sortierung._git(["ls-files", "-z"], tmp_path) == "a.py\0"
    argv, kwargs = aufrufe[0]
    assert argv == ["git", "-C", str(tmp_path), "ls-files", "-z"]
    assert kwargs["creationflags"] & start_hilfe.CREATE_NO_WINDOW
    assert kwargs["stdin"] == subprocess.DEVNULL


def test_doppelte_einzelzeile_meldet(sortierung):
    r = regeln(einzeln=[einzel("config/a.json", "papier")] * 2)
    assert sortierung.pruefen(["config/a.json"], r) == [
        "doppelte Einzelzeile: config/a.json"]


def test_git_fehler_exit_2(sortierung, tmp_path, monkeypatch, capsys):
    config = tmp_path / "r.json"
    config.write_text(json.dumps(regeln()), encoding="utf-8")

    def run(argv, **kwargs):
        return subprocess.CompletedProcess(argv, 128, stdout=b"", stderr=b"fatal: test-git-fehler")

    monkeypatch.setattr(sortierung.subprocess, "run", run)
    assert sortierung.main(["pruefen", "--wurzel", str(tmp_path),
                            "--regeln", str(config)]) == 2
    assert "git: fatal: test-git-fehler" in capsys.readouterr().err


def test_git_dateien_revision_und_utf8(sortierung, tmp_path, monkeypatch):
    aufrufe = []

    def git(args, wurzel):
        aufrufe.append((args, wurzel))
        return "scripts/ä.py\0datei mit leer.md\0"

    monkeypatch.setattr(sortierung, "_git", git)
    # V7: Erwartungsfehler korrigiert, nicht abgeschwaecht: die Schnittstelle
    # liefert sortierte Pfade (wie liste), nicht die Reihenfolge der Git-Bytes.
    assert sortierung.git_dateien(tmp_path, None) == ["datei mit leer.md", "scripts/ä.py"]
    assert aufrufe[-1][0] == ["ls-files", "-z"]
    assert sortierung.git_dateien(tmp_path, "HEAD") == ["datei mit leer.md", "scripts/ä.py"]
    assert aufrufe[-1][0] == ["ls-tree", "-r", "--name-only", "-z", "HEAD", "--"]
    with pytest.raises(ValueError):
        sortierung.git_dateien(tmp_path, "--help")
