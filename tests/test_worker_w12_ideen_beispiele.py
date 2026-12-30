"""W12/#2621: Abnahme vor dem Produkt-Bau, ohne Netz und ohne Kindprozesse.

Schreib-Scope: nur diese Datei; Produkt-Abhaengigkeiten (read-only):
worker_ablage, worker_ideen (noch zu bauen), worker_start, worker_tafel,
ticket_sitzung._gh. Weitere Schreib-Abhaengigkeiten: leer.

Offene Signaturen werden hier explizit festgelegt, nicht adaptiv erraten:
Vorschlag = dict mit schluessel/routine/titel/text/lauf_datum;
annehmen(ids, *, gh, sperre, ausgabe), ablehnen(ids);
worker_tafel.main(argv, *, jetzt, gh, sperre) fuer die CLI-Annahme;
sperre(pfad, timeout=0) liefert einen Contextmanager;
neuerungen: gepruefte Liste in daten['vorschlaege'], Eintraege
{kennung, urteil}; Parser gibt genau diese Liste zurueck;
newsfeed: gepruefte Schreiber-Antwort in daten['antwort'].
CLI benutzt die Standard-Abhaengigkeiten, daher wird dort nur die echte
Systemgrenze ticket_sitzung._gh ersetzt, nicht die Annahme-Logik.

Die im Auftrag leeren Code-Spannen der Beispiele 5/9 werden NICHT neu
definiert: fuer Marker gilt ausschliesslich das vollstaendige Konzept E-C.
V5: Lastprobe erst mit Produkt-Code sinnvoll; jetzt absichtlich rote Abnahme.
"""

from contextlib import contextmanager
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
from types import SimpleNamespace

import pytest


ROOT = Path(__file__).resolve().parents[1]
HEUTE = date(2026, 11, 20)
JETZT = datetime(2026, 11, 20, 12, tzinfo=timezone.utc)
ZEIT = JETZT.isoformat()
ROUTINEN = ("newsfeed", "neuerungen", "pakete", "deadcode", "vorschlaege",
            "wackler", "regeln", "systemzustand", "pr-tag")


@pytest.fixture(autouse=True)
def isoliert(monkeypatch, tmp_path, _ablage_ordner_isoliert):
    """Conftest bewacht KS_ABLAGE_ORDNER; kein echter Prozess darf entkommen."""
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))

    def verboten(*args, **kwargs):
        raise AssertionError("W12-Abnahme darf keinen Kindprozess starten")

    common = tmp_path / "wurzel" / ".git"
    common.mkdir(parents=True)

    def git_ortsprobe(argv, **kwargs):
        # wurzeln.py bestimmt beim Import seinen Ort ueber Git. Nur diese
        # Systemgrenze beantworten; jeder andere Prozess bleibt verboten.
        assert argv[:2] == ["git", "-C"] and Path(argv[2]) == ROOT, argv
        assert argv[3:] == ["rev-parse", "--path-format=absolute", "--git-common-dir", "--show-toplevel"], argv
        return subprocess.CompletedProcess(argv, 0, f"{common.as_posix()}\n{ROOT.as_posix()}\n", "")

    vorher = set(sys.modules)
    monkeypatch.setattr(subprocess, "run", git_ortsprobe)
    monkeypatch.setattr(subprocess, "Popen", verboten)
    try:
        yield
    finally:
        # Neu importierte Projektmodule duerfen keinen Fake-Standort in spaetere
        # Tests tragen; bestehende Module/Klassen werden niemals neu geladen.
        for name in set(sys.modules) - vorher:
            modul = sys.modules[name]
            pfad = getattr(modul, "__file__", None)
            if pfad is not None and Path(pfad).is_relative_to(ROOT):
                sys.modules.pop(name)


def alle(wa):
    return [v for status in ("offen", "in_annahme", "angenommen", "abgelehnt")
            for v in wa.vorschlaege_lesen(status)]


def vorschlag(schluessel, nummer=1):
    routine = schluessel.split(":", 1)[0]
    kurz = hashlib.sha1(schluessel.encode()).hexdigest()[:6]
    return {"schluessel": schluessel, "routine": routine,
            "titel": f"WORKER-{routine.upper()}-{kurz}-01: Satz {nummer:02d}",
            "text": f"Kerninhalt {nummer:02d}", "lauf_datum": HEUTE.isoformat()}


