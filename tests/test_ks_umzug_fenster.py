"""Das Umzugs-Skript fuer das ruhige Fenster (`ks_umzug_fenster.py`).

Testgrenze: faengt falsche Reihenfolge, fehlende Zustimmung, verlorenen Vorzustand und stillen Herzschlag;
faengt nicht Orca, Aufgabenplanung, Rechte und echte Datei-Sperren (nachgebaut; die zeigt die razer-Probe).
Alles in tmp_path mit gesetztem KS_SYSTEM_ORT; Prozesse, Aufgaben, Orca und Kindprogramme sind nachgebaut,
die Reihenfolge-Logik des Herzschlags (`herzschlag_umstellen.Umstellung`) ist die echte.
"""
import json
import os
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest

import herzschlag_umstellen as hu
import ks_umzug_fenster as uf
from tests import test_umzug_zwei_orte as zwei_orte
from tests.test_wurzeln_ticket_papier import git, repo

welt = zwei_orte.welt          # Fixture: `tmp_path` als <Ort> mit gesetztem KS_SYSTEM_ORT

HERZ_PID, SHELL_PID, SAMMLER_PID = 4101, 4100, 4200


@pytest.fixture
def umgebung(welt, monkeypatch):
    for name in ("KS_TICKET_WORKTREES", "KS_FREMD_ABLAGE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("LF_BASIC", "gesetzt")
    temp = welt.ort / "temp"
    temp.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(temp))
    return welt


def orte(welt):
    """{projekt: (alt, neu)} der Projektordner."""
    return {"ks-bau": (welt.ablage / "ks-bau" / "_haupt", welt.ort / "ks-bau" / "_haupt"),
            "kalter-stern": (welt.ort / "Bau_System", welt.ort / "kalter-stern" / "_haupt")}


def lege_an(welt, neu=False):
    for paar in orte(welt).values():
        (paar[1 if neu else 0] / ".git").mkdir(parents=True)


class Aufgabe:
    """Taskplaner, Herzschlag-Prozesse und Terminals eines erfundenen Rechners."""

    def __init__(self, r, klon):
        baum = hu._baum(hu._erst_aufgabe("pythonw.exe", "C:\\orca\\orca.exe", "konto", klon))
        hu._setze_aktiv(baum, True)
        self.r, self.xml, self.aktiv, self.laeuft = r, hu._als_text(baum), True, 0
        self.prozesse_da = [(HERZ_PID, 1, 'python.exe "%s" schleife' % (klon / "scripts" / "herzschlag_dauer.py"))]
        self.zeit = 0

    def schtasks(self, *args):
        if args[:1] == ("/query",) and "/xml" in args:
            baum = hu._baum(self.xml)
            hu._setze_aktiv(baum, self.aktiv)
            return 0, hu._als_text(baum).encode("utf-16"), ""
        if args[:1] == ("/query",):
            return 0, b'"\\KS-Herzschlag-Anmeldung","x"\r\n"\\KS-Links-Dienst","x"\r\n', ""
        assert args[0] == "/change", args
        self.aktiv = args[-1] == "/enable"
        self.r.folge.append("aufgabe " + args[-1][1:])
        return 0, b"", ""

    def aufgabe_laeuft(self):
        self.laeuft, laeuft = max(self.laeuft - 1, 0), self.laeuft > 0
        self.r.folge.append("takt laeuft" if laeuft else "takt ruht")
        return laeuft

    def prozesse(self):
        return list(self.prozesse_da), []

    def beenden(self, pid, start):
        self.r.folge.append("beenden %d" % pid)
        self.prozesse_da = [p for p in self.prozesse_da if p[0] != pid]

    def orca(self, orca_bin, argumente):
        return json.dumps({"ok": True, "result": {"terminals": []}})

    def dauerhaft(self, name):
        return os.environ.get(name)

    def uhr(self):
        self.zeit += 1
        return self.zeit

    def schlaf(self, sekunden):
        pass


