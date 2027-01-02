"""E3: `worker_automationen.py umstellen`. Orca ist eine Naht, Orte sind Wegwerf-Ordner; kein echter Wecker."""
import copy
import dataclasses
import json
import os
from pathlib import Path

import pytest

import worker_automationen as wau
import wurzeln
from worker_ablage import WorkerFehler

RAEUMEN = "KS-Worker-orte-raeumen"


def _repo(pfad):
    (pfad / "scripts").mkdir(parents=True)
    for name in ("worker_automationen.py", "worker_start.py", "y.py"):     # die Skripte, die die Wecker nennen
        (pfad / "scripts" / name).write_text("# x", encoding="utf-8")
    return pfad


@pytest.fixture
def lage(tmp_path, monkeypatch):
    """(Hauptordner, Klon, Sicherungs-Ordner) in Wegwerf-Ordnern; die origin-Frage an git beantwortet eine Naht."""
    haupt = _repo(tmp_path / "Bau_System")
    klon = _repo(tmp_path / "Bau_System.fremd" / "ks-bau" / "_haupt")
    for name in ("KS_AUFTRAG_ORT", "KS_MAIN_ROOT", "MAIN_ROOT", "REPO_ROOT", "KS_FREMD_ABLAGE",
                 "KS_WORKTREES_ROOT", "KS_TICKET_WORKTREES"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("KS_SYSTEM_ORT", str(tmp_path))
    ablage = Path(os.environ["KS_ABLAGE_ORDNER"])      # Wegwerf-Ordner aus conftest
    monkeypatch.setattr(wurzeln, "_origin_adresse", lambda pfad, *a: (0, "https://example.invalid/t/ks-bau.git"))
    monkeypatch.setattr(wau, "_HERE", klon / "scripts")
    monkeypatch.setattr(wau, "wecker_hauptordner", lambda: haupt.as_posix())
    # `umstellen` nimmt den Hauptordner aus der Regel. Er bleibt auch fest, wenn ein Test den System-Ort verlegt.
    regel = wurzeln.grundkopien
    monkeypatch.setattr(wurzeln, "grundkopien",
                        lambda **kw: dataclasses.replace(regel(**kw), hauptordner=haupt.as_posix()))
    return haupt.as_posix(), klon.as_posix(), ablage


def wecker(haupt, name, nr, an=True):
    prompt = ('Führe aus: `python "%s/scripts/worker_start.py" x --abgekoppelt`.\n'
              'Danach `python "%s\\scripts\\worker_start.py" warten x` – "wörtlich" melden.\n'
              'Lies %s/docs/worker/x.md.' % (haupt, haupt.replace("/", "\\"), haupt))
    return {"id": "id-%d" % nr, "name": name, "enabled": an, "rrule": "0 4 * * *", "timezone": "Europe/Berlin",
            "missedRunGraceMinutes": 525600, "prompt": prompt,
            "precheck": {"command": "python %s/scripts/worker_automationen.py precheck" % haupt,
                         "timeoutSeconds": 180},
            "bot": {"botId": "b1", "runsIn": "new", "agentSetup": {"launch": {"model": "claude-haiku-4-5"}}}}


class Orca:
    def __init__(self, eintraege, verfaelschen=None):
        self.stand = copy.deepcopy(eintraege)
        self.aufrufe = []
        self.verfaelschen = verfaelschen

    def __call__(self, argv):
        self.aufrufe.append(list(argv))
        if argv[:2] == ["automations", "list"]:
            return 0, json.dumps({"ok": True, "result": {"automations": self.stand}}), ""
        assert argv[:2] == ["automations", "edit"], argv
        ziel = next(w for w in self.stand if w["id"] == argv[2])
        rest = list(argv[3:])
        while rest:
            flag = rest.pop(0)
            if flag in ("--enabled", "--disabled"):
                ziel["enabled"] = flag == "--enabled"
            elif flag == "--prompt":
                ziel["prompt"] = rest.pop(0)
            elif flag == "--precheck-timeout":
                ziel["precheck"]["timeoutSeconds"] = int(rest.pop(0))
            else:
                assert flag == "--precheck", flag
                ziel["precheck"]["command"] = rest.pop(0)
        if self.verfaelschen:
            self.verfaelschen(ziel)
        return 0, "{}", ""

    def edits(self):
        return [a for a in self.aufrufe if a[1] == "edit"]


def lauf(orca, erwartet=wau.EXIT_OK, **kw):
    aus = []
    assert wau.umstellen(orca=orca, ausgabe=aus.append, **kw) == erwartet, "\n".join(aus)
    return "\n".join(aus)


# Naechster: tests/test_worker_automationen.py::test_fest_create_argv_loest_namen_auf (anlegen);
# `umstellen` und sein Trockenlauf werden dort nicht geprueft.
# Rueckverfolgung: Plan, Etappe E3, Geplante Tests | Trockenlauf aendert nichts
def test_trockenlauf_aendert_nichts(lage, tmp_path, monkeypatch):
    haupt, klon, ablage = lage
    orca = Orca([wecker(haupt, "KS-Worker-a", 1), wecker(haupt, RAEUMEN, 2)])
    vorher = copy.deepcopy(orca.stand)
    for zurueck in (False, True):
        lauf(orca, zurueck=zurueck)
    ticket = _repo(tmp_path / "Bau_System.worktrees" / "7")
    monkeypatch.setattr(wau, "_HERE", ticket / "scripts")
    text = lauf(orca)
    assert "%s/scripts/worker_start.py" % klon in text and "Trockenlauf" in text, text
    with pytest.raises(WorkerFehler, match="Werkzeug-Kopie"):
        wau.umstellen(ausfuehren=True, orca=orca, ausgabe=lambda z: None)
    assert orca.stand == vorher and orca.edits() == [] and not (ablage / "wecker-umstellen").exists()


# Rueckverfolgung: Plan, Etappe E3, Geplante Tests | nur der Pfad aendert sich
def test_nur_der_pfad_aendert_sich(lage):
    haupt, klon, _ = lage
    fremd = dict(wecker(haupt, "Briefing", 3), prompt="Lies %s/docs/a.md" % haupt)
    fremd["precheck"] = {"command": "exit 0", "timeoutSeconds": 60}
    orca = Orca([wecker(haupt, "KS-Worker-a", 1), wecker(haupt, "KS-Neuerungen-Bericht", 2, an=False), fremd])
    vorher = copy.deepcopy(orca.stand)
    text = lauf(orca, ausfuehren=True)
    for alt, neu in zip(vorher[:2], orca.stand[:2]):
        soll = copy.deepcopy(alt)
        soll["prompt"] = (alt["prompt"].replace(haupt + "/scripts/", klon + "/scripts/")
                          .replace(haupt.replace("/", "\\") + "\\scripts\\", klon.replace("/", "\\") + "\\scripts\\"))
        soll["precheck"]["command"] = alt["precheck"]["command"].replace(haupt, klon)
        assert neu == soll
    assert orca.stand[2] == fremd
    assert "Briefing · nur genannt" in text and "%s/docs/worker/x.md" % haupt in text, text
    assert [a[1] for a in orca.aufrufe] == ["list", "edit", "list", "edit", "list"]
    lauf(orca, ausfuehren=True)
    assert len(orca.edits()) == 2      # zweiter Lauf: nichts mehr zu aendern


# Rueckverfolgung: Plan, Etappe E3, Geplante Tests | `--zurueck` stellt byte-gleich her
def test_zurueck_stellt_gleich_her(lage):
    haupt, klon, ablage = lage
    orca = Orca([wecker(haupt, "KS-Worker-a", 1)])
    vorher = copy.deepcopy(orca.stand)
    lauf(orca, ausfuehren=True)
    sicherung = ablage / "wecker-umstellen" / "id-1.json"
    erste = sicherung.read_bytes()
    orca.stand[0]["prompt"] = "von Hand: %s/scripts/y.py" % haupt
    lauf(orca, ausfuehren=True)
    assert sicherung.read_bytes() == erste      # Sicherung des Ursprungs bleibt
    lauf(orca, ausfuehren=True, zurueck=True, nur="a")   # von Hand geaendert: nur ausdruecklich
    assert orca.stand == vorher
    zahl = len(orca.edits())
    lauf(orca, ausfuehren=True, zurueck=True)
    assert len(orca.edits()) == zahl


# Rueckverfolgung: Plan, Etappe E3, Geplante Tests | abweichendes Ruecklesen ist laut
@pytest.mark.parametrize("verfaelschen", [
    lambda w: w.update(prompt=w["prompt"].replace("ü", "?")),
    lambda w: w.update(enabled=not w["enabled"]),
    lambda w: w["precheck"].update(timeoutSeconds=60),
    lambda w: w["bot"]["agentSetup"]["launch"].update(model="claude-sonnet-4-5"),
])
def test_abweichendes_ruecklesen_ist_laut(lage, verfaelschen):
    haupt, _, _ = lage
    orca = Orca([wecker(haupt, "KS-Worker-a", 1), wecker(haupt, "KS-Worker-b", 2)], verfaelschen)
    with pytest.raises(WorkerFehler, match="umstellen --zurueck --nur KS-Worker-a --ausfuehren"):
        wau.umstellen(ausfuehren=True, orca=orca, ausgabe=lambda z: None)
    assert len(orca.edits()) == 1


# Naechster: test_zurueck_stellt_gleich_her; dort aendert Orca weder Ein/Aus noch Zeitgrenze.
# Rueckverfolgung: Plan, Etappe E3, Geplante Tests | `--zurueck` stellt byte-gleich her
@pytest.mark.parametrize("an", [True, False])
def test_zurueck_stellt_auch_zeitgrenze_und_ein_aus_her(lage, an):
    haupt, _, _ = lage

    def umschalten(w):
        w["enabled"] = not an
        w["precheck"]["timeoutSeconds"] = 60

    orca = Orca([wecker(haupt, "KS-Worker-a", 1, an=an)], umschalten)
    vorher = copy.deepcopy(orca.stand)
    with pytest.raises(WorkerFehler, match="Rücklesen weicht ab"):
        lauf(orca, ausfuehren=True)
    orca.verfaelschen = None
    lauf(orca, ausfuehren=True, zurueck=True, nur="a")
    assert orca.stand == vorher


# Naechster: test_zurueck_stellt_gleich_her; dort aendert niemand den Wecker zwischen Umstellen und Zuruecksetzen.
# Rueckverfolgung: Plan, Etappe E3, Geplante Tests | abweichendes Ruecklesen ist laut
def test_zurueck_ueberschreibt_spaetere_aenderung_nicht_still(lage):
    haupt, _, _ = lage
    orca = Orca([wecker(haupt, "KS-Worker-a", 1), wecker(haupt, "KS-Worker-b", 2)])
    vorher = copy.deepcopy(orca.stand)
    lauf(orca, ausfuehren=True)
    orca.stand[0]["enabled"] = False            # von Hand nach der Umstellung
    orca.stand[0]["rrule"] = "0 5 * * *"
    bewusst = copy.deepcopy(orca.stand[0])
    text = lauf(orca, wau.EXIT_ABWEICHUNG, ausfuehren=True, zurueck=True)
    assert orca.stand == [bewusst, vorher[1]]
    assert "enabled" in text and "rrule" in text and "--nur KS-Worker-a" in text, text
    text = lauf(orca, wau.EXIT_ABWEICHUNG, ausfuehren=True, zurueck=True, nur="a")     # Zeit bleibt: laut
    assert "lässt sich nicht zurücksetzen · rrule" in text, text
    assert orca.stand[0] == dict(vorher[0], rrule="0 5 * * *")


# Naechster: test_nur_der_pfad_aendert_sich; dort laesst Orca Ein/Aus stehen.
# Rueckverfolgung: Plan, Etappe E3, Geplante Tests | ausgeschaltet bleibt ausgeschaltet
def test_ausgeschaltet_bleibt_ausgeschaltet(lage):
    haupt, _, _ = lage
    orca = Orca([wecker(haupt, "KS-Worker-a", 1, an=False)], lambda w: w.update(enabled=True))
    vorher = copy.deepcopy(orca.stand)
    with pytest.raises(WorkerFehler, match="enabled"):
        lauf(orca, ausfuehren=True)
    orca.verfaelschen = None
    lauf(orca, ausfuehren=True, zurueck=True, nur="a")
    assert orca.stand == vorher


class OrcaStandardZeit(Orca):
    """Nimmt an: `--precheck` ohne `--precheck-timeout` setzt Orca auf den Standard 60 s zurueck."""

    def __call__(self, argv):
        if "--precheck" in argv and "--precheck-timeout" not in argv:
            next(w for w in self.stand if w["id"] == argv[2])["precheck"]["timeoutSeconds"] = 60
        return super().__call__(argv)


# Naechster: test_nur_der_pfad_aendert_sich; dessen Orca behaelt die Zeitgrenze von selbst.
# Rueckverfolgung: Plan, Etappe E3, Geplante Tests | nur der Pfad aendert sich
def test_umstellen_gibt_zeitgrenze_mit(lage):
    haupt, klon, _ = lage
    orca = OrcaStandardZeit([wecker(haupt, "KS-Worker-a", 1)])
    lauf(orca, ausfuehren=True)
    assert orca.stand[0]["precheck"]["timeoutSeconds"] == 180 and klon in orca.stand[0]["prompt"]


# Naechster: test_trockenlauf_aendert_nichts; dort nur `umstellen` aus dem Ticket-Ordner, nie das Soll.
# Rueckverfolgung: Plan, Abschnitt a | In Befehlen und Vorpruefungen setzt `soll_wecker()` den Werkzeug-Ort ein
def test_soll_haengt_nicht_am_aufruf_ort(lage, tmp_path, monkeypatch):
    haupt, klon, _ = lage
    ticket = _repo(tmp_path / "Bau_System.worktrees" / "7")
    routine = {"routine": "x", "bot": "b1", "cron": "0 4 * * *",
               "befehl": 'python "%s/scripts/worker_start.py" x' % wau.HAUPTORDNER_PLATZHALTER}
    plan = {"zeitzone": "Europe/Berlin", "routinen": [routine]}
    solls = []
    for ort in (klon, haupt, ticket.as_posix()):
        monkeypatch.setattr(wau, "_HERE", Path(ort) / "scripts")
        solls.append(wau.soll_wecker(plan, routine, "claude", "claude-haiku-4-5"))
    assert solls[0] == solls[1] == solls[2]
    soll = solls[0]
    assert klon + "/scripts/worker_start.py" in soll["prompt"] and klon in soll["precheck"]

    alt = {"id": "id-1", "name": soll["name"], "enabled": False, "rrule": soll["cron"],
           "timezone": soll["zeitzone"], "missedRunGraceMinutes": soll["nachhol"],
           "prompt": soll["prompt"].replace(klon, haupt),
           "precheck": {"command": soll["precheck"].replace(klon, haupt), "timeoutSeconds": 60},
           "bot": {"botId": "b1", "runsIn": soll["runs_in"],
                   "agentSetup": {"agent": soll["agent"], "launch": {"model": soll["modell"]}}}}

    def orca(argv):
        ergebnis = {"bots": [{"id": "b1", "name": "b1"}]} if argv[0] == "bot" else {"automations": [alt]}
        return 0, json.dumps({"ok": True, "result": ergebnis}), ""

    monkeypatch.setattr(wau, "_HERE", Path(haupt) / "scripts")
    def wahl(routing, *, wahl_info):
        wahl_info["wahl_grund"] = "Test-Grund"
        return "claude", "claude-haiku-4-5"
    monkeypatch.setattr(wau, "modell_waehlen", wahl)
    aus = []
    assert wau.zeigen(plan, "b1", orca=orca, ausgabe=aus.append) == wau.EXIT_ABWEICHUNG
    text = "\n".join(aus)
    assert text.count("NICHT UMGESTELLT") == 2 and "ABWEICHUNG" not in text, text


# Rueckverfolgung: Plan, Etappe E3, Geplante Tests | `--ausfuehren` ohne `--nur` aendert `orte-raeumen` nicht
def test_ohne_nur_bleibt_orte_raeumen(lage):
    haupt, klon, _ = lage
    orca = Orca([wecker(haupt, RAEUMEN, 1), wecker(haupt, "KS-Worker-a", 2)])
    vorher = copy.deepcopy(orca.stand)
    text = lauf(orca, ausfuehren=True)
    assert orca.stand[0] == vorher[0] and klon in orca.stand[1]["prompt"]
    assert "ausgelassen" in text and "--nur %s" % RAEUMEN in text, text
    lauf(orca, ausfuehren=True, nur="orte-raeumen")
    assert klon in orca.stand[0]["prompt"]
    with pytest.raises(WorkerFehler, match="gibt-es-nicht"):
        wau.umstellen(nur="gibt-es-nicht", orca=orca, ausgabe=lambda z: None)


# Naechster: test_zurueck_stellt_gleich_her; dort schreibt niemand zwischen Pruefen und Ablegen der Sicherung.
# Rueckverfolgung: Plan, Etappe E3, Geplante Tests | `--zurueck` stellt byte-gleich her
def test_ursprungs_sicherung_wird_nie_ersetzt(lage, monkeypatch):
    haupt, _, ablage = lage
    sicherung = ablage / "wecker-umstellen" / "id-1.json"
    fremd = b'{"von": "anderem Lauf"}'
    echt = wau._stand

    def dazwischen(w):      # ein zweiter Lauf legt die Sicherung an, waehrend dieser sie vorbereitet
        sicherung.parent.mkdir(parents=True, exist_ok=True)
        sicherung.write_bytes(fremd)
        return echt(w)

    monkeypatch.setattr(wau, "_stand", dazwischen)
    wau._sichern(wecker(haupt, "KS-Worker-a", 1), ausgabe=lambda z: None)
    assert sicherung.read_bytes() == fremd
    assert [p.name for p in sicherung.parent.iterdir()] == ["id-1.json"]
    sicherung.unlink()      # Wegwerf-Datei dieses Tests
    monkeypatch.setattr(wau, "_stand", echt)

    def abbruch(*a, **kw):
        raise OSError("Platte voll")

    monkeypatch.setattr(wau.os, "fsync", abbruch)      # Schreiben bricht ab, bevor die Datei fertig ist
    with pytest.raises(OSError, match="Platte voll"):
        wau._sichern(wecker(haupt, "KS-Worker-a", 1), ausgabe=lambda z: None)
    assert list(sicherung.parent.iterdir()) == []      # nichts Halbes, auch nicht unter dem gueltigen Namen


# Naechster: test_zurueck_stellt_gleich_her; dort folgt auf den Rueckweg keine neue Umstellung.
# Rueckverfolgung: Plan, Etappe E3, Geplante Tests | `--zurueck` stellt byte-gleich her
def test_zweite_umstellung_nach_rueckweg_hat_neue_sicherung(lage):
    haupt, _, ablage = lage
    ursprung = ablage / "wecker-umstellen" / "id-1.json"
    orca = Orca([wecker(haupt, "KS-Worker-a", 1)])
    lauf(orca, ausfuehren=True)
    erste = ursprung.read_bytes()
    lauf(orca, zurueck=True)      # Trockenlauf verbraucht nichts
    assert ursprung.read_bytes() == erste
    lauf(orca, ausfuehren=True, zurueck=True)
    verbraucht = list(ursprung.parent.glob("id-1.verbraucht-*.json"))
    assert [p.read_bytes() for p in verbraucht] == [erste] and not ursprung.exists()
    orca.stand[0]["prompt"] += "\nneue Zeile"
    orca.stand[0]["enabled"] = False
    zweiter = copy.deepcopy(orca.stand)
    lauf(orca, ausfuehren=True)
    lauf(orca, ausfuehren=True, zurueck=True)
    assert orca.stand == zweiter


# Naechster: test_abweichendes_ruecklesen_ist_laut; dort ist die Sicherung so alt wie der Lauf.
# Rueckverfolgung: Plan, Etappe E3, Geplante Tests | abweichendes Ruecklesen ist laut
def test_angehalten_nennt_was_der_rueckweg_ueberschreibt(lage):
    haupt, _, _ = lage
    orca = Orca([wecker(haupt, "KS-Worker-a", 1)])
    lauf(orca, ausfuehren=True)
    orca.stand[0] = wecker(haupt, "KS-Worker-a", 1, an=False)     # von Hand zurueck und ausgeschaltet
    orca.verfaelschen = lambda w: w.update(prompt="kaputt")
    with pytest.raises(WorkerFehler) as fehler:
        lauf(orca, ausfuehren=True)
    text = str(fehler.value)
    assert "--nur" in text and "Sicherung ist älter" in text and "enabled" in text, text


# Naechster: test_nur_der_pfad_aendert_sich; dort gibt es jedes genannte Skript in der Kopie.
# Rueckverfolgung: Auftrag Audit a062369 Punkt 2 | Fehlt eines, diesen Wecker auslassen, laut nennen
def test_fehlendes_skript_laesst_wecker_stehen(lage):
    haupt, klon, _ = lage
    fremd = wecker(haupt, "KS-Morgen", 1)
    fremd["prompt"] += " `python %s/scripts/nur_hier.py`" % haupt
    orca = Orca([fremd, wecker(haupt, "KS-Worker-a", 2)])
    vorher = copy.deepcopy(orca.stand)
    for ausfuehren in (False, True):
        text = lauf(orca, wau.EXIT_ABWEICHUNG, ausfuehren=ausfuehren)
        assert "KS-Morgen · ausgelassen · Skript fehlt in der Werkzeug-Kopie: scripts/nur_hier.py" in text, text
        assert "1 Wecker" in text, text
    assert orca.stand[0] == vorher[0] and klon in orca.stand[1]["prompt"]
    assert [a[2] for a in orca.edits()] == ["id-2"]


# Naechster: test_fehlendes_skript_laesst_wecker_stehen; dort nur ein `.py`-Name ohne Leerzeichen.
# Rueckverfolgung: Auftrag Audit 7c3c034b13d7 | Jede Fundstelle muss sich auf eine vorhandene Datei aufloesen
@pytest.mark.parametrize("genannt, datei, fehlt", [
    ('python "{h}/scripts/mein skript.py"', None, "scripts/mein skript.py"),
    ('python "{h}/scripts/mein skript.py"', "mein skript.py", None),
    ('Lies {h}/scripts/Prüfliste.md.', "Prüfliste.md", None),
    ('python {h}/scripts/x.py neu.py', "x.py neu.py", "scripts/x.py"),      # aufgerufen wird `x.py`
    ('python {h}/scripts/y.py neu.py', None, None),                         # `neu.py` ist ein Argument
    ('python "{h}/scripts/y.py', None, "scripts/y.py"),                     # schliessendes Zeichen fehlt
    ('ruby {h}/scripts/tool.rb', None, "scripts/tool.rb"),
    ('python {h}/scripts/y.py.bak', None, "scripts/y.py.bak"),
    ('pythonw {h}/scripts/y.pyw', None, "scripts/y.pyw"),
    ('python "{h}/scripts/y.py alt.py"', None, "scripts/y.py alt.py"),
])
def test_jede_fundstelle_braucht_ihre_datei(lage, genannt, datei, fehlt):
    haupt, klon, _ = lage
    if datei:
        (Path(klon) / "scripts" / datei).write_text("# x", encoding="utf-8")
    eigen = wecker(haupt, "KS-Morgen", 1)
    eigen["prompt"] += " " + genannt.format(h=haupt)
    orca = Orca([eigen, wecker(haupt, "KS-Worker-a", 2)])
    text = lauf(orca, wau.EXIT_ABWEICHUNG if fehlt else wau.EXIT_OK, ausfuehren=True)
    if fehlt:
        assert "KS-Morgen · ausgelassen · Skript fehlt in der Werkzeug-Kopie: %s\n" % fehlt in text, text
    assert [a[2] for a in orca.edits()] == (["id-2"] if fehlt else ["id-1", "id-2"])


# Naechster: test_jede_fundstelle_braucht_ihre_datei; dort hat der Zielpfad kein Leerzeichen.
# Rueckverfolgung: Auftrag Audit 545881043dfd | Unzitiert bei Zielpfad mit Leerzeichen: Wecker stehen lassen
@pytest.mark.parametrize("genannt, bleibt", [
    ('python {h}/scripts/y.py', True),
    ('python "{h}/scripts/y.py"', False),
    ("python '{h}/scripts/y.py'", False),
])
def test_zielpfad_mit_leerzeichen_braucht_anfuehrung(lage, tmp_path, monkeypatch, genannt, bleibt):
    haupt = lage[0]
    ort = tmp_path / "mit leer"
    klon = _repo(ort / "Bau_System.fremd" / "ks-bau" / "_haupt")
    monkeypatch.setenv("KS_SYSTEM_ORT", str(ort))
    monkeypatch.setattr(wau, "_HERE", klon / "scripts")
    eintrag = wecker(haupt, "KS-Morgen", 1)
    eintrag["prompt"] = genannt.format(h=haupt)
    eintrag["precheck"]["command"] = f'python "{haupt}/scripts/worker_automationen.py" precheck'
    orca = Orca([eintrag])
    vorher = copy.deepcopy(orca.stand)
    for ausfuehren in (False, True):
        text = lauf(orca, wau.EXIT_ABWEICHUNG if bleibt else wau.EXIT_OK, ausfuehren=ausfuehren)
        meldung = f"KS-Morgen · ausgelassen · Zielpfad {klon.as_posix()} braucht Anführungszeichen"
        assert (meldung in text) is bleibt, text
        assert "Skript fehlt" not in text, text
    if bleibt:
        assert orca.stand == vorher and not orca.edits()
    else:
        assert orca.stand[0]["prompt"] == genannt.format(h=klon.as_posix())


# Naechster: test_ohne_nur_bleibt_orte_raeumen; dort der loeschende Wecker, nicht der ausgeschaltete.
# Rueckverfolgung: Audit 88d15a5c1e68 Punkt 2 | `newsfeed` wird nur mit ausdruecklichem `--nur` umgestellt
def test_ohne_nur_bleibt_newsfeed(lage):
    haupt, klon, _ = lage
    orca = Orca([wecker(haupt, "KS-Worker-newsfeed", 1, an=False), wecker(haupt, "KS-Worker-a", 2)])
    vorher = copy.deepcopy(orca.stand)
    text = lauf(orca, ausfuehren=True)
    assert "ausgelassen: KS-Worker-newsfeed · nur einzeln mit --nur KS-Worker-newsfeed · vom Bauherrn" in text, text
    assert orca.stand[0] == vorher[0] and klon in orca.stand[1]["prompt"]
    lauf(orca, ausfuehren=True, nur="newsfeed")
    assert klon in orca.stand[0]["prompt"] and orca.stand[0]["enabled"] is False


# Naechster: test_zurueck_ueberschreibt_spaetere_aenderung_nicht_still; dort ist die Sicherung nach dem Lauf offen.
# Rueckverfolgung: Code-Durchsicht 21523ae91548, Fund 2 | set the backup aside once the resettable fields match
def test_zurueck_verbraucht_sicherung_trotz_festem_feld(lage):
    haupt, _, ablage = lage
    orca = Orca([wecker(haupt, "KS-Worker-a", 1)])
    vorher = copy.deepcopy(orca.stand[0])
    lauf(orca, ausfuehren=True)
    orca.stand[0]["rrule"] = "0 5 * * *"
    text = lauf(orca, wau.EXIT_ABWEICHUNG, ausfuehren=True, zurueck=True, nur="a")
    assert orca.stand[0] == dict(vorher, rrule="0 5 * * *")
    assert "Sicherung verbraucht" in text, text
    assert not list(ablage.rglob("id-1.json")) and len(list(ablage.rglob("id-1.verbraucht-*.json"))) == 1


# Naechster: test_soll_haengt_nicht_am_aufruf_ort (Routine mit Platzhalter); eine Wache hat keinen Platzhalter.
# Rueckverfolgung: Code-Durchsicht 21523ae91548, Fund 3 | apply the same path mapping to the wache prompt
def test_wache_auftrag_folgt_dem_umstellen(lage, monkeypatch):
    haupt, klon, _ = lage
    wache = {"wache": "w", "bot": "b1", "cron": "0 4 * * *", "modell": "claude-haiku-5-5",
             "auftrag": "python %s/scripts/y.py zeigen" % haupt}
    plan = {"zeitzone": "Europe/Berlin", "routinen": [], "wachen": [wache]}
    soll = wau.soll_wecker(plan, wache, "claude", "claude-haiku-4-5")
    assert klon + "/scripts/y.py" in soll["prompt"] and haupt + "/scripts" not in soll["prompt"]
    def wahl(routing, *, wahl_info):
        wahl_info["wahl_grund"] = "Test-Grund"
        return "claude", "claude-haiku-5-5"
    monkeypatch.setattr(wau, "modell_waehlen", wahl)
    stand = {"id": "id-1", "name": soll["name"], "enabled": False, "rrule": soll["cron"],
             "timezone": soll["zeitzone"], "missedRunGraceMinutes": soll["nachhol"],
             "precheck": {"command": soll["precheck"]},
             "bot": {"botId": "b1", "runsIn": "new",
                     "agentSetup": {"agent": "claude", "launch": {"model": "claude-haiku-5-5"}}}}

    def orca(argv):
        ergebnis = {"bots": [{"id": "b1", "name": "b1"}]} if argv[0] == "bot" else {"automations": [stand]}
        return 0, json.dumps({"ok": True, "result": ergebnis}), ""

    # vor dem Umstellen (roh, mit und ohne Absender-Marke) und danach: keine Abweichung
    for prompt in (wache["auftrag"], wau.soll_wecker(plan, wache, "claude", "x")["prompt_bestand"][1],
                   soll["prompt"]):
        stand["prompt"] = prompt
        aus = []
        assert wau.zeigen(plan, "b1", orca=orca, ausgabe=aus.append) == wau.EXIT_OK, "\n".join(aus)
