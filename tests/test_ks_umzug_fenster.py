"""Das Umzugs-Skript fuer das ruhige Fenster (`ks_umzug_fenster.py`).

Testgrenze: faengt falsche Reihenfolge, fehlende Zustimmung, verlorenen Vorzustand und stillen Herzschlag;
faengt nicht Orca, Aufgabenplanung, Rechte und echte Datei-Sperren (nachgebaut; die zeigt die razer-Probe).
Alles in tmp_path mit gesetztem KS_SYSTEM_ORT; Prozesse, Aufgaben, Orca und Kindprogramme sind nachgebaut,
die Reihenfolge-Logik des Herzschlags (`herzschlag_umstellen.Umstellung`) ist die echte. Nur der
Ausgabe-Test startet ein eigenes kleines Programm.
"""
import json
import os
import signal
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest

import herzschlag_umstellen as hu
import ks_umzug_fenster as uf
from tests import test_umzug_zwei_orte as zwei_orte
from tests.test_wurzeln_ticket_papier import git, repo

welt = zwei_orte.welt          # Fixture: `tmp_path` als <Ort> mit gesetztem KS_SYSTEM_ORT

HERZ_PID, SHELL_PID, SAMMLER_PID, NACHZUG_PID = 4101, 4100, 4200, 4300
LINK = uf.link.AUTOSTART_NAME


@pytest.fixture
def umgebung(welt, monkeypatch):
    for name in ("KS_TICKET_WORKTREES", "KS_FREMD_ABLAGE", "KS_RUNNER_SPERRPFAD"):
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
        self.vorhanden, self.link_aktiv = True, True
        self.prozesse_da = [(HERZ_PID, 1, 'python.exe "%s" schleife' % (klon / "scripts" / "herzschlag_dauer.py"))]
        self.zeit = 0

    def schtasks(self, *args):
        if args[:1] == ("/query",) and "/xml" in args:
            if args[2] == LINK:
                xml = '<Task xmlns="%s"><Settings><Enabled>%s</Enabled></Settings></Task>' % (
                    hu.NS, "true" if self.link_aktiv else "false")
                return 0, xml.encode("utf-16"), ""
            baum = hu._baum(self.xml)
            hu._setze_aktiv(baum, self.aktiv)
            return 0, hu._als_text(baum).encode("utf-16"), ""
        if args[:1] == ("/query",):
            namen = [LINK] + ([hu.AUFGABE] if self.vorhanden else [])
            return 0, "".join('"\\%s","x"\r\n' % n for n in namen).encode("latin-1"), ""
        assert args[0] == "/change", args
        if args[2] == LINK:
            self.link_aktiv = args[-1] == "/enable"
            self.r.folge.append("linkdienst " + args[-1][1:])
        else:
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
        self.rot = set()                # (Skript, Wort in den Argumenten oder None) mit Exit 1
        self.sammler_da = True
        self.pid_datei = SAMMLER_PID
        self.sperre = False
        self.liste = ["erste Liste"]
        # Der Schalter haengt nicht am Ort der Grundkopie: ohne Vorgabe steht er immer auf "neu".
        self.schalter = {}              # Projekt -> Wort in Schritt 1
        self.schalter_danach = {}       # Projekt -> Wort von `pruefen`
        self.strg_c = set()             # Skript oder Projekt, waehrend dessen Strg+C kam (zweimal)
        self.ausgaben = {}              # Projekt -> Zeilen von `umbenennen`
        self.chats = {}                 # Orca-Kennung -> Eintrag aus `orca agent list`

    def cwd(self):
        return str(self.welt.ort)

    def git(self, *args, cwd):
        return SimpleNamespace(stdout="main\n" if args[0] == "symbolic-ref" else "")

    def orca(self, *args):
        assert args[:2] == ("worktree", "list"), args
        return {"worktrees": list(self.liste), "truncated": False}

    def messe(self, umzug, bekannt, sag):
        return list(self.gruende.get(umzug.projekt, []))

    def sitzungen(self):
        return dict(self.chats)

    def lage(self, projekt):
        return self.schalter.get(projekt, "neu")

    def sammler_pid(self, haupt):
        return self.pid_datei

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

    def kind(self, argv, sag, merke):
        skript, args = Path(argv[1]), argv[2:]
        self.kinder.append((skript, args))
        name = skript.stem
        projekt = args[args.index("--projekt") + 1] if "--projekt" in args else None
        self.folge.append(" ".join(x for x in (name, projekt or (args[0] if args else "")) if x))
        if name == "herzschlag_umstellen":          # die Schleife startet auch ohne Bestaetigung
            self.aussen.prozesse_da.append((HERZ_PID, 1, 'python.exe "%s" schleife'
                                            % skript.with_name("herzschlag_dauer.py")))
        if name in self.strg_c or projekt in self.strg_c:
            signal.raise_signal(signal.SIGINT)
            signal.raise_signal(signal.SIGINT)
        text = "\n".join(self.ausgaben.get(projekt, [])) if args[:1] == ["umbenennen"] else ""
        merke(text)
        if any(name == s and (w is None or w in args) for s, w in self.rot):
            return 1, text
        if name == "ks_struktur_migration" and args[0] == "umbenennen":
            alt, neu = orte(self.welt)[projekt]
            quelle, ziel = (alt, neu) if args[args.index("--nach") + 1] == "neu" else (neu, alt)
            ziel.parent.mkdir(parents=True, exist_ok=True)
            os.rename(quelle, ziel)
        if name == "ks_struktur_migration" and args[0] == "pruefen":
            return 0, "\n".join("%s: %s (x)" % (p, self.schalter_danach.get(p, "neu")) for p in orte(self.welt))
        if name == "otel_collector":
            self.sammler_da = args[0] != "stop"
        if name == "link_fuer_hans":
            self.aussen.link_aktiv = True           # `einrichten` schaltet ein
        if name == "herzschlag_dauer":
            self.sperre = args[-1] == "an"
        return 0, text

    def gelaufen(self, name):
        return [(s, a) for s, a in self.kinder if s.stem == name]