def speichern(wa, vorschlaege, *, art="bericht", faelle=None):
    return wa.lauf_schreiben("pakete", art, "Testbericht", faelle, False,
                            lauf_datum=HEUTE, gestartet=ZEIT, beendet=ZEIT,
                            vorschlaege=vorschlaege)


def fuellen(wa, n):
    speichern(wa, [vorschlag(f"pakete:p{i}==1", i) for i in range(1, n + 1)])
    return wa.vorschlaege_lesen("offen")


def paketdaten():
    melden = [{"nr": 0, "grund": "sicherheit", "detail": f"pillow==12.1.0:CVE-{i}",
               "paket": "pillow", "version": "12.1.0", "id": f"CVE-{i}",
               "behoben_ab": ["12.2.0"], "listen": ["requirements.txt"],
               "quelle": "pip-audit"} for i in range(3)]
    melden.append(dict(melden[0], paket="altpaket", version="1.0", id="CVE-alt",
                       detail="altpaket==1.0:CVE-alt", behoben_ab=[]))
    return {"routine": "pakete", "melden": melden, "uebersprungen": [], "warnungen": []}


def neuerungen(zitat="Original-Skript-Zitat"):
    return {"routine": "neuerungen", "uebersprungen": [], "warnungen": [],
            "melden": [{"kennung": "codex@0.9.1#4", "werkzeug": "codex",
                        "version": "0.9.1", "zitat": zitat,
                        "fundstellen": ["scripts/worker_start.py:4"]}],
            "vorschlaege": [{"kennung": "codex@0.9.1#4", "urteil": "gebrochen"}]}


def newsdaten():
    urls = ["HTTPS://Example.org/Artikel?x=1&utm_source=a#oben",
            "https://example.org/Artikel?x=1&utm_source=b#unten",
            "https://example.org/direkt", "https://example.org/indirekt"]
    kandidaten = [{"id": f"k{i}", "titel": f"Artikel {i}", "url": url,
                   "datum": HEUTE.isoformat(), "quelle": f"Feed {i}", "bild": None}
                  for i, url in enumerate(urls)]
    meldungen = [{"id": k["id"], "block": block, "bezug": "KS",
                  "headline": k["titel"], "zusammenfassung": "Ein Kerninhalt.",
                  "warum_ks": "Neuer Weg.", "einordnung": "neu"}
                 for k, block in zip(kandidaten, ("idee", "idee", "direkt", "indirekt"))]
    # Zeitfenster und Gedaechtnis entsprechen worker_newsfeed.lauf; der echte
    # Textbericht liest stand/fenster_seit auch bei ersetzter Such-Stufe.
    return {"routine": "newsfeed", "stand": ZEIT,
            "fenster_seit": "2026-11-19T12:00:00+00:00", "nur_pruefen": False,
            "gedaechtnis": {"urls": [], "suchbegriffe": []}, "ideen": [],
            "kandidaten": kandidaten, "repos": [], "quellen": [],
            "fehler": [], "grep": [], "kontext": "KS", "suchbegriffe": [],
            "melden": [], "uebersprungen": [], "warnungen": [],
            "antwort": {"meldungen": meldungen, "drift": [], "wenig_los": False,
                        "auffaelligkeiten": []}}


