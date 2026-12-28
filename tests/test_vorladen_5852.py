"""Import-Waechter fuer SYS-FIXDIENST-01 (#5852).

Faengt Erstimporte unter beiden Namen, nicht Laufzeit-Aufrufe oder eigene
spec_from_file_location-Kopien. V1/V2: ein frischer Prozess ist hier das
Pruefobjekt; die gemeinsame Bestandsprobe laeuft einmal je Testsitzung.
V5: Auftrag verlangt ausdruecklich sequenzielle Laeufe, keine Lastprobe.
H6: kein Stoppuhr-Abbruch: Import-Fortschritt ist das Lebenszeichen.
"""
from __future__ import annotations

import importlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import traceback

import pytest

ROOT = Path(__file__).resolve().parents[1]
# Keine allgemeinen Importfehler ausnehmen: nur diese nicht eigenstaendig
# ladbaren Vorlagen/Adapter, mit dem heute belegten Grund.
LADE_AUSNAHMEN = {
    "tier1_smoke_template": "Vorlage: benoetigt das Platzhalter-Modul scripts.MODUL",
    "scripts.tier1_smoke_template": "Vorlage: benoetigt das Platzhalter-Modul scripts.MODUL",
    "scripts.hooks.absender_marke_adapter": "Hook-Adapter: absender_marke liegt nur im Hook-Skriptpfad",
}


def _waechter(zusatz=None):
    sys.path[:0] = [str(ROOT / "tests"), str(ROOT), str(ROOT / "scripts")]
    from _vorladen import vorladen

    vorher = (dict(os.environ), os.getcwd(), list(sys.path))
    beginn = time.perf_counter()
    vorladen()
    dauer = time.perf_counter() - beginn
    assert vorher == (dict(os.environ), os.getcwd(), list(sys.path)), "Vorladen veraendert Prozesszustand"
    wurzeln = [importlib.import_module(n) for n in ("wurzeln", "scripts.wurzeln")]
    befunde = []
    aktuell = ""

    class Abfrage(BaseException):
        pass

    def melden(abfrage):
        frames = traceback.extract_stack()[:-1]
        eigene = [f for f in frames if f.name == "<module>"
                   and Path(f.filename).resolve() != Path(__file__).resolve()
                   and "importlib" not in f.filename]
        ort = eigene[-1] if eigene else frames[-1]
        befunde.append({"modul": aktuell, "datei": ort.filename,
                        "zeile": ort.lineno, "abfrage": abfrage})
        raise Abfrage()

    original = subprocess.Popen.__init__

    def popen(self, args, *a, **k):
        melden("Popen: " + str(args))

    originale = []
    subprocess.Popen.__init__ = popen
    for w in wurzeln:
        for name in ("systemorte", "papier_basis", "arbeitsbaum", "hauptordner_ort"):
            originale.append((w, name, getattr(w, name)))

            def ort(*a, _name=name, **k):
                melden(_name)

            setattr(w, name, ort)
    namen = []
    # Nur Skript-Einstiege plus Bench/Hooks: andere Unterordner enthalten
    # Einmal-Analysen (po_auszaehlung), die beim Import fremde Daten schreiben.
    dateien = (sorted((ROOT / "scripts").glob("*.py"))
               + sorted((ROOT / "scripts" / "bench").rglob("*.py"))
               + sorted((ROOT / "scripts" / "hooks").rglob("*.py")))
    for datei in (dateien if zusatz is None else []):
        teile = list(datei.relative_to(ROOT / "scripts").with_suffix("").parts)
        if teile[-1] == "__init__":
            teile.pop()
        if teile and all(t.isidentifier() for t in teile):
            name = ".".join(teile)
            if datei.parent == ROOT / "scripts":
                namen.extend((name, "scripts." + name))
            else:
                namen.append("scripts." + name)
    if zusatz is not None:
        datei = Path(zusatz)
        sys.path.insert(0, str(datei.parent))
        import scripts
        scripts.__path__ = [*scripts.__path__, str(datei.parent)]
        namen.extend((datei.stem, "scripts." + datei.stem))
    try:
        for aktuell in dict.fromkeys(namen):
            print("IMPORT " + aktuell, file=sys.stderr, flush=True)
            try:
                importlib.import_module(aktuell)
            except Abfrage:
                pass
            except (Exception, SystemExit) as exc:
                if aktuell not in LADE_AUSNAHMEN:
                    befunde.append({"modul": aktuell, "datei": "Import",
                                    "zeile": 0, "abfrage": type(exc).__name__ + ": " + str(exc)})
    finally:
        subprocess.Popen.__init__ = original
        for w, name, funktion in originale:
            setattr(w, name, funktion)
    return {"befunde": befunde, "vorladen_s": dauer}