def sicherung(welt, name):
    return welt.ort / "_sicherung" / name


def abgelegt(welt):
    """Die Vorzustaende ganzer Laeufe (mit Zeitstempel)."""
    return sorted((welt.ort / "_sicherung").glob("umzug_fenster_*.json"))


def test_offener_chat_wird_genannt_und_nichts_geaendert(umgebung, capsys):
    lege_an(umgebung)
    r = Rechner(umgebung)
    r.aussen.prozesse_da.append((NACHZUG_PID, 1, "python.exe -B scripts\\herzschlag_nachzug.py"))
    eigene = ["Prozess haelt X: python.exe (PID %d)" % HERZ_PID, "Prozess haelt X: powershell.exe (PID %d)" % SHELL_PID,
              "Befehlszeile nennt X: PID %d" % SAMMLER_PID, "Prozess haelt X: python.exe (PID %d)" % NACHZUG_PID]
    r.gruende = {"ks-bau": [*eigene, "erreichbare Sitzung s1 in %s" % (umgebung.dach / "4611")]}

    assert uf.main([], naht=r) == 2
    aus = capsys.readouterr().out
    assert "#4611" in aus and not any(str(p) in aus for p in (SAMMLER_PID, HERZ_PID, NACHZUG_PID))
    assert not r.fragen and not r.folge and not r.kinder
    # Vor dem "ja" entstehen nur Protokoll und Chat-Liste, weder Orca-Liste noch Vorzustand.
    assert sorted(p.name.split("_2")[0] for p in (umgebung.ort / "_sicherung").iterdir()) == [
        "offene_chats", "umzug_fenster.log"]

    # Ein Sammler ohne passende PID-Datei und ein falsch stehender Schalter halten schon hier an.
    r.gruende, r.pid_datei, r.schalter = {}, None, {"kalter-stern": "alt"}
    assert uf.main([], naht=r) == 2
    aus = capsys.readouterr().out
    assert str(SAMMLER_PID) in aus and "umstellen --projekt kalter-stern" in aus
    assert not r.fragen and not r.folge

    r.gruende, r.antworten = {"ks-bau": eigene, "kalter-stern": eigene}, ["nein"]
    r.pid_datei, r.schalter = SAMMLER_PID, {}
    assert uf.main([], naht=r) == 2
    assert len(r.fragen) == 1 and not r.folge

    # Ohne Windows-Aufgabe kann niemand das Terminal des Herzschlags schliessen: es steht in der Liste.
    r.aussen.vorhanden, r.fragen = False, []
    capsys.readouterr()
    assert uf.main([], naht=r) == 2
    aus = capsys.readouterr().out
    assert str(SHELL_PID) in aus and str(HERZ_PID) not in aus and not r.fragen