def starter(ws, tmp_path, routine, daten, *, antwort="Testbericht.", fehler=False):
    """Echter Starter/echte Ablage; Git, Skript und Modell sind Systemgrenzen."""
    root = tmp_path / ("welt-" + routine)
    (root / ".git").mkdir(parents=True, exist_ok=True)
    (root / "scripts").mkdir(exist_ok=True)
    (root / "docs/worker").mkdir(parents=True, exist_ok=True)
    # Keine Ersatz-Implementierung: nur vorhandene echte Dateien an den Test-Startort kopieren.
    skriptname = "worker_" + routine.replace("-", "_") + ".py"
    for name in ("worker_start.py", skriptname):
        shutil.copyfile(ROOT / "scripts" / name, root / "scripts" / name)
    # Echter Auftrag inklusive Kopf: keine abgeschwaechte modell:nein-Variante.
    auftrag = (ROOT / "docs/worker" / f"{routine}.md").read_text(encoding="utf-8")
    (root / "docs/worker" / f"{routine}.md").write_text(auftrag, encoding="utf-8")

    class Aussen(ws.Aussen):
        def __init__(self, root):
            super().__init__(root)
            self.fragen = []
            self.modell_aufrufe = []

        def git(self, *args):
            if args[0] == "show":
                return auftrag
            assert args[0] in ("fetch", "rev-parse"), args
            return "a" * 40

        def festes_skript(self, *args, **kwargs):
            if fehler:
                raise ws.WorkerFehler("Test: festes Skript fehlgeschlagen")
            return deepcopy(daten)

        def waehle(self, *, benutzt=()):
            from _worker_ablage import wahl_aus_testdaten
            return wahl_aus_testdaten([("test", "modell")], benutzt=benutzt)

        def adapter(self, argv):
            if argv == ["run", "--help"]:
                return 0, " ".join((ws.ADAPTER_SCHALTER_OHNE_WERKZEUGE,
                                     ws.ADAPTER_PROFIL_NUR_WEB)), ""
            self.modell_aufrufe.append(argv)
            text = antwort
            if routine == "newsfeed":
                text = json.dumps(daten["antwort"], ensure_ascii=False)
            assert text is not None, "Modell-Antwort muss explizit gesetzt sein"
            return 0, json.dumps({"cli": "test", "model": "modell", "raw_output": text,
                                   "meta": {"returncode": 0, "run_status": "ok"}}), ""

        def frage(self, frage, modell, *, wahl_grund=None):
            # Nur die Classifier-Systemgrenze ersetzen; Planung, Auswertung,
            # Bericht und Ablage der Urteilsstufe bleiben echter Produkt-Code.
            self.fragen.append((frage, modell))
            return SimpleNamespace(wert="ja", sicherheit=1.0, fehler=None,
                                   pruefpunkt=None, beleg=None)

        def gh_lesen(self, *args):
            raise AssertionError(("unerwarteter GitHub-Lesezugriff", args))

        def ticket_kommentieren(self, *args):
            raise AssertionError(("unerwarteter GitHub-Schreibzugriff", args))

    return root, Aussen(root)


def laufen(ws, root, aussen, routine, *, trocken=False):
    ausgabe = []
    rc = ws.starten(routine, trocken, root=root, main_root=root, aussen=aussen,
                    heute=HEUTE, ausgabe=ausgabe.append)
    return rc, "\n".join(ausgabe)


class FakeGh:
    """Ganze gh-Grenze: stdout wie _gh, SystemExit bei gh-Fehlern."""

    def __init__(self, *, kinder=(), suche=(), create="url", ausfall=None):
        self.kinder = list(kinder)
        self.suche = list(suche)
        self.create = create
        self.ausfall = ausfall
        self.aufrufe = []
        self.angelegt = []
        self.beim_lesen = None

    def __call__(self, *args, **kwargs):
        self.aufrufe.append(args)
        if args[:2] == ("issue", "create"):
            if self.create == "fehler":
                raise SystemExit("gh issue create fehlgeschlagen")
            nr = 800 + len(self.angelegt)
            body = args[args.index("--body") + 1]
            self.angelegt.append({"number": nr, "body": body, "state": "OPEN"})
            self.kinder.append(self.angelegt[-1])
            return (f"https://github.com/test/repo/issues/{nr}\n"
                    if self.create == "url" else "Antwort ohne Ticket-URL")
        if args[:2] == ("issue", "list"):
            assert args[args.index("--state") + 1] == "all"
            assert args[args.index("--search") + 1] == '"worker-idee" in:body'
            assert args[args.index("--limit") + 1] == "1000"
            assert set(args[args.index("--json") + 1].split(",")) == {"number", "body", "state"}
            if self.ausfall == "suche":
                raise SystemExit("Marker-Suche ausgefallen")
            return json.dumps(self.suche)
        if args[0] == "api" and any("/issues/2618/sub_issues" in str(a) for a in args):
            if self.beim_lesen is not None:
                callback = self.beim_lesen
                self.beim_lesen = None
                callback()
            if self.ausfall == "kinder":
                raise SystemExit("Unter-Tickets nicht lesbar")
            return json.dumps(self.kinder)
        raise AssertionError(("nicht spezifizierter gh-Aufruf", args, kwargs))


class FakeSperre:
    """OS-Grenze injiziert; belegt bleibt belegt bis zum Verlassen des Halters."""

    def __init__(self, fehlerklasse):
        self.fehlerklasse = fehlerklasse
        self.belegt = False
        self.erhalten = 0
        self.abgewiesen = 0
        self.pfade = []

    @contextmanager
    def __call__(self, pfad, *, timeout):
        assert timeout == 0
        assert Path(pfad) == Path(os.environ["KS_ABLAGE_ORDNER"]) / "ideen-annahme.sperre"
        self.pfade.append(Path(pfad))
        if self.belegt:
            self.abgewiesen += 1
            raise self.fehlerklasse("Eine andere Annahme läuft")
        self.belegt = True
        self.erhalten += 1
        try:
            yield self
        finally:
            self.belegt = False