def _kind(zusatz=None):
    # Ohne Timeout: der Auftrag verlangt Lebenszeichen statt stiller Limits.
    args = [sys.executable, str(Path(__file__).resolve()), "--waechter"]
    if zusatz is not None:
        args.append(str(zusatz))
    beginn = time.perf_counter()
    lauf = subprocess.run(args, cwd=ROOT, stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, encoding="utf-8")
    assert lauf.returncode == 0, lauf.stdout + lauf.stderr
    daten = json.loads(lauf.stdout.split("KS_WAECHTER_JSON=", 1)[1])
    print(f"Waechter-Kindprozess: {time.perf_counter() - beginn:.3f}s; "
          f"vorladen(): {daten['vorladen_s']:.3f}s")
    return daten["befunde"]


@pytest.fixture(scope="session")
def bestandsprobe():
    return _kind()


def test_kein_modul_fragt_nach_dem_vorladen_git_oder_orte_ab(bestandsprobe):
    assert bestandsprobe == [], json.dumps(bestandsprobe, indent=2, ensure_ascii=False)


@pytest.mark.parametrize("abfrage", [
    "import subprocess; subprocess.run(['git', '--version'])",
    "from scripts.wurzeln import systemorte; systemorte()",
])
def test_waechter_meldet_ein_neues_modul(tmp_path, abfrage):
    datei = tmp_path / "vorlade_probe_5852.py"
    datei.write_text(abfrage + "\n", encoding="utf-8")
    befunde = _kind(datei)
    for name in (datei.stem, "scripts." + datei.stem):
        treffer = [b for b in befunde if b["modul"] == name]
        assert treffer, befunde
        assert Path(treffer[0]["datei"]) == datei
        assert treffer[0]["zeile"] == 1
        assert ("Popen:" if "subprocess" in abfrage else "systemorte") in treffer[0]["abfrage"]


@pytest.mark.parametrize("wurzel_name", ["wurzeln", "scripts.wurzeln"])
def test_unbestimmbarer_ort_hindert_den_start_nicht(tmp_path, monkeypatch, capsys, wurzel_name):
    import _vorladen

    fehler = tmp_path / "vorlade_ortfehler_5852.py"
    weiter = tmp_path / "vorlade_weiter_5852.py"
    fehler.write_text(f"from {wurzel_name} import WurzelFehler\n"
                      "raise WurzelFehler('Testort nicht bestimmbar')\n", encoding="utf-8")
    weiter.write_text("geladen = True\n", encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.setattr(_vorladen, "MODULE", (fehler.stem, weiter.stem))
    # H4: erfolgreiche Testimporte am Ende ebenfalls entfernen.
    for name in (fehler.stem, weiter.stem):
        monkeypatch.delitem(sys.modules, name, raising=False)
    originale = [(w, n, getattr(w, n))
                 for w in map(importlib.import_module, ("wurzeln", "scripts.wurzeln"))
                 for n in ("_git_toplevel", "_ticket_git")]
    try:
        _vorladen.vorladen()
        assert fehler.stem not in sys.modules
        assert sys.modules[weiter.stem].geladen is True
        meldung = capsys.readouterr().err
        assert fehler.stem in meldung and "Testort nicht bestimmbar" in meldung
        assert len(meldung.splitlines()) == 1
        assert all(getattr(w, n) is f for w, n, f in originale)
        # Jeder andere Ladefehler bleibt laut, auch nach einem Ortsausfall.
        sys.modules.pop(weiter.stem)
        weiter.write_text("raise ValueError('anderer Ladefehler')\n", encoding="utf-8")
        with pytest.raises(ValueError, match="anderer Ladefehler"):
            _vorladen.vorladen()
        assert weiter.stem not in sys.modules
        assert all(getattr(w, n) is f for w, n, f in originale)
    finally:
        for name in (fehler.stem, weiter.stem):
            sys.modules.pop(name, None)


if __name__ == "__main__":
    print("KS_WAECHTER_JSON=" + json.dumps(_waechter(sys.argv[2] if len(sys.argv) > 2 else None)))