def test_hindernisse_stehen_je_ticket_in_einer_zeile(umgebung, monkeypatch, capsys):
    """Gefangener Fehler: je Grund eine Zeile mit Kennung; Hans findet nicht, was er schliessen soll."""
    lege_an(umgebung)
    r = Rechner(umgebung)
    dach = umgebung.dach

    def chat(sid, nr):
        return "erreichbare Sitzung %s in %s" % (sid, dach / str(nr))

    def prozess(nr, pid):
        return "Prozess haelt %s: python.exe (PID %d)" % (dach / str(nr), pid)

    def graph(nr, pid):
        return "Bau-Graph laeuft oder ist nicht sicher beendet (PID %d, x) in %s" % (pid, dach / str(nr) / "_runtime")

    locked = "Arbeitsbaum ist locked: %s" % (dach / "6454")
    r.gruende = {"ks-bau": [
        chat("ruht-2799", 2799), chat("ruht-878", 878), chat("arbeitet", 4611), chat("ruht-4611", 4611),
        prozess(878, 7001), "Eltern-Prozess 7002 steht in %s" % (dach / "2799"),
        "OpenCode hat %s geladen; Abhilfe: x" % (dach / "878"), graph(6288, 7003), prozess(6288, 7004),
        prozess(5540, 7006), prozess(5540, 7005), prozess(900, 7007), locked,
        "Prozess haelt %s: python.exe (PID 7008)" % (umgebung.ort / "Bau_System")]}
    zustaende = {"ruht-2799": "done", "ruht-878": "done", "arbeitet": "waiting", "ruht-4611": "done"}
    r.chats = {sid: {"state": z, "title": "Titel %s" % sid} for sid, z in zustaende.items()}

    assert uf.main([], naht=r) == 2
    zeilen = [z.strip()[2:] for z in capsys.readouterr().out.splitlines() if z.startswith("  - ")]
    nummern = [uf.re.findall(r"#(\d+)", z) for z in zeilen[:4]]
    assert nummern == [["4611"], ["878", "2799"], ["6288"], ["900", "5540"]]     # arbeitet, ruht, Bau, Programm
    assert "7005, 7006" in zeilen[3] and "7007" in zeilen[3]
    schirm = "\n".join(zeilen)
    assert not any(s in schirm for s in ("7001", "7002", "7004", "ruht-878", "opencode", "OpenCode"))
    einzeln = zeilen[5:]                                    # nach dem Satz ueber die verdeckten Programme
    assert len(einzeln) == 2 and locked in einzeln[0] and "7008" in einzeln[1]
    assert "kurz warten" in einzeln[0]

    sicherung_da = umgebung.ort / "_sicherung"
    protokoll = (sicherung_da / "umzug_fenster.log").read_text(encoding="utf-8")
    assert all(g in protokoll for g in r.gruende["ks-bau"])
    (liste,) = sicherung_da.glob("offene_chats_*.txt")
    assert [z.split("\t") for z in liste.read_text(encoding="utf-8").splitlines()] == [
        ["#%d" % nr, "Titel %s" % sid, sid, zustaende[sid]]
        for nr, sid in ((878, "ruht-878"), (2799, "ruht-2799"), (4611, "arbeitet"), (4611, "ruht-4611"))]

    # `umbenennen` fasst seine Grund-Zeilen genauso zusammen.
    f = uf.Fenster(r, False)
    r.kind = lambda argv, sag, merke: (2, "\n".join("ks-bau: Grund: " + g for g in r.gruende["ks-bau"]))
    f.lauf(["x", "umbenennen"])
    aus = capsys.readouterr().out
    assert all(z in aus for z in zeilen[:4]) and "ruht-878" not in aus

    # Nach ganzem Lauf nennt der Schluss-Text die juengste Liste.
    del r.kind
    r.gruende = {}
    assert uf.main([], naht=r) == 0
    assert str(liste) in capsys.readouterr().out

    # Die echte Naht merkt sich die Chats aus der Abfrage der Messung und meldet sich dabei.
    echt, gesagt = uf.Naht(), []
    echt.sm.naht = SimpleNamespace(orca=lambda *args: {"agents": [{"orcaSessionId": "s1", "state": "working"}]})
    monkeypatch.setattr(uf, "MELDE_S", 0)
    monkeypatch.setattr(uf.sm, "messe_umzug", lambda naht, *a: (naht.orca("agent", "list") and [], [], {}))
    echt.messe(None, [], gesagt.append)
    assert echt.sitzungen()["s1"]["state"] == "working" and len(gesagt) == 1