def marker(v):
    return "<!-- worker-idee: %s -->" % v["schluessel"]


def annehmen(wi, ids, gh, sperre):
    ausgabe = []
    wi.annehmen(ids, gh=gh, sperre=sperre, ausgabe=ausgabe.append)
    return "\n".join(ausgabe)


def status(wa, nummer):
    return next(v for v in alle(wa) if v["id"] == nummer)


def test_beispiel_4_menge_begrenzt(capsys):
    import worker_ablage as wa
    import worker_tafel as wt

    plan = {"routinen": [], "chats": {"system": {"ticket": 1}, "newsfeed": {"ticket": 2}},
            "toleranz_min": 120}
    # Ein echter bestehender Handlungsfall muss auch mit 25 Ideen identisch bleiben.
    plan["routinen"] = [{"routine": "pakete", "gruppe": "system", "aktiv": False}]
    wa.lauf_schreiben("pakete", "bericht", "Altbericht", [{"kennung": "alt", "text": "Bestandsfall"}],
                     True, gestartet=ZEIT, beendet=ZEIT)
    vorher = wt.lage(plan, jetzt=JETZT)
    # Soll-Alter kommt aus den Eingaben, niemals aus vorschlaege_lesen:
    # Einfuegereihenfolge und Laufdatum steigen gemeinsam. Routine, Schluessel
    # und Titel laufen absichtlich nicht in dieser Reihenfolge.
    rows = []
    for i in range(1, 26):
        routine = ("pakete", "newsfeed", "neuerungen", "deadcode")[(i - 1) % 4]
        v = vorschlag(f"{routine}:alter-{26 - i:02d}", 26 - i)
        datum = HEUTE - timedelta(days=26 - i)
        v["lauf_datum"] = datum.isoformat()
        wa.lauf_schreiben(routine, "bericht", "Testbericht", None, False,
                          lauf_datum=datum, gestartet=ZEIT, beendet=ZEIT,
                          vorschlaege=[v])
        rows.append(dict(v, id=i))
    assert len(wa.vorschlaege_lesen("offen")) == 25
    assert wt.main(["ideen"], jetzt=JETZT) == 0
    text = capsys.readouterr().out
    positionen = []
    for v in rows[:10]:
        assert any(re.search(r"(?<!\d)%d(?!\d)" % v["id"], z)
                   and v["routine"] in z and v["titel"] in z for z in text.splitlines())
        assert v["text"] in text
        positionen.append(text.index(v["titel"]))
    assert positionen == sorted(positionen)
    assert all(v["titel"] not in text for v in rows[10:])
    assert "… und 15 weitere" in text
    assert "idee-annehmen" in text and "idee-ablehnen" in text
    nachher = wt.lage(plan, jetzt=JETZT)
    ideenzeilen = [z for z in nachher.splitlines() if z.startswith("IDEEN-VORSCHLÄGE")]
    assert ideenzeilen == ["IDEEN-VORSCHLÄGE · 25 offen · python scripts/worker_tafel.py ideen"]
    assert "\n".join(z for z in nachher.splitlines() if z not in ideenzeilen) == vorher


def test_beispiel_5_annehmen_cli(monkeypatch, capsys):
    import worker_ablage as wa
    import worker_tafel as wt
    import ticket_sitzung as ts

    v = fuellen(wa, 3)[2]
    assert v["id"] == 3
    gh = FakeGh(kinder=[{"number": 700, "body": "Anderes Ticket", "state": "CLOSED"}])
    monkeypatch.setattr(ts, "_gh", gh)
    sperre = FakeSperre(wa.WorkerFehler)
    assert wt.main(["idee-annehmen", "3"], jetzt=JETZT, gh=gh, sperre=sperre) == 0
    text = capsys.readouterr().out
    assert len(gh.angelegt) == 1
    args = next(a for a in gh.aufrufe if a[:2] == ("issue", "create"))
    assert args[args.index("--parent") + 1] == "2618"
    assert {args[i + 1] for i, a in enumerate(args) if a == "--label"} == {"idee", "notwendigkeit:kann"}
    assert sperre.erhalten == 1 and not sperre.belegt
    assert args[args.index("--title") + 1] == v["titel"]
    body = args[args.index("--body") + 1]
    assert body.rstrip().endswith(marker(v)) and body.count(marker(v)) == 1
    assert v["routine"] in body and v["lauf_datum"] in body and v["text"] in body
    assert "Vorschlag eines Workers, von Hans angenommen am" in body and "Ist-Stand" in body
    assert status(wa, 3)["status"] == "angenommen" and status(wa, 3)["ticket_nr"] == 800
    assert "800" in text and "Sammel-Ticket trägt jetzt 2 von 100" in text