class Rechner:
    def __init__(self, welt, skripte=None, neu=False):
        self.welt, self.neu = welt, neu
        self.skripte = str(skripte or welt.dach / "4611" / "scripts")
        self.aussen = Aufgabe(self, orte(welt)["ks-bau"][1 if neu else 0])
        self.folge, self.kinder, self.fragen = [], [], []
        self.antworten = ["ja"]
        self.gruende = {}               # Projekt -> Gruende der Messung
        self.rot = set()                # (Skript, Wort in den Argumenten) mit Exit 1
        self.probe_abbruch = False
        self.sammler_da = True
        self.sperre = False
        self.liste = ["erste Liste"]

    def cwd(self):
        return str(self.welt.ort)

    def git(self, *args, cwd):
        if args[0] == "symbolic-ref":
            return SimpleNamespace(stdout="main\n")
        if args[0] == "worktree":
            baeume = [self.welt.dach / n for n in ("4611", "7", "8", "9")]
            for baum in baeume:
                baum.mkdir(exist_ok=True)
            return SimpleNamespace(stdout="".join("worktree %s\0\0" % b for b in [cwd, *baeume]))
        return SimpleNamespace(stdout="")

    def orca(self, *args):
        assert args[:2] == ("worktree", "list"), args
        return {"worktrees": list(self.liste), "truncated": False}

    def messe(self, umzug, bekannt):
        return list(self.gruende.get(umzug.projekt, []))

    def prozesse(self):
        erg = [(HERZ_PID, "python.exe", SHELL_PID), (SHELL_PID, "powershell.exe", 1)]
        return erg + ([(SAMMLER_PID, "otelcol-contrib.exe", 1)] if self.sammler_da else [])

    def gesperrt(self):
        return self.sperre

    def eingabe(self, frage):
        self.fragen.append(frage)
        return self.antworten.pop(0) if self.antworten else ""

    def pause(self, sekunden):
        self.folge.append("pause")

    def kind(self, argv, sag, frei=False, abbrechbar=False):
        skript, args = Path(argv[1]), argv[2:]
        self.kinder.append((skript, args))
        name = skript.stem
        projekt = args[args.index("--projekt") + 1] if "--projekt" in args else None
        self.folge.append(" ".join(x for x in (name, projekt or (args[0] if args else "")) if x))
        if any(name == s and w in args for s, w in self.rot):
            return 1, ""
        if name == "ks_struktur_migration" and args[0] == "umbenennen":
            alt, neu = orte(self.welt)[projekt]
            quelle, ziel = (alt, neu) if args[args.index("--nach") + 1] == "neu" else (neu, alt)
            ziel.parent.mkdir(parents=True, exist_ok=True)
            os.rename(quelle, ziel)
        if name == "otel_collector":
            self.sammler_da = args[0] != "stop"
        if name == "herzschlag_dauer":
            self.sperre = args[-1] == "an"
        if name == "ks_umzugs_probe" and self.probe_abbruch:
            raise KeyboardInterrupt
        return 0, ""

    def gelaufen(self, name):
        return [(s, a) for s, a in self.kinder if s.stem == name]


def sicherung(welt, name):
    return welt.ort / "_sicherung" / name


def test_offener_chat_wird_genannt_und_nichts_geaendert(umgebung, capsys):
    lege_an(umgebung)
    r = Rechner(umgebung)
    eigene = ["Prozess haelt X: python.exe (PID %d)" % HERZ_PID, "Prozess haelt X: powershell.exe (PID %d)" % SHELL_PID,
              "Befehlszeile nennt X: PID %d" % SAMMLER_PID]
    r.gruende = {"ks-bau": [*eigene, "erreichbare Sitzung s1 in %s" % (umgebung.dach / "4611")]}

    assert uf.main([], naht=r) == 2
    aus = capsys.readouterr().out
    assert "#4611" in aus and str(SAMMLER_PID) not in aus and str(HERZ_PID) not in aus
    assert not r.fragen and not r.folge and not r.kinder
    assert not (umgebung.ort / "_sicherung").exists()

    r.gruende, r.antworten = {"ks-bau": eigene, "kalter-stern": eigene}, ["nein"]
    assert uf.main([], naht=r) == 2
    assert len(r.fragen) == 1 and not r.folge


@pytest.mark.parametrize("antwort", ["nein", "", "j"])
def test_ohne_ja_bleibt_alles_wie_es_war(umgebung, antwort):
    lege_an(umgebung)
    r = Rechner(umgebung)
    r.antworten = [antwort]

    assert uf.main([], naht=r) == 2
    assert len(r.fragen) == 1
    assert not r.folge and not r.kinder and r.aussen.aktiv
    assert not (umgebung.ort / "_sicherung").exists()
    assert all(alt.is_dir() and not neu.exists() for alt, neu in orte(umgebung).values())