@pytest.mark.timeout(60)                        # haengt `kind`, endet der Lauf rot statt nie
def test_gescheitertes_umbenennen_zeigt_grund_und_notfall_befehl(umgebung, monkeypatch, capsys):
    """Gefangener Fehler: nach einem Abbruch mitten im Umbenennen fehlen am Schirm der Grund und der
    Reparatur-Befehl, ohne den Weiter und Zurueck nicht starten."""
    lege_an(umgebung)
    r = Rechner(umgebung)
    sm = uf.sm
    notfall = 'git -C "%s" worktree repair baum' % orte(umgebung)["kalter-stern"][1]
    weiter = sm.befehl_umbenennen("kalter-stern", "neu") + sm.befehl_bestaetigt(["weg.log"])
    r.ausgaben = {"kalter-stern": [
        "FEHLER kalter-stern beim Schritt verweise: Inventar weicht ab | gewollt: " + weiter,
        "Notfall: " + notfall, *("danach-%d" % i for i in range(8))]}
    r.rot = {("ks_struktur_migration", "kalter-stern")}
    r.strg_c = {"kalter-stern"}                 # der Befehl scheitert trotzdem sichtbar

    def nach_der_fehleranzeige():
        aus = capsys.readouterr().out
        anzeige, halt = aus.rsplit("umzug_fenster.log", 1)
        return anzeige, halt

    assert uf.main([], naht=r) == 1
    anzeige, halt = nach_der_fehleranzeige()
    assert "FEHLER kalter-stern beim Schritt" in anzeige
    eigener = halt.index("ks_umzug_fenster.py")
    assert halt.index(notfall) < eigener
    skript = str(Path(r.skripte) / "ks_struktur_migration.py")
    voll = weiter.replace(sm.AUFRUF, 'python "%s"' % skript)
    assert halt.index(voll) < eigener

    # Ist der Schritt "verweise" laut Journal fertig, ist nichts zu reparieren.
    r.strg_c, r.antworten = set(), ["ja"]
    f = uf.Fenster(r, False)
    f.lauf(["x", "ks_struktur_migration.py", "umbenennen", "--projekt", "kalter-stern"])
    capsys.readouterr()
    f.halt_melden("x")
    assert notfall in capsys.readouterr().out
    with monkeypatch.context() as m:
        m.setattr(sm, "lies_journal", lambda projekt: {"nach": "neu", "schritte": {"verweise": sm.FERTIG["neu"]}})
        f.halt_melden("x")
    assert notfall not in capsys.readouterr().out

    # Gelungener Umzug, danach scheitert der Herzschlag: der naechste Start nennt in Schritt 10 noch, was offen ist.
    sperr = "Aussen-Handgriff: Rechner-Variable KS_RUNNER_SPERRPFAD pruefen"
    r.ausgaben = {"kalter-stern": [sperr, "Hinweis: Orca fuehrt den Eintrag EINTRAG-X nicht mehr; verloren: Nummer 77"]}
    r.rot = {("herzschlag_umstellen", None)}
    monkeypatch.setenv("KS_RUNNER_SPERRPFAD", "gesetzt")
    assert uf.main([], naht=r) == 1
    r.rot, r.antworten = set(), ["ja"]
    capsys.readouterr()
    assert uf.main([], naht=r) == 0
    schluss = capsys.readouterr().out.split("Schritt 10", 1)[1]
    assert all(w in schluss for w in ("EINTRAG-X", "77", "KS_RUNNER_SPERRPFAD", "umzug_fenster.log", "#4611"))

    # Ohne die Variable auf diesem Rechner wird der Sperrpfad nicht genannt.
    monkeypatch.delenv("KS_RUNNER_SPERRPFAD")
    r.antworten = ["ja"]
    assert uf.main(["--zurueck"], naht=r) == 0
    assert "KS_RUNNER_SPERRPFAD" not in capsys.readouterr().out

    # Das Kindprogramm puffert nicht: seine Zeilen stehen in der Reihenfolge, in der sie entstanden.
    programm = umgebung.ort / "reihenfolge.py"
    programm.write_text("import sys\nprint('eins')\nprint('zwei', file=sys.stderr)\nprint('drei')\n",
                        encoding="utf-8")
    monkeypatch.delenv("PYTHONUNBUFFERED", raising=False)
    _, text = uf.Naht.kind(r, [sys.executable, str(programm)], lambda t: None, lambda t: None)
    assert text.split() == ["eins", "zwei", "drei"]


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