@pytest.mark.parametrize("kollision", [False, True])
def test_beispiel_6_wiederaufnahme_voller_marker(kollision):
    import worker_ideen as wi
    import worker_ablage as wa

    schluessel = "pakete:kollision6691==1"
    anderer_schluessel = "pakete:kollision7308==1"
    assert hashlib.sha1(schluessel.encode()).hexdigest()[:6] == "f8c04b"
    assert hashlib.sha1(anderer_schluessel.encode()).hexdigest()[:6] == "f8c04b"
    speichern(wa, [vorschlag(schluessel)])
    v = wa.vorschlaege_lesen("offen")[0]
    wa.vorschlag_entscheiden(v["id"], "in_annahme")
    anderer = vorschlag(anderer_schluessel)
    assert anderer["titel"] == v["titel"] and anderer["schluessel"] != v["schluessel"]
    body = marker(anderer) if kollision else marker(v)
    gh = FakeGh(kinder=[{"number": 712, "title": v["titel"], "body": body, "state": "CLOSED"}])
    text = annehmen(wi, [v["id"]], gh, FakeSperre(wa.WorkerFehler))
    row = status(wa, v["id"])
    assert row["status"] == "angenommen"
    if kollision:
        assert len(gh.angelegt) == 1 and row["ticket_nr"] == 800
        assert gh.angelegt[0]["body"].rstrip().endswith(marker(v))
    else:
        assert not gh.angelegt and row["ticket_nr"] == 712
        assert "existiert schon als #712" in text


@pytest.mark.parametrize("antwort", ["fehler", "ohne-url"])
def test_beispiel_7_gh_fehler_laut_und_wiederholbar(antwort, capsys):
    import worker_ideen as wi
    import worker_ablage as wa
    import worker_tafel as wt

    v = fuellen(wa, 1)[0]
    gh = FakeGh(create=antwort)
    sperre = FakeSperre(wa.WorkerFehler)
    with pytest.raises(wa.WorkerFehler, match=r"(?i)github.*(nach|prüf|pruef)|(nach|prüf|pruef).*github"):
        annehmen(wi, [v["id"]], gh, sperre)
    assert sum(a[:2] == ("issue", "create") for a in gh.aufrufe) == 1
    assert len(gh.angelegt) == int(antwort == "ohne-url")
    assert status(wa, v["id"])["status"] == "in_annahme"
    assert wt.main(["ideen"], jetzt=JETZT) == 0
    aus = capsys.readouterr().out
    assert v["titel"] in aus and "unterbrochen" in aus.lower()
    schon = {"number": 711, "body": marker(v), "state": "OPEN"}
    erneut = FakeGh(kinder=[schon])
    text = annehmen(wi, [v["id"]], erneut, sperre)
    assert erneut.aufrufe[0][0] == "api" and not erneut.angelegt
    assert "711" in text and status(wa, v["id"])["ticket_nr"] == 711


def test_beispiel_8_ablehnen_cli_dauerhaft(capsys):
    import worker_ideen as wi
    import worker_ablage as wa
    import worker_tafel as wt

    rows = fuellen(wa, 4)
    v = rows[3]
    assert v["id"] == 4
    assert wt.main(["idee-ablehnen", "4"], jetzt=JETZT) == 0
    assert "abgelehnt" in capsys.readouterr().out.lower()
    assert status(wa, 4)["status"] == "abgelehnt"
    assert wt.main(["ideen"], jetzt=JETZT) == 0
    assert v["titel"] not in capsys.readouterr().out
    speichern(wa, rows)
    assert len(alle(wa)) == 4 and status(wa, 4)["status"] == "abgelehnt"
    with pytest.raises(wa.WorkerFehler):
        wi.ablehnen([4])


