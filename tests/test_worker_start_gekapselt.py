"""#3028 T2-G: die gekapselten Routinen fahren dieselben Aufrufe wie die frueheren `python -c`-Einzeiler.

`ALT_*` sind die Einzeiler im Wortlaut aus `docs/worker/zeitplan.json` vor der Kapselung (Commit 1840c257a).
Ersetzt werden nur die Systemgrenzen: neu die Huelle `Aussen.durchreichen` (alt `subprocess.call`),
shutil.which, Ablage-Pfad. Waehrend des neuen Laufs ist `subprocess.call` gesperrt.
Ausnahme: `ALT_LANGFUSE` folgt seit #3698 dem heutigen Aufruf (Repo-Pfad, `-Ablage`), nicht mehr dem Wortlaut vor der Kapselung.
"""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

import ablage_zustand
import ks_paths
import worker_start as ws
import wurzeln
from _ort_hilfe import PROBE_HAUPT  # noqa: E402

ALT_GO = (
    "import sys,subprocess; from pathlib import Path; root=Path('" + PROBE_HAUPT + "/scripts'); "
    "sys.path.insert(0,str(root)); import ablage_zustand; st=subprocess.call([sys.executable,str(root/'worker_tafel.py'),"
    "'start-eintragen','go-nachpruefung']); p=Path(ablage_zustand.pfad('go-nachpruefung-ziehung.json')); "
    "p.parent.mkdir(parents=True,exist_ok=True); rc=subprocess.call([sys.executable,str(root/'langfuse_bewertung.py'),"
    "'stichprobe','--datei',str(p)]); rc=subprocess.call([sys.executable,str(root/'go_nachpruefung.py'),'--datei',str(p)]) "
    "if rc==0 else rc; eintrag=subprocess.call([sys.executable,str(root/'worker_tafel.py'),'lauf-eintragen',"
    "'go-nachpruefung','--exit',str(rc)]+(['--eingeschraenkt-datei',str(p)+'.eingeschraenkt.json'] if rc==0 else [])); "
    "sys.exit(eintrag or rc or st)")
ALT_LANGFUSE = (
    "import sys,subprocess,shutil; from pathlib import Path; root=Path('" + PROBE_HAUPT + "/scripts'); "
    "exe=shutil.which('pwsh.exe'); st=subprocess.call([sys.executable,str(root/'worker_tafel.py'),'start-eintragen',"
    "'langfuse-sicherung']); rc=subprocess.call([exe,'-NoProfile','-File','" + ws.SICHERUNG_PS1 + "',"  # Pfad: Repo-Fassung tools/langfuse_betrieb (#3698)
    "'-AufraeumenTage','0','-AufbewahrenAnzahl','2','-Ablage','" + ks_paths.langfuse_sicherung_ablage() + "']) if exe else 127; eintrag=subprocess.call([sys.executable,str(root/'worker_tafel.py'),"
    "'lauf-eintragen','langfuse-sicherung','--exit',str(rc)]); sys.exit(eintrag or rc or st)")


@pytest.fixture
def grenze(monkeypatch, tmp_path):
    aufrufe, codes = [], {}

    def merken(args):
        aufrufe.append(list(args))
        schluessel = next((k for k in codes if any(k in str(a) for a in args)), None)
        return codes.get(schluessel, 0)

    def an_der_huelle_vorbei(args):
        raise AssertionError("subprocess.call an der Huelle Aussen vorbei: %r" % (args,))

    monkeypatch.setattr(ws.Aussen, "durchreichen", lambda self, argv: merken(argv))
    monkeypatch.setattr(subprocess, "call", an_der_huelle_vorbei)
    monkeypatch.setattr(shutil, "which", lambda name: "PWSH-" + name)
    monkeypatch.setattr(ablage_zustand, "pfad", lambda name: str(tmp_path / "ablage" / name))
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setattr(ws, "_REPO", Path(PROBE_HAUPT))  # Werkstatt-Wurzel (Skripte der Kind-Aufrufe)
    return aufrufe, codes, merken


def alt(quelltext, ersatz):
    """Der alte Einzeiler kennt keine Huelle: nur fuer ihn faengt `subprocess.call` die Aufrufe."""
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(subprocess, "call", ersatz)
        with pytest.raises(SystemExit) as ende:
            exec(compile(quelltext, "<alt>", "exec"), {})
    return ende.value.code


def vergleich(grenze, routine, quelltext):
    aufrufe, _, ersatz = grenze
    alt_rc, alt_aufrufe = alt(quelltext, ersatz), list(aufrufe)
    aufrufe.clear()
    neu_rc = ws.main([routine])
    # T2-I: einzige Abweichung vom Einzeiler ist der Berichtstext der Ablage-Zeile (im letzten Aufruf).
    assert any(str(a).startswith("--text=") for a in aufrufe[-1])
    # #5115 E4 (a), Abweichung mit Begruendung: neu ist allein `--kennung <K>` an start-eintragen/lauf-eintragen
    # (Plan E4 a); Kennung und Wert fallen hier heraus, alles andere (Routine, Reihenfolge, Argumente) bleibt gleich.
    ohne_text = []
    for argv in aufrufe:
        gefiltert, i = [], 0
        while i < len(argv):
            if str(argv[i]).startswith("--text="):
                i += 1
            elif argv[i] == "--kennung":
                assert i + 1 < len(argv) and argv[i + 1], "--kennung ohne Wert"
                i += 2
            else:
                gefiltert.append(argv[i])
                i += 1
        ohne_text.append(gefiltert)
    assert (neu_rc, ohne_text) == (alt_rc, alt_aufrufe)
    return neu_rc, aufrufe