def test_zweiter_start_nach_abbruch_setzt_fort(umgebung, monkeypatch, capsys):
    lege_an(umgebung)
    r = Rechner(umgebung)
    r.rot = {("ks_struktur_migration", "kalter-stern")}

    assert uf.main([], naht=r) == 1
    befehle = [z for z in capsys.readouterr().out.splitlines() if "ks_umzug_fenster.py" in z]
    assert [z.endswith("--zurueck") for z in befehle] == [False, True]
    vorzustand = sicherung(umgebung, "umzug_fenster.json").read_text(encoding="utf-8")
    liste = sicherung(umgebung, "orca_vor_umzug.json").read_text(encoding="utf-8")

    # Auch ein halber Rueckweg haelt in Schritt 1 nicht am Schalter an: es kommt bis zur Rueckfrage.
    r.rot, r.antworten, r.fragen = set(), ["nein"], []
    r.schalter = {"kalter-stern": "nicht messbar"}
    zurueck_halb = {"nach": "alt", "schritte": {"ordner": "geplant"}, "baeume_offen": False}
    with monkeypatch.context() as m:
        m.setattr(uf.sm, "lies_journal", lambda projekt: zurueck_halb if projekt == "kalter-stern" else None)
        assert uf.main([], naht=r) == 2
    assert len(r.fragen) == 1

    # `pruefen` endet mit Exit 0, nennt aber das falsche Wort: das haelt an.
    r.rot, r.antworten, r.liste, r.kinder = set(), ["ja"], ["spaetere Liste"], []
    r.schalter_danach = {"ks-bau": "alt"}
    # Der halb umgezogene Ordner (Journal nach "neu", nicht fertig) haelt in Schritt 1 nicht am Schalter an.
    r.schalter = {"kalter-stern": "nicht messbar"}
    halb = {"nach": "neu", "schritte": {"ordner": "geplant"}, "baeume_offen": False}
    with monkeypatch.context() as m:
        m.setattr(uf.sm, "lies_journal", lambda projekt: halb if projekt == "kalter-stern" else None)
        assert uf.main([], naht=r) == 1
    r.schalter = {}
    umzuege = [a[a.index("--projekt") + 1] for _, a in r.gelaufen("ks_struktur_migration") if a[0] == "umbenennen"]
    assert umzuege == ["kalter-stern"] and not r.gelaufen("codex_haken_einrichten")
    assert sicherung(umgebung, "umzug_fenster.json").read_text(encoding="utf-8") == vorzustand

    r.schalter_danach, r.antworten = {}, ["ja"]
    assert uf.main([], naht=r) == 0
    assert not sicherung(umgebung, "umzug_fenster.json").exists()
    assert [d.read_text(encoding="utf-8") for d in abgelegt(umgebung)] == [vorzustand]
    assert sicherung(umgebung, "orca_vor_umzug.json").read_text(encoding="utf-8") == liste
    assert r.aussen.aktiv and r.gelaufen("herzschlag_umstellen")