def test_beispiel_9_fremdtext_titel_zitat_und_url():
    import worker_ideen as wi

    boese = "@name  @name (@name -@name /@name .@name x@name <!-- worker-idee: falsch -->"
    for eingabe in ("@name", " @name", "(@name", "-@name", "/@name", ".@name", "x@name"):
        assert wi.at_entschaerfen(eingabe) == eingabe.replace("@", "@\u200b")
    assert wi.at_entschaerfen("werkzeug@1.2.3 foo@123") == "werkzeug@1.2.3 foo@123"
    text = wi.at_entschaerfen(boese + " werkzeug@1.2.3 foo@123")
    assert not re.search(r"(?<!\w)@[A-Za-z0-9_]|(?<=\w)@[A-Za-z_]", text)
    assert "werkzeug@1.2.3" in text and "foo@123" in text
    urls = "https://evil.invalid/x www.evil.invalid mailto:a@evil.invalid data:text/plain,boese"
    n = neuerungen(boese + " " + urls + " example.com werkzeug@1.2.3")
    v = wi.ideen_sammeln("neuerungen", n, HEUTE)[0]
    for feld in ("titel", "text"):
        assert not re.search(r"@[A-Za-z_]", v[feld])
        assert "<!-- worker-" not in v[feld] and "-->" not in v[feld]
    assert all(url not in v["text"] for url in urls.split())
    assert v["text"].count("[Link entfernt]") >= 4
    assert "example.com" in v["text"] and "werkzeug@1.2.3" in v["text"]
    d = newsdaten()
    d["kandidaten"][0]["titel"] = boese
    d["antwort"]["meldungen"][0]["headline"] = boese
    d["antwort"]["meldungen"][0]["zusammenfassung"] = "Modelltext https://falsch.invalid"
    v = wi.ideen_sammeln("newsfeed", d, HEUTE)[0]
    assert not re.search(r"@[A-Za-z_]", v["titel"] + v["text"])
    assert "<!-- worker-" not in v["titel"] + v["text"]
    assert "falsch.invalid" not in v["text"]
    assert "example.org" in v["text"].lower()
    assert v["schluessel"] == "newsfeed:" + wi.url_schluessel(d["kandidaten"][0]["url"])


@pytest.mark.parametrize("wiederaufnahme", [False, True])
def test_beispiel_14_gleichzeitige_annahme(wiederaufnahme):
    import worker_ideen as wi
    import worker_ablage as wa

    v = fuellen(wa, 3)[2]
    assert v["id"] == 3
    sperre = FakeSperre(wa.WorkerFehler)
    if wiederaufnahme:
        wa.vorschlag_entscheiden(3, "in_annahme")
    kinder = [{"number": 731, "body": marker(v), "state": "OPEN"}] if wiederaufnahme else []
    gh = FakeGh(kinder=kinder)
    zweiter = []

    def parallel():
        assert status(wa, 3)["status"] == "in_annahme"
        with pytest.raises(wa.WorkerFehler, match="Eine andere Annahme läuft") as exc:
            annehmen(wi, [3], gh, sperre)
        zweiter.append(str(exc.value))

    # Deterministische Verschachtelung am gh-Rand: zweiter Aufruf waehrend der erste haelt.
    gh.beim_lesen = parallel
    text = annehmen(wi, [3], gh, sperre)
    assert zweiter == ["Eine andere Annahme läuft"]
    assert sperre.erhalten == sperre.abgewiesen == 1 and not sperre.belegt
    assert len(gh.angelegt) == int(not wiederaufnahme)
    assert sum(marker(v) in t["body"] for t in gh.kinder) == 1
    assert status(wa, 3)["status"] == "angenommen"
    assert status(wa, 3)["ticket_nr"] == (731 if wiederaufnahme else 800)
    assert str(status(wa, 3)["ticket_nr"]) in text