@pytest.mark.parametrize("codes,erwartet,anzahl", [
    ({}, 0, 4),
    ({"langfuse_bewertung.py": 3}, 3, 3),
    ({"go_nachpruefung.py": 4}, 4, 4),
    ({"start-eintragen": 6}, 6, 4),
    ({"lauf-eintragen": 7}, 7, 4),
])
def test_go_nachpruefung_wie_frueher(grenze, codes, erwartet, anzahl):
    grenze[1].update(codes)
    rc, aufrufe = vergleich(grenze, "go-nachpruefung", ALT_GO)
    assert rc == erwartet and len(aufrufe) == anzahl
    # #5115 E4 (a), Abweichung mit Begruendung: der Start-Aufruf traegt zusaetzlich `--kennung <K>` am Ende.
    assert aufrufe[0][2:4] == ["start-eintragen", "go-nachpruefung"] and aufrufe[0][4] == "--kennung" and aufrufe[0][5]
    assert Path(aufrufe[1][1]).name == "langfuse_bewertung.py"


@pytest.mark.parametrize("pwsh,codes,erwartet,anzahl", [
    (True, {}, 0, 3),
    (True, {"sicherung.ps1": 5}, 5, 3),
    (False, {}, 127, 2),
    (True, {"start-eintragen": 6}, 6, 3),
    (True, {"lauf-eintragen": 7}, 7, 3),
])
def test_langfuse_sicherung_wie_frueher(grenze, monkeypatch, pwsh, codes, erwartet, anzahl):
    if not pwsh:
        monkeypatch.setattr(shutil, "which", lambda name: None)
    grenze[1].update(codes)
    rc, aufrufe = vergleich(grenze, "langfuse-sicherung", ALT_LANGFUSE)
    assert rc == erwartet and len(aufrufe) == anzahl
    assert aufrufe[-1][-2:] == ["--exit", "127" if not pwsh else str(codes.get("sicherung.ps1", 0))]


def test_langfuse_sicherung_ablage_auf_werkstatt_laufwerk(grenze):
    """#3698/#4402: der Sicherungs-Aufruf traegt -Ablage (fest G:), -AufraeumenTage 0 und -AufbewahrenAnzahl 2;
    ohne -Ablage laege der Stand wieder auf C: bei den Live-Daten."""
    assert ws.main(["langfuse-sicherung"]) == 0
    aufruf = next(a for a in grenze[0] if any(str(x).endswith("sicherung.ps1") for x in a))
    assert aufruf[aufruf.index("-Ablage") + 1] == ws.sicherung_ablage() == ks_paths.langfuse_sicherung_ablage()
    assert aufruf[aufruf.index("-AufraeumenTage") + 1] == "0"
    assert aufruf[aufruf.index("-AufbewahrenAnzahl") + 1] == "2"


@pytest.mark.parametrize("routine", sorted(ws.GEKAPSELTE_ROUTINEN))
@pytest.mark.parametrize("schalter", ["--trocken", "--nur-pruefen"])
def test_probe_schalter_laufen_nie_echt(grenze, routine, schalter, capsys):
    assert ws.main([routine, schalter]) == ws.EXIT_AUFRUF
    assert grenze[0] == [] and routine in capsys.readouterr().err


@pytest.mark.parametrize("routine,anzahl", [("go-nachpruefung", 4), ("langfuse-sicherung", 2)])
def test_gekapselte_kinder_laufen_in_der_repo_wurzel(monkeypatch, tmp_path, routine, anzahl):
    """Start aus fremdem Ordner (Bot-Ordner ohne Git): jedes echte Kind laeuft in der Wurzel des Starters."""
    repo, fremd, log = tmp_path / "repo", tmp_path / "bot", tmp_path / "cwd.log"
    (repo / "scripts").mkdir(parents=True)
    fremd.mkdir()
    kind = "import os\nwith open(%r, 'a', encoding='utf-8') as f:\n    print(os.getcwd(), file=f)\n" % str(log)
    for name in ("worker_tafel.py", "langfuse_bewertung.py", "go_nachpruefung.py"):
        (repo / "scripts" / name).write_text(kind, encoding="utf-8")
    monkeypatch.chdir(fremd)
    monkeypatch.setattr(ws, "_REPO", repo)
    monkeypatch.setattr(wurzeln, "DEFAULT_MAIN_ROOT", str(repo))
    monkeypatch.setattr(ws, "_letzter_lauf", lambda name: (None, 0))
    monkeypatch.setattr(shutil, "which", lambda name: None)    # kein echtes pwsh, keine echte Sicherung
    monkeypatch.setattr(ablage_zustand, "pfad", lambda name: str(tmp_path / "ablage" / name))
    monkeypatch.setattr(sys, "path", list(sys.path))
    ws.main([routine])
    orte = [Path(z).resolve() for z in log.read_text(encoding="utf-8").splitlines()]
    assert orte == [repo.resolve()] * anzahl


def test_huelle_reicht_ausgabe_und_exit_code_durch(tmp_path, capsysbinary):
    """Echter Kindprozess: beide Ausgaben kommen an, die Eingabe ist sofort zu Ende, der Exit-Code bleibt."""
    kind = ("import sys; print('aus \\u2192 ' + repr(sys.stdin.read())); "
            "print('fehler \\u00e4', file=sys.stderr); sys.exit(9)")
    assert ws.Aussen(tmp_path).durchreichen([sys.executable, "-c", kind]) == 9
    assert capsysbinary.readouterr().out.decode("utf-8").splitlines() == ["aus → ''", "fehler ä"]