@pytest.mark.parametrize("gescheitert", ["ks-bau", "kalter-stern"], ids=["vor-dem-ersten", "nach-dem-ersten"])
def test_rueckweg_nach_halbem_umzug_kommt_ans_ende(umgebung, gescheitert):
    lege_an(umgebung)
    r = Rechner(umgebung)
    r.rot = {("ks_struktur_migration", gescheitert)}
    assert uf.main([], naht=r) == 1
    assert not r.aussen.aktiv and not r.sammler_da

    r.rot, r.antworten = set(), ["ja"]
    assert uf.main(["--zurueck"], naht=r) == 0
    assert all(alt.is_dir() and not neu.exists() for alt, neu in orte(umgebung).values())
    assert r.aussen.aktiv and not r.sperre and r.sammler_da
    assert not sicherung(umgebung, "umzug_fenster.json").exists()


@pytest.mark.parametrize("lage", ["lief", "vorher gesperrt", "vorher aus", "keine aufgabe", "kein herzschlag"])
def test_herzschlag_steht_danach_wie_vorher(umgebung, monkeypatch, capsys, lage):
    lege_an(umgebung)
    r = Rechner(umgebung)
    if lage == "kein herzschlag":           # und kein Sammler: dann braucht es auch LF_BASIC nicht
        monkeypatch.delenv("LF_BASIC")
        r.aussen.vorhanden, r.aussen.prozesse_da, r.sammler_da = False, [], False
        assert uf.main([], naht=r) == 0
        assert not r.gelaufen("herzschlag_dauer") and not r.gelaufen("herzschlag_umstellen")
        assert "LF_BASIC" not in capsys.readouterr().out
        return
    r.aussen.laeuft = 2
    r.sperre = lage == "vorher gesperrt"
    r.aussen.aktiv = lage != "vorher aus"
    r.aussen.vorhanden = lage != "keine aufgabe"

    assert uf.main([], naht=r) == 0
    erster = r.folge.index("ks_struktur_migration ks-bau")
    assert r.folge.count("takt laeuft") == (0 if lage == "keine aufgabe" else 2)
    assert all(i < erster for i, w in enumerate(r.folge) if w.startswith("takt"))
    assert r.folge.index("beenden %d" % HERZ_PID) < erster
    befehl = str(orte(umgebung)["ks-bau"][1] / "scripts" / "herzschlag_umstellen.py")
    aus = capsys.readouterr().out
    if lage in ("vorher gesperrt", "vorher aus", "keine aufgabe"):
        assert r.sperre == (lage == "vorher gesperrt")
        assert r.aussen.aktiv == (lage != "vorher aus")
        assert not r.gelaufen("herzschlag_umstellen")
        assert befehl in aus.splitlines()[-1]           # die Schlussmeldung wiederholt das Ergebnis
    else:
        assert not r.sperre and r.aussen.aktiv and r.gelaufen("herzschlag_umstellen")
        assert r.folge.index("aufgabe enable") < r.folge.index("herzschlag_umstellen")