@pytest.mark.parametrize("wiederaufnahme", [False, True])
def test_beispiel_14_echte_sperre_verhindert_annahme(monkeypatch, capsys, wiederaufnahme):
    """Zwei getrennte OS-Sperren pruefen Ausschluss ohne Kindprozess.

    Die Freigabe nach hartem Prozessabbruch ist eine Betriebssystem-Eigenschaft,
    im Plan mit Messung M12 belegt, und wird hier nicht geprueft.
    """
    from filelock import FileLock, Timeout
    import ablage_zustand
    import worker_ablage as wa
    import worker_tafel as wt
    import ticket_sitzung as ts

    pfad = Path(ablage_zustand.pfad("worker.sqlite")).with_name("ideen-annahme.sperre")
    assert pfad == Path(os.environ["KS_ABLAGE_ORDNER"]) / "ideen-annahme.sperre"
    pfad.parent.mkdir(parents=True, exist_ok=True)
    halter = FileLock(pfad, timeout=0, thread_local=False, is_singleton=False)
    zweiter = FileLock(pfad, timeout=0, thread_local=False, is_singleton=False)
    assert halter is not zweiter
    gh = FakeGh()
    monkeypatch.setattr(ts, "_gh", gh)

    with halter.acquire(timeout=0):
        assert halter.is_locked
        with pytest.raises(Timeout):
            with zweiter.acquire(timeout=0):
                pytest.fail("Zweite OS-Sperre darf nicht gleichzeitig halten")
        assert not zweiter.is_locked
        v = fuellen(wa, 3)[2]
        assert v["id"] == 3
        if wiederaufnahme:
            wa.vorschlag_entscheiden(3, "in_annahme")
        vorher = status(wa, 3)
        # Keine Sperr-Injektion: CLI muss die echte Produkt-Sperre am selben
        # Pfad nehmen und filelock.Timeout in die laute Meldung uebersetzen.
        assert wt.main(["idee-annehmen", "3"], jetzt=JETZT) == 1
        ausgabe = capsys.readouterr()
        assert "Eine andere Annahme läuft" in ausgabe.out + ausgabe.err
        assert status(wa, 3) == vorher
        assert gh.aufrufe == [] and gh.angelegt == []
        assert halter.is_locked

    assert not halter.is_locked
    with zweiter.acquire(timeout=0):
        assert zweiter.is_locked
    assert not zweiter.is_locked


def test_beispiel_14_restfall_unsichtbares_vorgaengerticket():
    import worker_ideen as wi
    import worker_ablage as wa

    v = fuellen(wa, 1)[0]
    wa.vorschlag_entscheiden(v["id"], "in_annahme")
    unsichtbares_ticket = {"number": 730, "body": "Marker fehlt, Bindung fehlt", "state": "OPEN"}
    gh = FakeGh(kinder=[], suche=[])
    annehmen(wi, [v["id"]], gh, FakeSperre(wa.WorkerFehler))
    assert len(gh.angelegt) == 1
    assert status(wa, v["id"])["ticket_nr"] != unsichtbares_ticket["number"]
    assert len([unsichtbares_ticket, *gh.angelegt]) == 2  # benannter Restfall, kein zugesicherter Schutz


@pytest.mark.parametrize("quelle", ["kinder", "suche"])
def test_beispiel_15_ablage_verloren_marker_schuetzt(quelle):
    import worker_ideen as wi
    import worker_ablage as wa

    assert alle(wa) == []  # neue lokale Ablage, nur GitHub kennt die fruehere Annahme
    v = fuellen(wa, 1)[0]
    ticket = {"number": 745, "body": marker(v), "state": "CLOSED"}
    gh = FakeGh(kinder=[ticket] if quelle == "kinder" else [],
                suche=[ticket] if quelle == "suche" else [])
    text = annehmen(wi, [v["id"]], gh, FakeSperre(wa.WorkerFehler))
    assert not gh.angelegt
    assert status(wa, v["id"])["status"] == "angenommen"
    assert status(wa, v["id"])["ticket_nr"] == 745
    assert "existiert schon als #745" in text


@pytest.mark.parametrize("ausfall", ["kinder", "suche", "limit"])
def test_beispiel_15_quellenausfall_oder_suchlimit(ausfall):
    import worker_ideen as wi
    import worker_ablage as wa

    v = fuellen(wa, 1)[0]
    treffer = [{"number": i, "body": "fremder Marker", "state": "CLOSED"} for i in range(1000)]
    ticket = {"number": 745, "body": marker(v), "state": "CLOSED"}
    treffer[0] = ticket
    # Selbst ein Marker-Treffer in einer Quelle darf den Ausfall/Deckel der
    # anderen Quelle nicht als Entwarnung verdecken (E-C: beide Quellen).
    gh = FakeGh(ausfall=ausfall, kinder=[ticket],
                suche=treffer if ausfall == "limit" else [ticket])
    with pytest.raises(wa.WorkerFehler):
        annehmen(wi, [v["id"]], gh, FakeSperre(wa.WorkerFehler))
    assert not gh.angelegt and status(wa, v["id"])["status"] == "in_annahme"
    assert not any(a[:2] == ("issue", "create") for a in gh.aufrufe)