def test_zweiter_start_nach_abbruch_setzt_fort(umgebung, capsys):
    lege_an(umgebung)
    r = Rechner(umgebung)
    r.rot = {("ks_struktur_migration", "kalter-stern")}

    assert uf.main([], naht=r) == 1
    befehle = [z for z in capsys.readouterr().out.splitlines() if "ks_umzug_fenster.py" in z]
    assert [z.endswith("--zurueck") for z in befehle] == [False, True]
    vorzustand = sicherung(umgebung, "umzug_fenster.json").read_text(encoding="utf-8")
    liste = sicherung(umgebung, "orca_vor_umzug.json").read_text(encoding="utf-8")

    r.rot, r.antworten, r.liste, r.kinder = set(), ["ja", "nein"], ["spaetere Liste"], []
    assert uf.main([], naht=r) == 0
    umzuege = [a[a.index("--projekt") + 1] for _, a in r.gelaufen("ks_struktur_migration") if a[0] == "umbenennen"]
    assert umzuege == ["kalter-stern"]
    assert sicherung(umgebung, "umzug_fenster.json").read_text(encoding="utf-8") == vorzustand
    assert sicherung(umgebung, "orca_vor_umzug.json").read_text(encoding="utf-8") == liste
    assert r.aussen.aktiv and r.gelaufen("herzschlag_umstellen")


@pytest.mark.parametrize("lage", ["rot", "uebersprungen", "abgebrochen", "vorher gesperrt"])
def test_herzschlag_geht_nach_jeder_m1_lage_an(umgebung, lage):
    lege_an(umgebung)
    r = Rechner(umgebung)
    r.aussen.laeuft = 2
    r.antworten = ["ja", "nein" if lage == "uebersprungen" else ""]
    r.rot = {("ks_umzugs_probe", "probe")} if lage == "rot" else set()
    r.probe_abbruch = lage == "abgebrochen"
    r.sperre = lage == "vorher gesperrt"

    assert uf.main([], naht=r) == 0
    erster = r.folge.index("ks_struktur_migration ks-bau")
    assert r.folge.count("takt laeuft") == 2
    assert max(i for i, w in enumerate(r.folge) if w.startswith("takt")) < erster
    assert r.folge.index("beenden %d" % HERZ_PID) < erster
    assert bool(r.gelaufen("ks_umzugs_probe")) == (lage != "uebersprungen")
    if lage == "vorher gesperrt":
        assert r.sperre and not r.aussen.aktiv and not r.gelaufen("herzschlag_umstellen")
    else:
        assert not r.sperre and r.aussen.aktiv and r.gelaufen("herzschlag_umstellen")
        assert r.folge.index("aufgabe enable") < r.folge.index("herzschlag_umstellen")


def test_zurueck_in_umgekehrter_reihenfolge_vom_alten_ort(umgebung):
    lege_an(umgebung, neu=True)
    r = Rechner(umgebung, neu=True)
    alt, neu = orte(umgebung)["ks-bau"]
    nach_dem_umzug = ("codex_haken_einrichten", "herzschlag_umstellen", "link_fuer_hans", "ks_ort_abgleich")

    def orte_der_aufrufe():
        erg = [s for s, a in r.kinder if s.stem in nach_dem_umzug or a[0] == "abgleichen"]
        assert len(erg) == 5
        return {s.parent for s in erg}

    assert not sicherung(umgebung, "umzug_fenster.json").exists()
    assert uf.main(["--zurueck"], naht=r) == 0
    assert sicherung(umgebung, "umzug_fenster.json").exists()
    umzuege = [i for i, w in enumerate(r.folge) if w.startswith("ks_struktur_migration k")]
    assert [r.folge[i].split()[1] for i in umzuege] == ["kalter-stern", "ks-bau"]
    for davor in ("takt ruht", "beenden %d" % HERZ_PID, "otel_collector stop"):
        assert r.folge.index(davor) < umzuege[0]
    assert orte_der_aufrufe() == {alt / "scripts"}
    assert not r.gelaufen("ks_umzugs_probe") and len(r.fragen) == 1

    r.kinder, r.antworten = [], ["ja", "nein"]
    assert uf.main([], naht=r) == 0
    assert orte_der_aufrufe() == {neu / "scripts"}


def test_lauf_aus_grundkopie_bricht_ab_aus_arbeitsbaum_nicht(umgebung):
    paar = orte(umgebung)
    for alt, _ in paar.values():
        repo(alt)
    haupt = paar["ks-bau"][0]
    baum = umgebung.dach / "4611"
    git(haupt, "worktree", "add", "-b", "ticket/4611-x", str(baum))

    class Echt(Rechner):
        def git(self, *args, cwd):
            return SimpleNamespace(stdout=git(cwd, *args))

    # Aus einer Grundkopie: Abbruch vor der Rueckfrage. Aus dem Arbeitsbaum: bis zur Rueckfrage.
    for ort, fragen in ((haupt, 0), (paar["kalter-stern"][0], 0), (baum, 1)):
        r = Echt(umgebung, skripte=ort / "scripts")
        r.antworten = ["nein"]
        assert uf.main([], naht=r) == 2
        assert len(r.fragen) == fragen, ort
        assert not r.folge