def test_zurueck_in_umgekehrter_reihenfolge_vom_alten_ort(umgebung):
    lege_an(umgebung, neu=True)
    r = Rechner(umgebung, neu=True)
    alt, neu = orte(umgebung)["ks-bau"]
    nach_dem_umzug = ("codex_haken_einrichten", "herzschlag_umstellen", "link_fuer_hans")

    def orte_der_aufrufe():
        erg = [s for s, a in r.kinder if s.stem in nach_dem_umzug or a[:1] == ["abgleichen"]]
        assert len(erg) == 4
        return {s.parent for s in erg}

    assert not sicherung(umgebung, "umzug_fenster.json").exists()
    assert uf.main(["--zurueck"], naht=r) == 0
    assert len(abgelegt(umgebung)) == 1
    umzuege = [i for i, w in enumerate(r.folge) if w.startswith("ks_struktur_migration k")]
    assert [r.folge[i].split()[1] for i in umzuege] == ["kalter-stern", "ks-bau"]
    for davor in ("takt ruht", "beenden %d" % HERZ_PID, "otel_collector stop"):
        assert r.folge.index(davor) < umzuege[0]
    assert orte_der_aufrufe() == {alt / "scripts"}
    assert len(r.fragen) == 1

    r.kinder, r.antworten = [], ["ja"]
    assert uf.main([], naht=r) == 0
    assert orte_der_aufrufe() == {neu / "scripts"}
    assert len(abgelegt(umgebung)) == 2 and r.aussen.link_aktiv

    # Sammler rot: der Link-Dienst wird trotzdem eingerichtet, und ein ausgeschalteter bleibt aus.
    r.kinder, r.antworten, r.aussen.link_aktiv = [], ["ja"], False
    r.rot = {("otel_collector", "abgleichen")}
    assert uf.main(["--zurueck"], naht=r) == 1
    assert r.gelaufen("link_fuer_hans") and not r.aussen.link_aktiv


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


def test_schlussmeldung_nennt_nur_bestaetigten_herzschlag(umgebung, capsys):
    lege_an(umgebung)
    r = Rechner(umgebung)
    r.rot = {("herzschlag_umstellen", None)}

    assert uf.main([], naht=r) == 1
    assert capsys.readouterr().out.splitlines()[-1].startswith("Herzschlag: AUS")
    assert not r.aussen.aktiv                   # zeigte sonst auf den verschwundenen Ordner
    assert r.sperre and not r.aussen.prozesse_da    # "AUS" heisst: auch die gestartete Schleife ist weg

    # Ein zweiter Start ohne "ja": die Schlussmeldung nennt den offenen Lauf samt Befehl zum Weiterfuehren.
    r.rot, r.antworten = set(), ["nein"]
    assert uf.main([], naht=r) == 2
    assert "ks_umzug_fenster.py" in capsys.readouterr().out.splitlines()[-1]

    r.antworten = ["ja", "nein"]
    assert uf.main([], naht=r) == 0
    assert capsys.readouterr().out.splitlines()[-1].startswith("Herzschlag: an.")
    assert r.aussen.aktiv

    # Strg+C waehrend eines Umstellens, das mit Exit 0 endet: angehalten, aber der Herzschlag bleibt an.
    r.strg_c, r.antworten = {"herzschlag_umstellen"}, ["ja"]
    assert uf.main([], naht=r) == 1
    assert capsys.readouterr().out.splitlines()[-1].startswith("Herzschlag: an.")
    assert r.aussen.aktiv and not r.sperre and r.aussen.prozesse_da


def test_gescheiterter_codex_schritt_laesst_herzschlag_und_dienste_nicht_aus(umgebung, capsys):
    lege_an(umgebung)
    r = Rechner(umgebung)
    r.rot = {("codex_haken_einrichten", None)}

    assert uf.main([], naht=r) == 1
    assert r.aussen.aktiv and not r.sperre and r.sammler_da
    assert r.gelaufen("herzschlag_umstellen") and r.gelaufen("link_fuer_hans")
    assert not sicherung(umgebung, "umzug_fenster.json").exists()
    letzte = capsys.readouterr().out.splitlines()[-1]           # der eine Befehl steht ganz am Ende
    assert str(orte(umgebung)["ks-bau"][1] / "scripts" / "codex_haken_einrichten.py") in letzte
    assert "--schreiben" in letzte