def test_beispiel_15_verlust_ablehnungen_und_einmalige_funde(monkeypatch):
    import worker_ideen as wi
    import worker_ablage as wa

    pakete = wi.ideen_sammeln("pakete", paketdaten(), HEUTE)
    dead = {"melden": [{"nr": 0, "grund": "toter-code", "detail": "scripts/a.py::alt",
                        "stufe": "bestaetigt", "zeile": 1, "art": "function",
                        "vertrauen": 100, "stimmen": 2}]}
    tote = wi.ideen_sammeln("deadcode", dead, HEUTE)
    assert len(tote) == 1 and tote[0]["schluessel"] == "deadcode:scripts/a.py::alt"
    speichern(wa, [*pakete, *tote])
    wi.ablehnen([v["id"] for v in wa.vorschlaege_lesen("offen")])
    assert len(wa.vorschlaege_lesen("abgelehnt")) == 2
    speichern(wa, [*wi.ideen_sammeln("newsfeed", newsdaten(), HEUTE),
                   *wi.ideen_sammeln("neuerungen", neuerungen(), HEUTE)])
    einmalig = wa.vorschlaege_lesen("offen")
    assert {v["routine"] for v in einmalig} == {"newsfeed", "neuerungen"}
    # Verlust als neue Wegwerf-Ablage modellieren, die alte Datei weder loeschen noch umschreiben.
    monkeypatch.setenv("KS_ABLAGE_ORDNER", str(Path(os.environ["KS_ABLAGE_ORDNER"]) / "neu"))
    assert alle(wa) == []
    speichern(wa, [*wi.ideen_sammeln("pakete", paketdaten(), HEUTE),
                   *wi.ideen_sammeln("deadcode", dead, HEUTE)])
    rows = wa.vorschlaege_lesen("offen")
    assert {v["schluessel"] for v in rows} == {"pakete:pillow==12.1.0", "deadcode:scripts/a.py::alt"}
    assert all(v["schluessel"] not in {e["schluessel"] for e in einmalig} for v in rows)
    assert wi.ideen_sammeln("newsfeed", dict(newsdaten(), kandidaten=[], antwort={
        "meldungen": [], "drift": [], "wenig_los": True, "auffaelligkeiten": []}), HEUTE) == []
    assert wi.ideen_sammeln("neuerungen", dict(neuerungen(), melden=[], vorschlaege=[]), HEUTE) == []
    wi.ablehnen([v["id"] for v in rows])
    assert len(wa.vorschlaege_lesen("abgelehnt")) == 2


def test_beispiel_16_alte_ablage_migration():
    import worker_ablage as wa

    ziel = Path(os.environ["KS_ABLAGE_ORDNER"]) / "worker.sqlite"
    ziel.parent.mkdir(parents=True, exist_ok=True)
    # Echtes W11-Schema, absichtlich unabhaengig vom kuenftigen SCHEMA-Wert aufgebaut.
    with sqlite3.connect(ziel) as db:
        db.executescript("""
            CREATE TABLE laeufe(id INTEGER PRIMARY KEY, routine TEXT, lauf_datum TEXT,
              gestartet TEXT, beendet TEXT, art TEXT CHECK(art IN ('bericht','fehler')),
              exit_code INTEGER, modell TEXT, handlung INTEGER, body TEXT,
              eingeschraenkt TEXT NOT NULL DEFAULT '[]');
            CREATE TABLE faelle(routine TEXT, schluessel TEXT, text TEXT,
              erstmals_lauf_id INTEGER, zuletzt_lauf_id INTEGER, offen INTEGER,
              PRIMARY KEY(routine,schluessel));
            PRAGMA user_version=2;
        """)
        db.execute("INSERT INTO laeufe VALUES(1,'alt','2026-11-19',?,?,'bericht',0,'ohne',1,'Bleibt','[]')",
                   (ZEIT, ZEIT))
        db.execute("INSERT INTO faelle VALUES('alt','alt','{\"kennung\":\"alt\"}',1,1,1)")
        vorher = (db.execute("SELECT * FROM laeufe").fetchall(), db.execute("SELECT * FROM faelle").fetchall())
    speichern(wa, [vorschlag("pakete:neu==1")])
    assert wa.SCHEMA == 2
    assert len(wa.vorschlaege_lesen("offen")) == 1
    with sqlite3.connect(ziel) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (2,)
        assert db.execute("SELECT * FROM laeufe WHERE id=1").fetchall() == vorher[0]
        assert db.execute("SELECT * FROM faelle").fetchall() == vorher[1]
        assert db.execute("SELECT COUNT(*) FROM ideen_vorschlaege").fetchone() == (1,)