@pytest.mark.timeout(60)                        # haengt `kind`, endet der Lauf rot statt nie
def test_befehlsausgabe_steht_im_protokoll_und_nur_bei_fehlern_am_schirm(umgebung, monkeypatch, capsys):
    monkeypatch.setattr(uf, "MELDE_S", 0)       # jeder Takt gilt als faellig
    programm = umgebung.ort / "befehl.py"
    programm.write_text(
        "import sys, time\n"
        "for i in range(40):\n"
        "    print('zeile-%02d-ä' % i, flush=True)\n"
        "print('fehlerkanal', file=sys.stderr, flush=True)\n"
        "time.sleep(0.5)\n"                     # laenger als ein Takt
        "sys.exit(int(sys.argv[1]))\n", encoding="utf-8")
    alle = ["zeile-%02d-ä" % i for i in range(40)] + ["fehlerkanal"]

    class Echt(Rechner):
        kind = uf.Naht.kind

    f = uf.Fenster(Echt(umgebung), False)
    f.protokoll.beginne()

    def am_schirm():
        aus = capsys.readouterr().out.splitlines()
        return aus, [z.strip() for z in aus if z.strip() in alle]

    f.muss([sys.executable, str(programm), "0"], "gescheitert")
    aus, befehlszeilen = am_schirm()
    assert aus and not befehlszeilen            # nur die eigene Meldung, dass der Befehl noch laeuft

    with pytest.raises(uf.Halt):
        f.muss([sys.executable, str(programm), "1"], "gescheitert")
    aus, befehlszeilen = am_schirm()
    assert befehlszeilen == alle[-15:]
    assert any(str(f.protokoll.pfad) in z for z in aus)

    protokoll = Path(f.protokoll.pfad).read_text(encoding="utf-8")
    assert all(protokoll.count(zeile) == 2 for zeile in alle)       # je Lauf genau einmal

    # `umbenennen`: am Schirm nur die Gruende, sonst die letzten Zeilen ohne seine Befehle und Merkzettel.
    abbruch = umgebung.ort / "abbruch.py"
    abbruch.write_text("import sys\nprint(sys.argv[2])\nsys.exit(2)\n", encoding="utf-8")
    stumm = ["Aussen-Handgriff: a", "Hinweis: b", "weiter:  c", "zurueck: d"]

    def umbenennen(zeilen):
        f.lauf([sys.executable, str(abbruch), "umbenennen", "\n".join(zeilen)])
        return capsys.readouterr().out

    aus = umbenennen(["zeile-%d" % i for i in range(7)] + stumm)
    assert [z.strip() for z in aus.splitlines() if z.strip().startswith("zeile-")] == [
        "zeile-%d" % i for i in range(2, 7)]
    assert not any(z in aus for z in stumm)
    aus = umbenennen(["zeile-0", "ks-bau: Grund: anderes",
                      "ks-bau: Grund: erreichbare Sitzung s1 in %s" % (umgebung.dach / "4611"), *stumm])
    assert "anderes" in aus and "#4611" in aus and "zeile-0" not in aus
    assert not any(z in aus for z in stumm)
    assert all(z in Path(f.protokoll.pfad).read_text(encoding="utf-8") for z in stumm)

    # Strg+C, auch mehrfach: der Befehl laeuft zu Ende, seine Fehleranzeige kommt, erst dann der Abbruch.
    echt, offen = uf.subprocess.Popen.wait, [True, True]

    def wait(p, timeout=None):
        if offen:
            offen.pop()
            signal.raise_signal(signal.SIGINT)
        return echt(p, timeout)

    monkeypatch.setattr(uf.subprocess.Popen, "wait", wait)
    vorher = signal.getsignal(signal.SIGINT)
    with pytest.raises(KeyboardInterrupt):
        f.lauf([sys.executable, str(programm), "1"])
    assert f.rc == 1 and not offen and signal.getsignal(signal.SIGINT) is vorher
    assert am_schirm()[1] == alle[-15:]
